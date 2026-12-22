"""Fetching media info and downloading (yt-dlp). No UI in here."""
import re
import shutil
import sys
import urllib.request
from urllib.parse import urlparse
import time

import os

import json

from src.core import infocache, notices, ytdlp_auth, ytdlp_cli
from src.core.cookies import cookies_path, has_cookies, user_agent_for
from src.core.binaries import ffmpeg_location, get_binary_path, ytdlp_exe
from src.paths import favicon_dir, FROZEN, logs_dir, repo_root


yt_dlp = None  # imported lazily - see _get_yt_dlp(). Importing it eagerly at
               # startup costs real, measurable time (it pulls in every
               # extractor module it ships with) for something nothing
               # needs until a download actually starts.


def _get_yt_dlp():
    """The yt-dlp Python module, or None. Only a run from source with the package installed has it; a compiled
    build runs the standalone yt-dlp.exe from bin\\ instead (src/core/ytdlp_cli.py)."""
    if os.environ.get("DYNAMIC_USE_PIP_YTDLP") != "1" and ytdlp_exe() is not None:
        return None            # the standalone yt-dlp program (what Settings > Update manages) - also from source, so VS Code behaves like the compiled app
    global yt_dlp
    if yt_dlp:
        return yt_dlp
    try:
        import yt_dlp as _yt_dlp
        yt_dlp = _yt_dlp
    except Exception:
        pass
    return yt_dlp or None


def ytdlp_unavailable_message():
    return YTDLP_MISSING_MSG


def reset_yt_dlp():
    global yt_dlp
    yt_dlp = None


def warm_up_ytdlp():
    """Shortly after launch: import the Python package (source run) or start yt-dlp.exe once (compiled), so the
    first link you paste doesn't pay for the cold start."""
    if _get_yt_dlp() is not None:
        return
    try:
        ytdlp_cli.warm_up()
    except Exception:
        pass


_AUDIO_ONLY_DOMAINS = (
    "music.youtube.com", "soundcloud.com", "spotify.com",
    "tidal.com", "deezer.com", "music.apple.com", "apple.com",
    "bandcamp.com", "reverbnation.com",
    "mixcloud.com",
)


def _is_audio_only_url(url):
    return any(d in url.lower() for d in _AUDIO_ONLY_DOMAINS)


def _is_youtube_url(url):
    return any(d in url.lower() for d in
               ("youtube.com","youtu.be","youtube-nocookie.com","music.youtube.com","m.youtube.com"))


def _site_name(url):
    try:
        host = urlparse(url).netloc.lower()
        if "music.youtube.com" in host: return "YouTube Music"
        if "music.apple.com" in host or "apple.com" in host: return "Apple Music"
        if "spotify.com" in host: return "Spotify"
        if "soundcloud.com" in host: return "SoundCloud"
        if "deezer.com" in host: return "Deezer"
        if "tidal.com" in host: return "Tidal"
        if "archive.org" in host: return "Internet Archive"
        if "tiktok.com" in host: return "TikTok"
        if "bandcamp.com" in host: return "Bandcamp"
        if "youtu.be" in host or "youtube.com" in host: return "YouTube"
        host = host.replace("www.","").replace("m.","").replace("music.","")
        return host.split(".")[0].title()
    except Exception: return "Web"


def _fetch_favicon_sync(url):
    try:
        parsed = urlparse(url)
        host = parsed.netloc or "unknown"
        filepath = favicon_dir / f"{host}.png"
        if filepath.exists(): return str(filepath)
            
        furl = f"https://icons.duckduckgo.com/ip3/{parsed.netloc}.ico"
        req = urllib.request.Request(furl, headers={"User-Agent": DEFAULT_UA})
        with urllib.request.urlopen(req, timeout=3) as r: data = r.read()
        with open(filepath, 'wb') as f: f.write(data)
        return str(filepath)
    except Exception:
        return None


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_ANSI_BARE_RE = re.compile(r"\[(?:\d{1,3};)*\d{1,3}m")      # the same colour codes once the ESC byte has been lost
FFMPEG_MISSING_MSG = "ffmpeg isn't installed. Install from settings."
YTDLP_MISSING_MSG = "yt-dlp isn't installed. Install from settings."


