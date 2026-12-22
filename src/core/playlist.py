"""Playlists: spotting one, the numbers the playlist card shows, which items / what quality are chosen, and the folder it goes into."""
import re
import os
from urllib.parse import parse_qs, unquote, urlparse

REGISTRY = {}                      # link -> what the last look at it found (a payload dict); the Home card and the download read it
TITLE_LIMIT, COUNT_CAP = 15, 99
MARKER = "playlist:"               # a playlist download item's selected_fid starts with this: "playlist:<count>:<v|a>"
_AUDIO_HOSTS = ("soundcloud.com", "bandcamp.com", "mixcloud.com", "reverbnation.com")
_BAD_TITLES = {"[private video]", "[deleted video]", "[unavailable video]"}
_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul"} | {"com%d" % i for i in range(1, 10)} | {"lpt%d" % i for i in range(1, 10)}
_RATE_KBPS = ((2160, 8000), (1440, 4000), (1080, 1800), (720, 900), (480, 500), (1, 300))


def looks_like_playlist(url):
    """A link that IS a playlist (not a video that happens to carry a list= in its address)."""
    try:
        u = urlparse(str(url).strip())
    except ValueError:
        return False
    host, path, q = (u.hostname or "").lower(), u.path or "", parse_qs(u.query)
    if host.endswith("youtube.com") or host == "youtube-nocookie.com":
        return path.rstrip("/") == "/playlist" and bool(q.get("list"))
    if host.endswith("soundcloud.com"):
        return "/sets/" in path
    if host.endswith("bandcamp.com"):
        return path.startswith("/album/")
    if host.endswith("vimeo.com"):
        return any(p in path for p in ("/showcase/", "/album/", "/channels/"))
    if host.endswith("dailymotion.com"):
        return "/playlist/" in path
    return False


def is_audio_playlist(url, first_is_audio_only=False):
    host = (urlparse(str(url).strip()).hostname or "").lower()
    return bool(first_is_audio_only) or host == "music.youtube.com" or any(host.endswith(h) for h in _AUDIO_HOSTS)


def truncate_title(title, limit=TITLE_LIMIT):
    t = " ".join(str(title or "").split())
    return t if len(t) <= limit else t[:limit].rstrip() + "..."


def count_label(n, audio=False):
    word = "audio" if audio else "video"
    if n > COUNT_CAP:
        return "+%d %ss" % (COUNT_CAP, word)
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def duration_str(seconds):
    t = int(float(seconds or 0)); m, s = divmod(t, 60); h, m = divmod(m, 60)
    return "%d:%02d:%02d mins" % (h, m, s) if h else "%d:%02d mins" % (m, s)


def folder_name(title, limit=80):
    """The playlist's name as a folder name that is legal on Windows, macOS and Linux."""
    name = _ILLEGAL.sub("_", " ".join(str(title or "").split())).strip(" .")[:limit].rstrip(" .")
    if not name:
        return "Playlist"
    return name + "_" if name.lower() in _RESERVED else name


def title_from_url(url, n):
    """A readable name from a track's link ('.../artist/my-cool-track' -> 'My cool track') for items that came without a title."""
    slug = re.sub(r"[-_]+", " ", unquote(urlparse(str(url)).path.rstrip("/").rsplit("/", 1)[-1])).strip()
    if len(slug) < 2 or slug.isdigit():
        return "Track %d" % n
    return slug[:1].upper() + slug[1:]


def unique_folder(base, name):
    """base/name, or base/'name (1)', 'name (2)' ... when that folder is already there (an earlier download keeps its own folder)."""
    path = os.path.join(base, name)
    n = 1
    while os.path.exists(path):
        path = os.path.join(base, "%s (%d)" % (name, n))
        n += 1
    return path


def parse_entries(info):
    """The usable items of a (flat) playlist info: id, title, url, duration, uploader."""
    out = []
    for e in (info or {}).get("entries") or []:
        if not isinstance(e, dict):
            continue
        title = " ".join(str(e.get("title") or "").split())
        url = e.get("webpage_url") or e.get("url")
        vid = e.get("id")
        if (not url or not str(url).startswith("http")) and vid and str(e.get("ie_key") or "").lower().startswith("youtube"):
            url = "https://www.youtube.com/watch?v=%s" % vid
        if not url or not str(url).startswith("http") or title.lower() in _BAD_TITLES:
            continue
        out.append({"id": vid, "title": title or title_from_url(url, len(out) + 1), "url": str(url), "duration": float(e.get("duration") or 0), "uploader": e.get("uploader") or e.get("channel") or ""})
    return out


def height_of(label):
    s = str(label or "")
    m = re.search(r"(\d{3,4})\s*p", s)
    if m:
        return int(m.group(1))
    if re.search(r"\b8k\b", s, re.I):
        return 4320
    return 2160 if re.search(r"\b4k\b", s, re.I) else 0


def kbps_of(label):
    m = re.search(r"(\d{2,3})\s*kbps", str(label or ""), re.I)
    return int(m.group(1)) if m else 0


def short_quality(label, audio=False):
    if audio:
        k = kbps_of(label)
        return "%dkbps" % k if k else "Best"
    h = height_of(label)
    return ("8K" if h >= 4320 else "4K" if h >= 2160 else "%dp" % h) if h else "Best"


