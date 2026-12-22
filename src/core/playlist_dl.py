"""Downloading a playlist: ONE item in the Downloads tab, its videos fetched one after the other into a folder named after the
playlist (so the .part files and the finished files stay together). It yields the same events as a normal download, with the progress
spread over the whole playlist, so the rest of the app needs no special cases.

Every finished video is checked for a sound track. One without (or one that failed) is deleted and fetched again once, this time with
the YouTube clients that always give a ready-made video+audio stream. What happens is written to logs/playlist.log."""
import inspect
import os
import subprocess
import time

from src.core import infocache, playlist

PLAYLISTS = {}      # item.id -> {"entries": [...], "folder": path, "done": set(urls), "failed_urls": set(urls)}
YT_FALLBACK_CLIENTS = "tv,web_safari"
_last_streams = [""]


def register(item_id, requests, folder):
    PLAYLISTS[item_id] = {"entries": list(requests), "folder": folder, "done": set(), "failed_urls": set()}


def is_playlist(item):
    return playlist.parse_marker(getattr(item, "selected_fid", "")) is not None


def make_item(cls, values):
    """Build a DownloadItem from what we know, whatever extra / optional arguments the model has."""
    try:
        params = inspect.signature(cls).parameters
    except (TypeError, ValueError):
        params = {}
    kwargs = {}
    for name, p in params.items():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        if name in values:
            kwargs[name] = values[name]
        elif p.default is p.empty:
            kwargs[name] = ""
    item = cls(**kwargs)
    for k, v in values.items():
        if k not in kwargs and hasattr(item, k):
            try:
                setattr(item, k, v)
            except Exception:
                pass
    return item


def _log(msg):
    """logs/playlist.log: what was asked for each video and what came out (a help when something is wrong)."""
    try:
        from src.paths import logs_dir
        logs_dir.mkdir(parents=True, exist_ok=True)
        with open(logs_dir / "playlist.log", "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def has_audio(path):
    """True / False when ffmpeg can tell whether the file has a sound track, None when it can't (then we trust the download)."""
    _last_streams[0] = ""
    try:
        from src.core import ytdlp_cli
        from src.core.binaries import get_binary_path
        ff = get_binary_path("ffmpeg")
        if not ff or not path or not os.path.isfile(str(path)):
            return None
        r = subprocess.run([str(ff), "-hide_banner", "-i", str(path)], capture_output=True, timeout=30, stdin=subprocess.DEVNULL,
                           creationflags=ytdlp_cli._NO_WINDOW, env=ytdlp_cli.child_env())
        text = (r.stderr or b"").decode("utf-8", "replace")
        if "Stream #" not in text:
            return None
        _last_streams[0] = " | ".join(ln.strip()[:90] for ln in text.splitlines() if "Stream #" in ln)
        return " Audio:" in text
    except Exception as e:
        _log("sound check failed: %s" % e)
        return None


def _remove(path):
    try:
        os.remove(str(path))
    except OSError:
        pass


def _is_youtube(url):
    return any(d in str(url).lower() for d in ("youtube.com", "youtu.be"))


def _tick(percent):
    """A progress event with nothing new but the playlist's progress: it makes the card show the new 3/10 straight away."""
    return {"type": "progress", "percent": percent, "speed": "", "eta": "", "downloaded": "", "size": ""}


def events(item, prefer_cookies, fetcher):
    """The events of a playlist download (fetcher = downloader.fetcher_download)."""
    data = PLAYLISTS.get(item.id)
    if not data:
        yield {"type": "error", "message": "A playlist download can't be continued after Dynamic was closed - add the playlist again.", "raw": "playlist data is gone"}
        return
    entries, folder, n = data["entries"], data["folder"], len(data["entries"])
    done, failed_urls, last_done, last_error = data["done"], data.setdefault("failed_urls", set()), None, None
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as e:
        yield {"type": "error", "message": "Couldn't create the folder %s (%s)" % (folder, e), "raw": str(e)}
        return
    for idx, e in enumerate(entries):
        if e["url"] in done:
            continue
        if getattr(item, "_cancelled", False):
            return
        failed_urls.discard(e["url"])                       # a resumed playlist tries its failed items again
        yield _tick(idx / n)
        yt_video = not item.is_audio and _is_youtube(e["url"])
        attempts = [(None, False)]                          # (YouTube clients, as a full-length section)
        if yt_video:
            attempts.append((YT_FALLBACK_CLIENTS, False))   # the clients that always give a ready-made video+audio stream
        if e.get("start") is None:
            attempts.append((YT_FALLBACK_CLIENTS if yt_video else None, True))     # last try: the whole video fetched the way a trim is
        kbps = e.get("kbps") or (192 if item.is_audio else None)
        outcome = None
        for attempt, (clients, section) in enumerate(attempts):
            if not item.is_audio or attempt:
                infocache.discard(e["url"])                 # a video is always looked at afresh
            kwargs = {"prefer_cookies": prefer_cookies}
            if clients:
                kwargs["yt_clients"] = clients
            start, end = e.get("start"), e.get("end")
            if section:
                start, end = 0.0, (float(e["duration"]) + 2.0) if e.get("duration") else 36000.0
            _log("%d/%d try %d %s | format %s | clients %s%s" % (idx + 1, n, attempt + 1, e["url"], e.get("selector"), clients or "default", " | whole video as a section" if section else ""))
            gen = fetcher(e["url"], e.get("selector"), folder, bool(item.is_audio), start, end, kbps, **kwargs)
            outcome = None
            try:
                for evt in gen:
                    if getattr(item, "_cancelled", False):
                        return
                    kind = evt.get("type")
                    if kind == "progress":
                        out = dict(evt)
                        if isinstance(out.get("percent"), (int, float)):
                            out["percent"] = (idx + min(max(float(out["percent"]), 0.0), 1.0)) / n       # the whole playlist's progress
                        yield out
                    elif kind == "done":
                        path = evt.get("filepath")
                        sound = None if item.is_audio else has_audio(path)
                        size = os.path.getsize(path) if path and os.path.isfile(str(path)) else 0
                        _log("   finished %s (%d bytes) sound=%s %s" % (path, size, sound, _last_streams[0]))
                        if sound is False:
                            _remove(path)
                            outcome = {"type": "error", "message": "The video came without sound", "raw": "no audio track"}
                        else:
                            outcome, last_done = "done", evt
                        break
                    elif kind == "error":
                        _log("   error: %s" % str(evt.get("raw") or evt.get("message"))[:300])
                        outcome = evt
                        break
                    else:
                        yield evt
            finally:
                close = getattr(gen, "close", None)
                if close:
                    close()
            if outcome == "done":
                break
        if outcome == "done":
            done.add(e["url"])
        elif outcome:
            failed_urls.add(e["url"])
            last_error = outcome
            data["last_reason"] = str(outcome.get("message") or outcome.get("raw") or "unknown error")[:140]
        yield _tick((idx + 1) / n)
    if not done and last_error:
        out = dict(last_error)
        out["message"] = "All %d failed - %s" % (len(failed_urls), data.get("last_reason") or "unknown error")      # what went wrong, and how many
        yield out
        return
    out = dict(last_done or {})
    out.update(type="done", filepath=folder, failed=len(failed_urls))
    yield out