def strip_ansi(text):
    """yt-dlp colours its errors; the escape codes show up as '[0;31m' junk in the UI."""
    return _ANSI_BARE_RE.sub("", _ANSI_RE.sub("", str(text)))


def friendly_error(err):
    """Plain-language version of a download error (ANSI stripped, whitespace collapsed)."""
    text = " ".join(strip_ansi(err).split())
    if text.upper().startswith("ERROR:"):
        text = text[6:].strip()
    low = text.lower()
    if ("ffmpeg" in low or "ffprobe" in low) and ("not found" in low or "not installed" in low or "no such file" in low):
        return FFMPEG_MISSING_MSG
    return text or "Unknown error"


def ffmpeg_available():
    """ffmpeg next to the app (where Settings > Update puts it) or anywhere on PATH."""
    return get_binary_path("ffmpeg") is not None


def _fetch_formats_subprocess(url):
    """Old path (runs the yt-dlp program via universal_scraper/Fetcher). Only used if the yt-dlp library can't be imported."""
    try:
        import importlib
        # YouTube goes through Fetcher, a thin wrapper around universal_scraper. Fetcher.py still imports
        # PyQt6 at the top, so if that cannot load we use universal_scraper directly - same function.
        candidates = ["Fetcher", "universal_scraper"] if _is_youtube_url(url) else ["universal_scraper"]
        module, last_err = None, None
        for module_name in candidates:
            for qualified in ("src.core." + module_name, module_name):
                try:
                    module = importlib.import_module(qualified)
                    break
                except ImportError as e:
                    last_err = e
            if module is not None:
                break
        if module is None:
            raise last_err
        for fn in ("fetch_formats","scrape_formats"):
            if hasattr(module, fn): return getattr(module, fn)(url)
        return {"ok": False, "error": f"{module_name} has no fetch function"}
    except Exception as e:
        return {"ok": False, "error": strip_ansi(str(e))}


from src.core.cookies import DEFAULT_UA          # one browser identity for everything (also what imported cookies are paired with)


def _fetch_formats_exe(url, cookiefile=None, proxy=None):
    """Home fetch through the standalone yt-dlp.exe."""
    import importlib
    try:
        try:
            scraper = importlib.import_module("src.core.universal_scraper")
        except ImportError:
            scraper = importlib.import_module("universal_scraper")
        info = ytdlp_cli.extract_info(url, (user_agent_for(url) if cookiefile else None) or DEFAULT_UA, youtube=_is_youtube_url(url), cookies=cookiefile, proxy=proxy)
        if _is_youtube_url(url):
            infocache.store(url, info)                  # the download reuses it (no second JS puzzle)
        if not info:
            return {"ok": False, "error": "Could not fetch media info."}
        return scraper.result_from_info(info)
    except Exception as e:
        return {"ok": False, "error": friendly_error(e)[:200], "raw": strip_ansi(str(e))}


