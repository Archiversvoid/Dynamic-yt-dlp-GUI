"""Looking at a playlist link: its items (listed, not opened - quick even for 200 videos) plus one full look at the first item for the
quality choices. The result has the shape of a normal single-video result, so Home handles it like one; the playlist itself is in
playlist.REGISTRY[url]."""
from src.core import playlist, ytdlp_auth


def fetch_playlist_result(url, prefer_cookies=False):
    from src.core import downloader as D

    def extract(cookiefile, proxy=None):
        return D.extract_playlist_info(url, cookiefile, proxy)
    try:
        info = ytdlp_auth.extract_with_retry(extract, url, prefer_cookies)
    except ytdlp_auth.AuthRequired as e:
        return {"ok": False, "error": "Login required", "raw": "Login required", "auth": e.info}
    except Exception as e:
        return {"ok": False, "error": D.friendly_error(e)[:200], "raw": D.strip_ansi(str(e))}
    entries = playlist.parse_entries(info)
    if not entries:
        return {"ok": False, "error": "This playlist has nothing that can be downloaded.", "raw": "no entries"}
    first = D.fetch_formats(entries[0]["url"], prefer_cookies)
    if not first.get("ok"):
        return first
    ladder_video, ladder_audio = playlist.build_ladders(first.get("video_formats") or [], first.get("audio_formats") or [])
    audio = D._is_audio_only_url(url) or playlist.is_audio_playlist(url, not first.get("video_formats"))      # the same sites as a normal link; no video choices at all also means audio
    total = sum(e["duration"] for e in entries)
    thumb = first.get("thumbnail") or info.get("thumbnail") or next((t.get("url") for t in reversed(info.get("thumbnails") or []) if isinstance(t, dict) and t.get("url")), None)      # the first item's picture: the one a normal link shows
    uploader = info.get("uploader") or info.get("channel") or first.get("uploader") or first.get("channel") or ""
    payload = {"url": url, "title": info.get("title") or "Playlist", "uploader": uploader, "entries": entries, "audio": audio, "ladder_video": ladder_video,
               "ladder_audio": ladder_audio, "ref_duration": first.get("duration") or entries[0]["duration"], "total_duration": total, "thumbnail": thumb}
    playlist.REGISTRY[url] = payload
    res = dict(first)
    res.update(title=payload["title"], uploader=uploader, channel=uploader, duration=total, thumbnail=thumb, is_live=False, _playlist=True)
    return res
