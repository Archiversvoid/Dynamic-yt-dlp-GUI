"""TrimLoad: playlists - the Playlist container beside the timeline, one video at a time in the editor, a trim remembered per video,
the count badge on the player, a skeleton while the next video loads, and the playlist download (one item, like Home)."""
import hashlib
import os
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QMenu

from theme import ss as _ss
from src.core import playlist, playlist_dl, ytdlp_auth
from src.core.downloader import _is_audio_only_url, _site_name, friendly_error
from src.paths import data_dir, thumb_dir
from src.ui.components.playlist_widgets import MENU_QSS, CountBadge, PlaylistPanel, make_tickbox
from src.ui.components.toast import ToastManager
from src.ui.trim.helpers import audio_bitrate_items, format_time_str, jiggle_widget, video_quality_items

_HINT_FILE = "playlist_hint_dismissed"


def ladders_from_info(info):
    """The quality choices of one video as the playlist's ladders (video heights / MP3 bitrates, best first)."""
    video = []
    for label, fmt in video_quality_items(info):
        fmt = fmt or {}
        video.append({"label": label, "short": playlist.short_quality(label), "height": playlist.height_of(label), "filesize": fmt.get("filesize") or fmt.get("filesize_approx") or 0})
    audio = []
    for label, data in audio_bitrate_items(info):
        k = (data or {}).get("kbps") or playlist.kbps_of(label)
        audio.append({"label": label, "short": playlist.short_quality(label, True), "kbps": k, "filesize": 0})
    return video, audio


class _PlSignals(QObject):
    entry_loaded = Signal(int, int, object)
    entry_failed = Signal(int, int, str)