def _fetch_formats_once(url, cookiefile=None, proxy=None):
    """Media info + format lists for the Home tab.

    Uses the yt-dlp LIBRARY in-process, exactly like TrimLoad does. The Home tab used to start the
    yt-dlp program for every link and kill it after 25 s; on a first launch that program has to
    unpack itself, get scanned by antivirus and build its caches, so it often hit the limit
    ("Fetch operation timed out") and only worked after several retries. It also lacked the
    YouTube settings TrimLoad uses."""
    if cookiefile:
        notices.emit("cookies")                     # the "Cookies are in use" toast
    yt = _get_yt_dlp()
    if yt is None:
        if ytdlp_exe() is not None:
            return _fetch_formats_exe(url, cookiefile, proxy)
        if FROZEN:
            return {"ok": False, "error": ytdlp_unavailable_message()}
        return _fetch_formats_subprocess(url)
    import importlib
    try:
        try:
            scraper = importlib.import_module("src.core.universal_scraper")
        except ImportError:
            scraper = importlib.import_module("universal_scraper")
        opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
                "user_agent": (user_agent_for(url) if cookiefile else None) or DEFAULT_UA, "socket_timeout": 30, "no_color": True, "color": "no_color"}
        if _is_youtube_url(url):
            pass          # YouTube: yt-dlp picks its own clients (the forced tv,web_safari list capped quality at 1080p and made the JS puzzle slower)
            opts["http_headers"] = {"Accept-Language": "en-US,en;q=0.9"}
        if cookiefile:
            opts["cookiefile"] = str(cookiefile)
        if proxy:
            opts["proxy"] = proxy
        if notices.active():
            opts["logger"] = notices.logger()           # hears "Solving JS challenges using deno" (runs from source)
        with yt.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if _is_youtube_url(url):
                infocache.store(url, yt.YoutubeDL.sanitize_info(info, True))
        if not info:
            return {"ok": False, "error": "Could not fetch media info."}
        return scraper.result_from_info(info)
    except Exception as e:
        return {"ok": False, "error": friendly_error(e)[:200], "raw": strip_ansi(str(e))}


def _fetch_with_reload(url, cookiefile, proxy=None):
    """One fetch, with the small automatic retries for YouTube's passing "page needs to be reloaded"."""
    res = _fetch_formats_once(url, cookiefile, proxy)
    for _ in range(ytdlp_auth.RELOAD_RETRIES):
        if res.get("ok") or not cookiefile or not ytdlp_auth.is_reload(res.get("raw") or res.get("error")):         # a retry costs a whole JS puzzle: only with a login
            break
        time.sleep(ytdlp_auth.RELOAD_DELAY)
        res = _fetch_formats_once(url, cookiefile, proxy)
    return res


def _fetch_try(url, cookiefile):
    """A fetch; if yt-dlp can't connect, once more through Dynamic's own connection (and keep doing that for the site if it helps)."""
    proxy = ytdlp_auth.proxy_url() if ytdlp_auth.prefer_proxy(url) else None
    res = _fetch_with_reload(url, cookiefile, proxy)
    if not res.get("ok") and not proxy and ytdlp_auth.classify(res.get("raw") or res.get("error")) == ytdlp_auth.NET:
        ytdlp_auth.note_net(url, False, res.get("raw") or res.get("error"))
        proxy = ytdlp_auth.proxy_url()
        if proxy:
            res = _fetch_with_reload(url, cookiefile, proxy)
            if res.get("ok") or ytdlp_auth.classify(res.get("raw") or res.get("error")) != ytdlp_auth.NET:
                ytdlp_auth.remember_proxy(url)           # it connected through Dynamic
            else:
                ytdlp_auth.note_net(url, True, res.get("raw") or res.get("error"))
    return res


def fetch_formats(url, prefer_cookies=False):
    """Home fetch with the sign-in steps. Try without a login (right after the user signed in, or on a site that has already needed it
    this session: with it). On a login/bot error retry once with this SITE's saved cookies. If that still fails the result carries "auth"
    and the UI shows Login required (a real login problem, or - on a stubborn site, before any cookies were used - another failure); a
    broken connection gets a plain message; right after a sign-in the real error is shown (never the screen again)."""
    from src.core import playlist as _pl, playlist_fetch as _plf
    if _pl.looks_like_playlist(url):                                  # a playlist page: its items + the first one's qualities
        return _plf.fetch_playlist_result(url, prefer_cookies)
    saved = cookies_path(url) if has_cookies(url) else None
    first = saved if (prefer_cookies or (saved is not None and ytdlp_auth.prefers_cookies(url))) else None
    res = _fetch_try(url, first)
    if res.get("ok"):
        if first is not None:
            ytdlp_auth.remember_cookies(url)
        return res
    kind = ytdlp_auth.classify(res.get("raw") or res.get("error"))
    used = first is not None
    if first is None and saved is not None and ytdlp_auth.try_cookies(kind, url):
        used = True
        res = _fetch_try(url, saved)
        if res.get("ok"):
            ytdlp_auth.remember_cookies(url)
            return res
        kind = ytdlp_auth.classify(res.get("raw") or res.get("error"))
    raw = res.get("raw") or res.get("error")
    if ytdlp_auth.offer_signin(kind, used, url, prefer_cookies):
        res["auth"] = ytdlp_auth.auth_info(url, raw, "login" if ytdlp_auth.needs_signin(kind, used) else "error")
    elif kind == ytdlp_auth.NET:
        res["error"] = ytdlp_auth.network_message(url, raw)
    elif prefer_cookies and ytdlp_auth.needs_signin(kind, used):
        res["error"] = ytdlp_auth.signin_rejected_message(url, raw)
    return res


