"""TrimLoad tab: fetching a link's info and showing the result."""
import os
import theme
import threading
import urllib.request
from urllib.parse import urlparse
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QCursor, QIcon, QPixmap
from PySide6.QtMultimedia import QMediaPlayer
from theme import ss as _ss
from src.core import playlist, ytdlp_auth, ytdlp_cli
from src.core.cookies import user_agent_for
from src.core.binaries import ytdlp_exe
from src.core.downloader import (
    _fetch_favicon_sync, _get_yt_dlp, _site_name, DEFAULT_UA, friendly_error, ytdlp_unavailable_message)
from src.paths import repo_root
from src.ui.styles import ERROR_RED, TEAL_ACCENT, TEXT_MAIN
from src.ui.trim.helpers import (
    audio_bitrate_items, format_time_str, is_live_info, live_message, select_preview_stream, video_quality_items)


class _TrimError(Exception):
    """A failure whose message is shown as it is."""


class TrimProcessingMixin:
    """Fetching a link's info and showing the result."""

    def _process_link(self):
        url = self.url_entry.text().strip()
        if not url: return
        if not getattr(self, "_login_signal_connected", False):
            self.signals.login_required.connect(self._on_trim_login)
            self.signals.notice.connect(self._on_trim_notice)
            self._login_signal_connected = True

        if self._proc_cancel_flag is not None: self._proc_cancel_flag[0] = True
        self._proc_run_id += 1
        run_id = self._proc_run_id
        cancelled = [False]
        self._proc_cancel_flag = cancelled

        host = (urlparse(url if "://" in url else "//" + url).netloc or url).lower()
        if host.startswith("www."): host = host[4:]
        self.proc_overlay.begin(host)

        def _cover():
            if cancelled[0] or run_id != self._proc_run_id: return
            self.title_lbl.hide(); self.url_entry.hide(); self._clear_processing_slot()
        QTimer.singleShot(300, _cover)

        prefer = getattr(self, "_prefer_cookies_once", False)           # right after a sign-in: use the new cookies from the start
        self._prefer_cookies_once = False
        threading.Thread(target=self._scrape_and_load, args=(url, run_id, cancelled, prefer), daemon=True).start()

    def _fetch_info(self, url, run_id, cancelled, prefer_cookies=False, fav_path=None):
        """The full look at ONE video: its formats, the preview stream, the thumbnail and the favicon. Raises on failure (a _TrimError carries a
        message to show as it is); returns None when cancelled."""
        from src.core import infocache, notices
        notices.set_callback(lambda kind: self.signals.notice.emit(run_id, kind))      # 'Cookies are in use' / 'deno is solving a JS puzzle' toasts
        ydl_mod = _get_yt_dlp()
        if ydl_mod is None and ytdlp_exe() is None:
            raise _TrimError(ytdlp_unavailable_message())
        self.signals.phase.emit(run_id, "fetch")
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'noplaylist': True,
            'user_agent': DEFAULT_UA
        }

        if "music.youtube.com" in url:
            ydl_opts['http_headers'] = {'Accept-Language': 'en-US,en;q=0.9'}
        elif "youtube.com" in url or "youtu.be" in url:
            ydl_opts['http_headers'] = {'Accept-Language': 'en-US,en;q=0.9'}

        def _extract(cookiefile, proxy=None):
            if cookiefile:
                notices.emit("cookies")
            if ydl_mod is not None:
                opts = dict(ydl_opts)
                if cookiefile:
                    opts['cookiefile'] = str(cookiefile)
                    opts['user_agent'] = user_agent_for(url) or DEFAULT_UA      # the browser identity of the cookies
                if proxy:
                    opts['proxy'] = proxy                  # Dynamic's own connection
                if notices.active():
                    opts['logger'] = notices.logger()
                with ydl_mod.YoutubeDL(opts) as ydl:
                    found = ydl.extract_info(url, download=False)
                    if found and ("youtube.com" in url or "youtu.be" in url):
                        infocache.store(url, ydl.sanitize_info(found, True))       # the download reuses it (no second JS puzzle)
                    return found
            # compiled build: the standalone yt-dlp.exe
            found = ytdlp_cli.extract_info(url, (user_agent_for(url) if cookiefile else None) or DEFAULT_UA, youtube=("youtube.com" in url or "youtu.be" in url), cookies=cookiefile, proxy=proxy)
            if found and ("youtube.com" in url or "youtu.be" in url):
                infocache.store(url, found)
            return found
        info = ytdlp_auth.extract_with_retry(_extract, url, prefer_cookies)
        if cancelled[0]:
            return None
        if not info:
            raise _TrimError("Could not fetch media info.")
        if is_live_info(info):
            # A live stream has no fixed length and nothing to trim, and handing its endless stream
            # to the preview player is what can hang or crash it. Stop here, before a stream is
            # chosen or the player is touched.
            raise _TrimError(live_message(info))

        self.signals.phase.emit(run_id, "process")
        preview_url, preview_height, is_audio_only = select_preview_stream(info, url)

        info['_preview_stream'] = preview_url
        info['_preview_height'] = preview_height
        info['_is_audio_only'] = is_audio_only
        info['_url'] = url
        info['_run_id'] = run_id

        self.signals.phase.emit(run_id, "preview")
        thumb_url = info.get('thumbnail')
        if thumb_url:
            try:
                req = urllib.request.Request(thumb_url, headers={'User-Agent': DEFAULT_UA})
                with urllib.request.urlopen(req, timeout=5) as response:
                    info['_thumb_data'] = response.read()
            except Exception:
                pass

        info['_fav_path'] = fav_path or _fetch_favicon_sync(url)           # another video of the same site: its icon is already there
        return info

    def _fetch_playlist(self, url, prefer_cookies=False):
        """A playlist link: its items (listed, not opened)."""
        from src.core import downloader

        def _extract(cookiefile, proxy=None):
            return downloader.extract_playlist_info(url, cookiefile, proxy)
        found = ytdlp_auth.extract_with_retry(_extract, url, prefer_cookies)
        entries = playlist.parse_entries(found)
        if not entries:
            raise _TrimError("This playlist has nothing that can be downloaded.")
        return {"title": found.get("title") or "Playlist", "uploader": found.get("uploader") or found.get("channel") or "", "entries": entries}

    def _scrape_and_load(self, url, run_id, cancelled, prefer_cookies=False):
        try:
            pl, video_url = None, url
            if playlist.looks_like_playlist(url):
                self.signals.phase.emit(run_id, "fetch")
                pl = self._fetch_playlist(url, prefer_cookies)             # the list first, then the first video in full
                if cancelled[0]: return
                video_url = pl["entries"][0]["url"]
            info = self._fetch_info(video_url, run_id, cancelled, prefer_cookies)
            if info is None: return
            if pl is not None:
                info['_playlist'], info['_playlist_url'] = pl, url
            if not cancelled[0]: self.signals.loaded.emit(info)

        except ytdlp_auth.AuthRequired as e:
            if not cancelled[0]: self.signals.login_required.emit(run_id, e.info)
        except _TrimError as e:
            if not cancelled[0]: self.signals.error.emit(run_id, str(e))
        except Exception as e:
            if not cancelled[0]: self.signals.error.emit(run_id, friendly_error(e)[:200])

    def _on_trim_notice(self, run_id, kind):
        if run_id != self._proc_run_id: return
        win = getattr(self, "main_win", None)
        if win is not None and hasattr(win, "_show_processing_notice"): win._show_processing_notice(kind, "trim:%d" % run_id)

    def _on_trim_login(self, run_id, info):
        """The link needs a sign-in (cookies): show the Login required screen; once the cookies are saved the same link is processed again."""
        if run_id != self._proc_run_id: return
        if self._proc_cancel_flag is not None and self._proc_cancel_flag[0]: return
        win = getattr(self, "main_win", None)
        if win is None or not hasattr(win, "_show_login_required"):
            self.proc_overlay.fail("Login required. Put a cookies.txt exported from your browser in Dynamic's data folder, under cookies/<site>/.")
            return
        soft = info.get("reason") == "error"            # not a login error: a site that often needs one. Cancel then shows the real error
        def _resume():
            self._prefer_cookies_once = True
            self._process_link()
        def _cancel():
            if soft: self.proc_overlay.fail(info.get("detail") or "Couldn't load this link.")
            else: self._on_processing_cancel()
        if not soft:
            self.proc_overlay.dismiss()
        if not win._show_login_required(info, _resume, _cancel):
            _cancel()

    def _on_scrape_error(self, run_id, msg):
        if run_id != self._proc_run_id: return
        if self._proc_cancel_flag is not None and self._proc_cancel_flag[0]: return
        self.proc_overlay.fail(msg)

    def _on_metadata_loaded(self, info):
        if info.get('_run_id') != self._proc_run_id: return
        if self._proc_cancel_flag is not None and self._proc_cancel_flag[0]: return
        if is_live_info(info):                      # second line of defence; the fetch already refuses live streams
            self._on_scrape_error(info.get('_run_id'), live_message(info))
            return
        run_id = self._proc_run_id
        def _reveal():
            if run_id != self._proc_run_id: return
            self._reveal_trim_result(info)
            self.proc_overlay.dismiss()
        self.proc_overlay.finish(_reveal)

    def _reveal_trim_result(self, info):
        self.current_info = info
        self.preview_failed = False
        self.preview_error_lbl.hide()
        
        self.search_container.hide()
        self.editor_container.show()

        title = info.get('title', 'Media Preview')
        channel = info.get('uploader') or info.get('channel') or info.get('uploader_id') or 'Unknown'
        
        dur_sec = float(info.get('duration') or 1.0)
        if dur_sec > 0:
            t = int(dur_sec)
            m, s = divmod(t, 60)
            h, m = divmod(m, 60)
            dur_str = f"{h}:{m:02d}:{s:02d} mins" if h else f"{m}:{s:02d} mins"
        else:
            dur_str = "0:00 mins"

        url = info.get('_url', '')
        site = _site_name(url)

        self.meta_title_lbl.setText(title)
        self.meta_channel_lbl.setText(channel)
        self.meta_dur_lbl.setText(dur_str)
        self.meta_site_lbl.setText(site)
        self.meta_site_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.meta_site_icon.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        
        fav_path = info.get('_fav_path')
        if fav_path and os.path.exists(fav_path):
            self.meta_site_icon.clear()
            pix = QPixmap(fav_path).scaled(16, 16, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.meta_site_icon.setPixmap(pix)
            _ss(self.meta_site_icon, "border: none; background: transparent;")
        else:
            if "Youtube" in site or "YouTube" in site:
                self.meta_site_icon.setText("▶")
                _ss(self.meta_site_icon, "color: #FF0000; font-size: 14px; border: none;")
            else:
                self.meta_site_icon.setText("🌐")
                _ss(self.meta_site_icon, f"color: {TEAL_ACCENT}; font-size: 14px; border: none;")

        if '_thumb_data' in info:
            pixmap = QPixmap()
            pixmap.loadFromData(info['_thumb_data'])
            self.thumbnail_label.setPixmap(pixmap)
        else:
            self.thumbnail_label.setPixmap(QPixmap())

        self.duration = dur_sec
        self.start_trim = 0.0
        self.end_trim = self.duration

        self.range_slider.set_duration(self.duration)
        self.start_input.setText(format_time_str(0))
        self.end_input.setText(format_time_str(self.duration))
        self.time_lbl.setText(f"{format_time_str(0)} / {format_time_str(self.duration)}")
        self._reset_inputs_style()

        # One list per mode - video resolutions, and MP3 bitrates for audio. _set_mode fills the
        # combo from the right one (see _fill_quality_combo).
        self._video_items = video_quality_items(info)
        self._audio_items = audio_bitrate_items(info)
        self._qual_memory = {"video": 0, "audio": 0}
        self._qual_mode = None
        self.qual_combo.clear()

        is_pure_audio = info.get('_is_audio_only', False)

        if is_pure_audio:
            self.btn_mode_vid.setEnabled(False)
            self._set_mode(True)
        else:
            self.btn_mode_vid.setEnabled(True)
            self._set_mode(self._pl_wants_audio())            # a playlist keeps the mode it is in

        stream_url = info.get('_preview_stream')
        if stream_url:
            self.loading_overlay.start()
            self.player.setSource(QUrl(stream_url))
            self.player.play()
            self.btn_play.setIcon(self.icon_pause)
        else:
            self._on_player_error(QMediaPlayer.Error.ResourceError, "No stream url available")

        self._pl_after_reveal(info)
        if self._suppress_finish_toast:                     # opening another video of a playlist: no 'Finished in' toast
            self._suppress_finish_toast = False
            return
        dur_s = round(self.proc_overlay._clock.elapsed() / 1000.0)
        color = theme.map_hex(ERROR_RED if dur_s >= 60 else TEXT_MAIN, "text")
        check_pix = QIcon(str(repo_root / "icons" / "check.png")).pixmap(22, 22)
        self._show_toast(
            f'Finished in <span style="color: {color};">{dur_s}s</span>',
            icon_pixmap=check_pix, rich_text=True
        )