def build_ladders(video_formats, audio_formats):
    """The choices of the first item, one per height (video) / bitrate (audio), best first: [{label, short, height|kbps, filesize}]."""
    video, seen = [], set()
    for f in video_formats or []:
        label = str(f.get("label") or ""); h = height_of(label); key = h or label
        if key in seen:
            continue
        seen.add(key)
        video.append({"label": label.split("\u2014")[0].strip() or "Best", "short": short_quality(label), "height": h, "filesize": f.get("filesize") or f.get("filesize_approx") or 0})
    if not video:
        video = [{"label": "Best quality", "short": "Best", "height": 0, "filesize": 0}]
    audio, seen = [], set()
    for f in audio_formats or []:
        label = str(f.get("label") or ""); k = kbps_of(label); key = k or label
        if key in seen:
            continue
        seen.add(key)
        audio.append({"label": ("%dkbps" % k) if k else "Best", "short": short_quality(label, True), "kbps": k, "filesize": f.get("filesize") or f.get("filesize_approx") or 0})
    if not audio:
        audio = [{"label": "%dkbps" % b, "short": "%dkbps" % b, "kbps": b, "filesize": 0} for b in (320, 256, 192, 128, 96, 64)]
    return video, audio


def bytes_per_second(item, ref_duration, audio=False):
    fs = item.get("filesize") or 0
    if fs and ref_duration:
        return fs / float(ref_duration)
    if audio:
        return (item.get("kbps") or 128) * 1000 / 8.0
    h = item.get("height") or 0
    kbps = next((k for hh, k in _RATE_KBPS if h >= hh), 2000 if not h else 300)
    return (kbps + 128) * 1000 / 8.0


def size_text(n):
    if not n:
        return ""
    if n < 1024 * 1024:
        return "~%d KB" % max(1, round(n / 1024))
    mb = n / (1024.0 * 1024.0)
    return "~%.1f GB" % (mb / 1024) if mb >= 1024 else "~%.1f MB" % mb


def video_selector(h):
    """A complete -f expression (the '@' says: use it as it is): the best video up to h PLUS the best audio; else a ready-made format with
    sound up to h; else the lowest video there is (the closest to h when none is that small) PLUS audio; else anything with sound. It
    never ends in a bare 'best', which can quietly be a video without any audio."""
    if not h:
        return "@bv*+ba/b*[acodec!=none]"
    return "@bv*[height<=%d]+ba/b*[height<=%d][acodec!=none]/wv*+ba/bv*+ba/b*[acodec!=none]" % (h, h)


def marker(count, audio):
    return "%s%d:%s" % (MARKER, count, "a" if audio else "v")


def parse_marker(value):
    """'playlist:4:v' -> (4, False); anything else -> None."""
    m = re.match(r"^playlist:(\d+):([va])$", str(value or ""))
    return (int(m.group(1)), m.group(2) == "a") if m else None


class PlaylistState:
    """What is chosen on the playlist card: which items, the quality of each (or one for all), video or audio."""

    def __init__(self, payload):
        self.payload = payload
        n = len(payload["entries"])
        self.audio, self.selected, self.use_global = False, [True] * n, False
        self.row_choice = {"video": [0] * n, "audio": [0] * n}
        self.global_choice = {"video": 0, "audio": 0}

    @property
    def mode(self):
        return "audio" if self.audio else "video"

    def ladder(self):
        return self.payload["ladder_audio" if self.audio else "ladder_video"]

    def toggle(self, i):
        self.selected[i] = not self.selected[i]
        return self.selected[i]

    def set_audio(self, flag):
        self.audio = bool(flag)

    def set_row(self, i, k):
        self.row_choice[self.mode][i] = k

    def set_global(self, k):
        self.global_choice[self.mode] = k

    def set_use_global(self, flag):
        self.use_global = bool(flag)

    def choice_of(self, i):
        return self.global_choice[self.mode] if self.use_global else self.row_choice[self.mode][i]

    def short_of(self, i):
        return self.ladder()[self.choice_of(i)]["short"]

    def selected_indices(self):
        return [i for i, s in enumerate(self.selected) if s]

    def _bytes(self, i, k):
        return self.payload["entries"][i]["duration"] * bytes_per_second(self.ladder()[k], self.payload.get("ref_duration"), self.audio)

    def selection_label(self):
        """What the dropdown says while 'all in this quality' is off: the real total of what is chosen, title by title."""
        sel = self.selected_indices()
        if not sel:
            return "Nothing selected"
        total = size_text(sum(self._bytes(i, self.choice_of(i)) for i in sel))
        choices = {self.choice_of(i) for i in sel}
        name = self.ladder()[next(iter(choices))]["label"] if len(choices) == 1 else "Mixed qualities"
        return "%s \u2014 %s" % (name, total) if total else name

    def global_labels(self):
        sel = self.selected_indices()
        out = []
        for k, item in enumerate(self.ladder()):
            size = size_text(sum(self._bytes(i, k) for i in sel))
            out.append("%s \u2014 %s" % (item["label"], size) if size else item["label"])
        return out

    def requests(self):
        out = []
        for i in self.selected_indices():
            item, e = self.ladder()[self.choice_of(i)], self.payload["entries"][i]
            if self.audio:
                sel, kbps = None, item.get("kbps") or None
            else:
                sel, kbps = video_selector(item.get("height") or 0), None
            out.append({"url": e["url"], "title": e["title"], "selector": sel, "kbps": kbps, "duration": e["duration"]})
        return out