MP3_BITRATES = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)      # the steps MP3 actually offers


def snap_mp3_bitrate(value, default=192):
    """Nearest real MP3 bitrate: a stream that reports 129.5 kbps becomes 128; above 320 becomes 320."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default
    if n <= 0:
        return default
    return min(MP3_BITRATES, key=lambda b: abs(b - n))


def parse_kbps(text):
    """'MP3 160kbps - 3.4 MB' or '160 kbps' -> 160 (None if there is no bitrate in the text)."""
    m = re.search(r"(\d{2,3})\s*kbps", str(text or ""), re.I)
    return int(m.group(1)) if m else None


def fetcher_download(url, selected_fid=None, out_dir=None, is_audio=False, start_time=None, end_time=None, audio_bitrate=None, prefer_cookies=False, yt_clients=None):
    # Every path below needs ffmpeg (merging video+audio, audio conversion, trimming). Say so up front
    # instead of downloading everything and failing at the very last step.
    if not ffmpeg_available():
        yield {"type": "error", "message": FFMPEG_MISSING_MSG, "raw": "ffmpeg not found in the app folder or on PATH"}
        return
    import queue
    import threading
    import os
    
    q = queue.Queue()
    cli_state = {"proc": None, "stop": False}        # the yt-dlp.exe process, when that is what runs the download
    cookie_state = {"file": cookies_path(url) if ((prefer_cookies or ytdlp_auth.prefers_cookies(url)) and has_cookies(url)) else None, "reload": ytdlp_auth.RELOAD_RETRIES, "proxy": None,
                    "info": infocache.fresh_path(url) if _is_youtube_url(url) else None}      # the login / connection / kept info used by this attempt

    def _site_ua():                                      # the browser identity of the cookies in use (None: yt-dlp's own)
        return user_agent_for(url) if cookie_state["file"] else None

    def _proxy():                                        # Dynamic's own connection, when yt-dlp can't connect by itself (None: yt-dlp's own)
        return cookie_state["proxy"] or (ytdlp_auth.proxy_url() if ytdlp_auth.prefer_proxy(url) else None)

    def format_size(b):
        if not b: return "0 MB"
        if b >= 1024 * 1024 * 1024: return f"{b / (1024**3):.2f} GB"
        if b >= 1024 * 1024: return f"{b / (1024**2):.1f} MB"
        return f"{b / 1024:.1f} KB"

    def progress_hook(d):
        if d.get('status') == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
            downloaded = d.get('downloaded_bytes', 0)
            percent = (downloaded / total) if total > 0 else 0.0

            speed_bytes = d.get('speed') or 0
            if speed_bytes > 1024 * 1024:
                speed_str = f"{speed_bytes / (1024*1024):.1f} MB/s"
            elif speed_bytes > 1024:
                speed_str = f"{speed_bytes / 1024:.1f} KB/s"
            else:
                speed_str = f"{speed_bytes:.0f} B/s" if speed_bytes else "0 MB/s"

            eta_sec = d.get('eta')
            if eta_sec is not None:
                m, s = divmod(int(eta_sec), 60)
                h, m = divmod(m, 60)
                eta_str = f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
            else:
                eta_str = "--:--"

            q.put({
                "type": "progress",
                "percent": percent,
                "speed": speed_str,
                "eta": eta_str,
                "downloaded": format_size(downloaded),
                "size": format_size(total)
            })
        elif d.get('status') == 'finished':
            q.put({
                "type": "progress",
                "percent": 1.0,
                "speed": "Processing...",
                "eta": "00:00",
                "downloaded": "",
                "size": ""
            })

    def run_dl():
        try:
            import glob
            ydl_mod = _get_yt_dlp()
            if ydl_mod is None:
                if ytdlp_exe() is None:
                    q.put({"type": "error", "message": ytdlp_unavailable_message()})
                    return
                # compiled build: the standalone yt-dlp.exe does the work
                ytdlp_cli.run_download(q, cli_state, url, selected_fid, out_dir, is_audio, start_time, end_time,
                                       snap_mp3_bitrate(audio_bitrate), _is_youtube_url(url), friendly_error,
                                       cookies=cookie_state["file"], user_agent=_site_ua(), proxy=_proxy(), info_json=cookie_state["info"], yt_clients=yt_clients)
                return
            os.makedirs(out_dir, exist_ok=True)
            ydl_opts = {
                'outtmpl': os.path.join(out_dir, '%(title)s.%(ext)s'),
                'quiet': True,
                'no_warnings': True,
                'progress_hooks': [progress_hook],
                'concurrent_fragment_downloads': 8,
                'merge_output_format': 'mp4',
                'postprocessor_args': {
                    'ffmpeg': ['-avoid_negative_ts', 'make_zero']
                }
            }

            if _is_youtube_url(url):
                pass          # YouTube: yt-dlp picks its own clients (the forced tv,web_safari list capped quality at 1080p and made the JS puzzle slower)
                ydl_opts['http_headers'] = {'Accept-Language': 'en-US,en;q=0.9'}

            final_path_holder = {"path": None}
            def _pp_hook(d):
                if d.get('status') == 'finished':
                    info_d = d.get('info_dict') or {}
                    fp = info_d.get('filepath') or info_d.get('_filename')
                    if fp:
                        final_path_holder['path'] = fp
            ydl_opts['postprocessor_hooks'] = [_pp_hook]
            if _proxy():
                ydl_opts['proxy'] = _proxy()          # Dynamic's own connection
            ydl_opts['no_color'] = True; ydl_opts['color'] = 'no_color'   # plain-text errors (no ANSI codes in the card)
            if cookie_state["file"]:
                ydl_opts['cookiefile'] = str(cookie_state["file"])
                if _site_ua():
                    ydl_opts['user_agent'] = _site_ua()
            _ffdir = ffmpeg_location()
            if _ffdir:
                ydl_opts['ffmpeg_location'] = _ffdir   # the ffmpeg registered in binary_dir.json / bin\\

            if is_audio:
                ydl_opts['format'] = 'bestaudio/best'
                ydl_opts['writethumbnail'] = True
                ydl_opts['postprocessors'] = [
                    {'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': str(snap_mp3_bitrate(audio_bitrate))},
                    {'key': 'FFmpegMetadata'},
                    {'key': 'EmbedThumbnail'},
                ]
            elif selected_fid:
                ydl_opts['format'] = selected_fid[1:] if str(selected_fid).startswith("@") else f"{selected_fid}+bestaudio/best"
            else:
                ydl_opts['format'] = 'bestvideo+bestaudio/best'

            if start_time is not None and end_time is not None:
                def range_func(info_dict, ydl):
                    return [{'start_time': start_time, 'end_time': end_time}]
                ydl_opts['download_ranges'] = range_func
                # force_keyframes_at_cuts already gets accurate cuts cheaply:
                # yt-dlp re-encodes only the small slice right at each cut
                # point and stream-copies everything else. Forcing a full
                # '-c:v libx264' re-encode of the whole segment on top of
                # that (as this used to) throws that efficiency away and
                # makes ffmpeg software-encode the entire clip - that was
                # the actual source of the high CPU usage during trimming.
                ydl_opts['force_keyframes_at_cuts'] = True

            if yt_clients:
                ydl_opts["extractor_args"] = {"youtube": {"player_client": str(yt_clients).split(",")}}
            with ydl_mod.YoutubeDL(ydl_opts) as ydl:
                info = None
                if cookie_state["info"]:                                   # what the first look found (and solved): no second JS puzzle
                    try:
                        with open(cookie_state["info"], encoding="utf-8") as fh:
                            info = json.load(fh)
                    except (OSError, ValueError):
                        info = None
                if info is None:
                    info = ydl.extract_info(url, download=False)
                if info is None:
                    raise Exception("Could not extract video information")
                if info.get('_type') == 'playlist' and info.get('entries'):
                    info = next((e for e in info['entries'] if e), info)

                try:
                    from yt_dlp.utils import sanitize_filename
                except ImportError:
                    def sanitize_filename(s, **kwargs):
                        import re
                        return re.sub(r'(?u)[^-\w.]', '_', s)

                base_title = info.get('title', 'Download')
                current_title = base_title
                sanitized = sanitize_filename(current_title, restricted=False)

                counter = 1
                while glob.glob(os.path.join(glob.escape(out_dir), f"{glob.escape(sanitized)}.*")):
                    current_title = f"{base_title} ({counter})"
                    sanitized = sanitize_filename(current_title, restricted=False)
                    counter += 1

                info['title'] = current_title

                ydl.process_ie_result(info, download=True)

                resolved_path = final_path_holder["path"]
                if not resolved_path:
                    try:
                        candidate = ydl.prepare_filename(info)
                        if candidate and os.path.exists(candidate):
                            resolved_path = candidate
                    except Exception:
                        pass

            q.put({"type": "done", "filepath": resolved_path})
        except Exception as e:
            q.put({"type": "error", "message": friendly_error(e), "raw": strip_ansi(str(e))})

    t = threading.Thread(target=run_dl, daemon=True)
    t.start()

    try:
        while True:
            try:
                item = q.get(timeout=0.1)
            except queue.Empty:
                if not t.is_alive():
                    yield {"type": "error", "message": "Download thread terminated unexpectedly"}
                    break
                continue
            if item.get("type") == "error":
                raw = item.get("raw") or item.get("message")
                kind = ytdlp_auth.classify(raw)
                if cookie_state["proxy"]:
                    if kind == ytdlp_auth.NET:
                        ytdlp_auth.note_net(url, True, raw)
                    else:
                        ytdlp_auth.remember_proxy(url)                                                      # it connected through Dynamic: this error is something else
                if cookie_state["info"] and kind != ytdlp_auth.NET:                                         # the kept info didn't work (an address that expired?): look again, once
                    infocache.discard(url)
                    cookie_state["info"] = None
                    t = threading.Thread(target=run_dl, daemon=True)
                    t.start()
                    continue
                if ytdlp_auth.is_reload(raw) and cookie_state["file"] and cookie_state["reload"] > 0:      # a passing "page needs to be reloaded" - worth a retry only with a login
                    cookie_state["reload"] -= 1
                    time.sleep(ytdlp_auth.RELOAD_DELAY)
                    t = threading.Thread(target=run_dl, daemon=True)
                    t.start()
                    continue
                if kind == ytdlp_auth.NET and not _proxy():                                                 # yt-dlp can't connect: once more through Dynamic's connection
                    ytdlp_auth.note_net(url, False, raw)
                    cookie_state["proxy"] = ytdlp_auth.proxy_url()
                    if cookie_state["proxy"]:
                        t = threading.Thread(target=run_dl, daemon=True)
                        t.start()
                        continue
                if ytdlp_auth.try_cookies(kind, url) and cookie_state["file"] is None and has_cookies(url):  # Step A: silent retry with the site's login
                    cookie_state["file"] = cookies_path(url)
                    cookie_state["reload"] = ytdlp_auth.RELOAD_RETRIES
                    t = threading.Thread(target=run_dl, daemon=True)
                    t.start()
                    continue
                used = cookie_state["file"] is not None
                if ytdlp_auth.offer_signin(kind, used, url, prefer_cookies):                                # Step B: the UI offers the sign-in
                    item["auth"] = ytdlp_auth.auth_info(url, raw, "login" if ytdlp_auth.needs_signin(kind, used) else "error")
                elif kind == ytdlp_auth.NET:
                    item["message"] = ytdlp_auth.network_message(url, raw)
                elif prefer_cookies and ytdlp_auth.needs_signin(kind, used):
                    item["message"] = ytdlp_auth.signin_rejected_message(url, raw)
            elif item.get("type") == "done":
                if cookie_state["proxy"]:
                    ytdlp_auth.remember_proxy(url)                                                          # it worked through Dynamic: keep doing that
                if cookie_state["file"]:
                    ytdlp_auth.remember_cookies(url)                                                        # it worked with the login: start with it next time
            yield item
            if item.get("type") in ("done", "error"):
                break
    finally:
        ytdlp_cli.stop(cli_state)        # cancelled/paused (or finished): make sure no yt-dlp.exe keeps running


def _fill_entries(entries, get_one, limit=40, workers=6, timeout=120):
    """Titles / durations for list entries that came without them (SoundCloud's sets): each looked at on its own, several at a time.
    Reading such a set in one go, track after track, took minutes. Entries beyond `limit` keep a name made from their link."""
    from concurrent.futures import ThreadPoolExecutor, wait
    todo = [e for e in entries if isinstance(e, dict) and not e.get("title") and (e.get("webpage_url") or e.get("url"))][:limit]
    if not todo:
        return entries

    def one(e):
        try:
            got = get_one(e.get("webpage_url") or e.get("url"))
        except Exception:
            return
        if isinstance(got, dict) and got.get("title"):
            for k in ("title", "duration", "uploader", "channel", "thumbnail"):
                if got.get(k) and not e.get(k):
                    e[k] = got[k]
            if got.get("webpage_url"):
                e["webpage_url"] = got["webpage_url"]
    pool = ThreadPoolExecutor(max_workers=workers)
    wait([pool.submit(one, e) for e in todo], timeout=timeout)
    pool.shutdown(wait=False, cancel_futures=True)
    return entries


def extract_playlist_info(url, cookiefile=None, proxy=None):
    """A playlist's own info. Its items are listed but not opened (quick even for 200 videos); where that leaves most of them without a
    title the first ones are looked at in parallel."""
    ua = (user_agent_for(url) if cookiefile else None) or DEFAULT_UA
    yt = _get_yt_dlp()
    if cookiefile:
        notices.emit("cookies")
    if yt is None and ytdlp_exe() is None:
        raise RuntimeError(ytdlp_unavailable_message())

    def opts(flat):
        o = {"quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 30, "user_agent": ua}
        if flat:
            o["extract_flat"] = "in_playlist"
        else:
            o["noplaylist"] = True
        if cookiefile:
            o["cookiefile"] = str(cookiefile)
        if proxy:
            o["proxy"] = proxy
        return o

    def listing():
        if yt is None:
            return ytdlp_cli.extract_playlist(url, ua, youtube=_is_youtube_url(url), timeout=180, cookies=cookiefile, proxy=proxy)
        with yt.YoutubeDL(opts(True)) as ydl:
            return yt.YoutubeDL.sanitize_info(ydl.extract_info(url, download=False))

    def one(entry_url):
        if yt is None:
            return ytdlp_cli.extract_info(entry_url, ua, youtube=_is_youtube_url(entry_url), timeout=60, cookies=cookiefile, proxy=proxy)
        with yt.YoutubeDL(opts(False)) as ydl:
            return yt.YoutubeDL.sanitize_info(ydl.extract_info(entry_url, download=False))
    info = listing()
    entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
    if entries and sum(1 for e in entries if not e.get("title")) * 2 > len(entries):
        _fill_entries(entries, one)
    return info