class TrimPlaylistMixin:
    _pl = None                                  # the playlist being edited (None for a single video)
    _suppress_finish_toast = False

    # ---- built with the tab (called from _build_ui)
    def _pl_build_widgets(self, bottom_row, right_col, ed_layout, grid):
        icons = getattr(getattr(self, "main_win", None), "_icons", None) or {}
        self.pl_panel = PlaylistPanel(icons, height=160, width=250, compact=True)
        self.pl_panel.hide()
        bottom_row.addWidget(self.pl_panel)
        bottom_row.addLayout(right_col, 1)
        ed_layout.addLayout(bottom_row)
        self.pl_box = make_tickbox("Download all in this quality")
        self.pl_box.hide()
        grid.addWidget(self.pl_box, 0, 4)
        self.pl_badge = CountBadge("", parent=self.video_frame, font_px=18, radius=0, bg="rgba(60, 60, 60, 178)")      # gray, 30% see-through
        self.pl_badge.hide()
        self.pl_loading = QLabel("Loading...", self.video_frame)               # in the video feed while another video opens
        self.pl_loading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _ss(self.pl_loading, "color: #8A8A8A; font-size: 20px; background: transparent; border: none;")
        self.pl_loading.hide()
        self._pl_sig = _PlSignals(self)
        self._pl_sig.entry_loaded.connect(self._pl_on_entry_loaded)
        self._pl_sig.entry_failed.connect(self._pl_on_entry_failed)
        self.pl_panel.row_toggled.connect(self._pl_toggle_row)
        self.pl_panel.row_clicked.connect(self._pl_open_row)
        self.pl_panel.row_quality.connect(self._pl_row_quality)
        self.pl_box.toggled.connect(self._pl_all_toggled)
        self.qual_combo.currentIndexChanged.connect(self._pl_combo_changed)

    def _pl_active(self):
        return self._pl is not None

    def _pl_wants_audio(self):
        return bool(self._pl and self._pl["state"].audio)

    # ---- a link has loaded (called from _reveal_trim_result)
    def _pl_after_reveal(self, info):
        raw = info.get("_playlist")
        if raw is not None and (self._pl is None or self._pl["payload"]["url"] != info.get("_playlist_url")):
            self._pl_setup(info, raw)                       # a NEW playlist (re-opening a video of this one must not start over)

    def _pl_setup(self, info, raw):
        entries = raw["entries"]
        url = info.get("_playlist_url") or info.get("_url")
        lv, la = ladders_from_info(info)
        payload = {"url": url, "title": raw["title"], "uploader": raw["uploader"], "entries": entries, "ladder_video": lv, "ladder_audio": la,
                   "audio": _is_audio_only_url(url) or bool(info.get("_is_audio_only")), "ref_duration": float(info.get("duration") or 0) or entries[0]["duration"],
                   "total_duration": sum(e["duration"] for e in entries), "thumbnail": info.get("thumbnail")}
        st = playlist.PlaylistState(payload)
        st.set_audio(self.is_audio_mode)
        self._pl = {"payload": payload, "state": st, "current": 0, "trim": {}, "token": 0, "loading": False, "syncing": False, "cancel": None, "thumb_path": self._pl_save_thumb(info), "cache": {0: (time.time(), {k: v for k, v in info.items() if k != "_playlist"})}}
        self._pl_box_text = None
        self.pl_panel.set_rows([e["title"] for e in entries])
        self.pl_panel.show()
        self.pl_box.blockSignals(True)
        self.pl_box.setChecked(False)
        self.pl_box.blockSignals(False)
        self.pl_box.show()
        self.pl_badge.set_text(playlist.count_label(len(entries), payload["audio"]))
        self.pl_badge.show()
        self._pl_sync_combo()
        self._pl_refresh_rows()
        QTimer.singleShot(0, self._pl_place_badge)
        self._pl_hint_once()

    def _pl_save_thumb(self, info):
        thumb_data, thumb_url = info.get("_thumb_data"), info.get("thumbnail")
        if not (thumb_data and thumb_url):
            return None
        try:
            candidate = str(thumb_dir / ("%s.png" % hashlib.md5(thumb_url.encode()).hexdigest()))
            if not os.path.exists(candidate):
                with open(candidate, "wb") as f:
                    f.write(thumb_data)
            return candidate
        except Exception:
            return None

    def _pl_reset(self):
        pl = self._pl
        if pl is not None:
            pl["token"] += 1
            if pl.get("cancel"):
                pl["cancel"][0] = True
        self._pl = None
        self._suppress_finish_toast = False
        for name in ("pl_panel", "pl_box", "pl_badge", "pl_loading"):
            w = getattr(self, name, None)
            if w is not None:
                w.hide()
        hint = getattr(self, "_pl_hint", None)
        if hint is not None:
            try:
                hint.close_toast()
            except Exception:
                pass
            self._pl_hint = None

    # ---- the one-time hint (a normal toast with Dismiss)
    def _pl_hint_once(self):
        marker = os.path.join(str(data_dir), _HINT_FILE)
        if os.path.exists(marker):
            return
        win = getattr(self, "main_win", None)
        mgr = getattr(win, "toast_mgr", None)
        if mgr is None:
            if not hasattr(self, "local_toast_mgr"):
                self.local_toast_mgr = ToastManager(self)
            mgr = self.local_toast_mgr
        icon = (getattr(win, "_icons", None) or {}).get("info")

        def dismissed():
            try:
                os.makedirs(os.path.dirname(marker), exist_ok=True)
                with open(marker, "w", encoding="utf-8") as fh:
                    fh.write("1")
            except OSError:
                pass
        self._pl_hint = mgr.show_toast("Right-click a title to select or deselect it", icon_pixmap=icon.pixmap(22, 22) if icon is not None else None,
                                       action_text="Dismiss", on_action=dismissed, persistent=True)

    # ---- the rows
    def _pl_refresh_rows(self):
        pl = self._pl
        if pl is None:
            return
        st = pl["state"]
        for i, row in enumerate(self.pl_panel.rows):
            row.set_selected(st.selected[i])
            row.set_marked(i in pl["trim"])
            row.set_current(i == pl["current"])
            row.set_quality(st.short_of(i))
        want = "Download all in this bitrate" if st.audio else "Download all in this quality"
        if want != getattr(self, "_pl_box_text", None):
            self._pl_box_text = want
            self.pl_box.setText(want)
        self._update_est_size()

    def _pl_toggle_row(self, i):
        if self._pl is None:
            return
        self._pl["state"].toggle(i)
        self._pl_refresh_rows()

    def _pl_open_row(self, i):
        pl = self._pl
        if pl is None or i == pl["current"]:
            return
        cached = pl["cache"].get(i)
        if cached and time.time() - cached[0] < 1200:      # looked at a moment ago: back at once, nothing to load
            if pl.get("cancel"):
                pl["cancel"][0] = True
            pl["token"] += 1
            self._pl_apply(cached[1], i)
            return
        self._pl_load_entry(i)

    def _pl_row_quality(self, i, pos):
        pl = self._pl
        if pl is None:
            return
        menu = QMenu(self)
        _ss(menu, MENU_QSS)
        for k, item in enumerate(pl["state"].ladder()):
            act = menu.addAction(item["label"])
            act.triggered.connect(lambda _checked=False, k=k: self._pl_pick_row_quality(i, k))
        self._pl_menu = menu
        menu.popup(pos)

    def _pl_pick_row_quality(self, i, k):
        pl = self._pl
        if pl is None:
            return
        if pl["state"].use_global:
            self.pl_box.setChecked(False)                  # picking for one title means "not all the same"
        pl["state"].set_row(i, k)
        if i == pl["current"]:
            self._pl_sync_combo()
        self._pl_refresh_rows()

    # ---- the dock: quality combo, 'all in this quality', mode
    def _pl_combo_ladder_index(self):
        st = self._pl["state"]
        text = self.qual_combo.currentText()
        target = playlist.kbps_of(text) if st.audio else playlist.height_of(text)
        lad, key = st.ladder(), ("kbps" if st.audio else "height")
        if not target:
            return 0
        return next((k for k, it in enumerate(lad) if (it.get(key) or 0) <= target), len(lad) - 1)

    def _pl_sync_combo(self):
        """Show the current video's chosen quality in the combo (the nearest the video really has)."""
        pl = self._pl
        if pl is None or not self.qual_combo.count():
            return
        st = pl["state"]
        lad = st.ladder()
        item = lad[min(st.choice_of(pl["current"]), len(lad) - 1)]
        target = (item.get("kbps") if st.audio else item.get("height")) or 0
        pick = 0
        if target:
            vals = [(playlist.kbps_of if st.audio else playlist.height_of)(self.qual_combo.itemText(j)) for j in range(self.qual_combo.count())]
            pick = next((j for j, v in enumerate(vals) if v <= target), max(0, len(vals) - 1))
        pl["syncing"] = True
        self.qual_combo.blockSignals(True)
        self.qual_combo.setCurrentIndex(pick)
        self.qual_combo.blockSignals(False)
        pl["syncing"] = False

    def _pl_combo_changed(self, _i=0):
        pl = self._pl
        if pl is None or pl["loading"] or pl["syncing"] or not self.qual_combo.count():
            return
        st, k = pl["state"], self._pl_combo_ladder_index()
        if st.use_global:
            st.set_global(k)
        else:
            st.set_row(pl["current"], k)
        self._pl_refresh_rows()

    def _pl_all_toggled(self, flag):
        pl = self._pl
        if pl is None:
            return
        pl["state"].set_use_global(flag)
        if flag:
            pl["state"].set_global(self._pl_combo_ladder_index())
        self._pl_refresh_rows()

    def _pl_mode_changed(self):
        pl = self._pl
        if pl is None:
            return
        pl["state"].set_audio(self.is_audio_mode)
        self._pl_sync_combo()
        self._pl_refresh_rows()

    # ---- trimming (called when the range changes)
    def _pl_trim_changed(self):
        pl = self._pl
        if pl is None or pl["loading"]:
            return
        i, dur, st = pl["current"], float(self.duration or 0), pl["state"]
        s, e = float(self.start_trim), float(self.end_trim)
        before = (i in pl["trim"], st.selected[i])
        if abs(s) > 0.5 or abs(e - dur) > 0.5:
            pl["trim"][i] = (s, e)
            st.selected[i] = True                          # a trimmed video is one to download
        else:
            pl["trim"].pop(i, None)
        if before != (i in pl["trim"], st.selected[i]):
            self._pl_refresh_rows()                        # a row changed colour
        else:
            self._update_est_size()                        # only the size moves (this runs all the time while a slider is dragged)

    def _pl_update_est(self):
        pl = self._pl
        st, total = pl["state"], 0.0
        for i in st.selected_indices():
            rng, e = pl["trim"].get(i), pl["payload"]["entries"][i]
            dur = (rng[1] - rng[0]) if rng else (float(self.duration) if i == pl["current"] and float(self.duration or 0) > 1 else e["duration"])
            total += dur * playlist.bytes_per_second(st.ladder()[st.choice_of(i)], pl["payload"]["ref_duration"], st.audio)
        self.est_size_lbl.setText("Est. size %s" % (playlist.size_text(total) or "~0 MB"))

    # ---- opening another video of the playlist
    def _pl_load_entry(self, i):
        pl = self._pl
        if pl.get("cancel"):
            pl["cancel"][0] = True
        pl["token"] += 1
        token, cancelled = pl["token"], [False]
        pl["loading"], pl["cancel"] = True, cancelled
        self.player.pause()
        self.player.setSource(QUrl())
        self.player.stop()
        self.loading_overlay.stop()
        self._pl_show_loading(True)
        url, sig, fav = pl["payload"]["entries"][i]["url"], self._pl_sig, (self.current_info or {}).get("_fav_path")

        def work():
            try:
                info = self._fetch_info(url, -1, cancelled, False, fav_path=fav)
                if cancelled[0] or info is None:
                    return
                sig.entry_loaded.emit(token, i, info)
            except ytdlp_auth.AuthRequired:
                sig.entry_failed.emit(token, i, "This video needs a sign-in")
            except Exception as e:
                sig.entry_failed.emit(token, i, str(e) if e.__class__.__name__ == "_TrimError" else friendly_error(e)[:200])
        threading.Thread(target=work, daemon=True).start()

    def _pl_on_entry_loaded(self, token, index, info):
        pl = self._pl
        if pl is None or token != pl["token"]:
            return
        pl["cache"][index] = (time.time(), info)
        while len(pl["cache"]) > 8:                        # the last few videos stay ready
            del pl["cache"][min((k for k in pl["cache"] if k != index), key=lambda k: pl["cache"][k][0])]
        self._pl_apply(info, index)

    def _pl_on_entry_failed(self, token, index, msg):
        pl = self._pl
        if pl is None or token != pl["token"]:
            return
        self._show_toast_error(msg or "Couldn't load this video")
        self._pl_apply(self.current_info, pl["current"])              # back to the video that was open

    def _pl_apply(self, info, index):
        pl = self._pl
        pl["loading"] = True
        self._suppress_finish_toast = True
        self._reveal_trim_result(info)
        pl["current"] = index
        rng = pl["trim"].get(index)
        if rng:
            self.start_input.setText(format_time_str(rng[0]))
            self.end_input.setText(format_time_str(rng[1]))
            self._on_inputs_edited()
        self._pl_sync_combo()
        pl["loading"] = False
        self._pl_show_loading(False)
        self._pl_refresh_rows()

    def _pl_show_loading(self, on):
        if on:
            self.video_widget.hide()                       # a video surface paints over everything else: hide it (and the old picture) so the text shows
            self.thumbnail_label.setPixmap(QPixmap())
            self.thumbnail_label.show()
            self.pl_loading.setGeometry(0, 0, self.video_frame.width(), self.video_frame.height())
            self.pl_loading.show()
            self.pl_loading.raise_()
        else:
            self.pl_loading.hide()

    # ---- placing the badge / the loading text
    def _pl_place_badge(self):
        if hasattr(self, "pl_badge") and self.pl_badge.isVisible():
            self.pl_badge.place(self.video_frame.width(), self.video_frame.height())
            self.pl_badge.raise_()

    def _pl_on_resize(self):
        self._pl_place_badge()
        if hasattr(self, "pl_loading") and self.pl_loading.isVisible():
            self.pl_loading.setGeometry(0, 0, self.video_frame.width(), self.video_frame.height())

    # ---- Download: one playlist item, as on Home (trimmed videos carry their start / end)
    def _pl_download(self):
        pl = self._pl
        if pl["loading"]:
            return
        st, payload = pl["state"], pl["payload"]
        idxs, reqs = st.selected_indices(), st.requests()
        if not reqs:
            jiggle_widget(self.btn_download)
            self._show_toast_error("Select at least one item to download")
            return
        if not self.main_win:
            return
        for i, r in zip(idxs, reqs):
            rng = pl["trim"].get(i)
            if rng:
                r["start"], r["end"], r["duration"] = rng[0], rng[1], rng[1] - rng[0]
            else:
                r["start"] = r["end"] = None
                if i == pl["current"] and float(self.duration or 0) > 1 and not r["duration"]:
                    r["duration"] = float(self.duration)
        trimmed = any(i in pl["trim"] for i in idxs)
        folder = playlist.unique_folder(self._download_dir(), playlist.folder_name(payload["title"]))      # never into an older playlist's folder
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            pass
        url = payload["url"]
        item = playlist_dl.make_item(self.main_win.DownloadItem, {
            "url": url, "title": ("[Trimmed] " if trimmed else "") + payload["title"], "channel": payload["uploader"], "thumb_path": pl["thumb_path"],
            "thumb_url": payload.get("thumbnail"), "fav_path": self.current_info.get("_fav_path"), "out_dir": folder, "is_audio": st.audio,
            "selected_fid": playlist.marker(len(reqs), st.audio), "audio_bitrate": 0, "start_time": None, "end_time": None,
            "duration_str": playlist.duration_str(sum(r["duration"] for r in reqs)), "site_name": _site_name(url)})
        playlist_dl.register(item.id, reqs, folder)
        self.main_win._dl_items.append(item)
        if hasattr(self.main_win, "_dl_item_added"):
            self.main_win._dl_item_added(item)
        self.main_win._start_download(item)
        self.main_win._show_tab(2)
        QTimer.singleShot(50, self._show_initial_view)
