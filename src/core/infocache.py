"""What the first look at a YouTube link found - the address of every stream, already unscrambled by the JS puzzle - kept for a short
while, so the download doesn't have to solve the puzzle (60-100 s on some PCs) a second time, and always sees exactly the qualities the
list showed (a second look can differ: that is how "this bitrate isn't available" happened).

Only YouTube links, only for 25 minutes (the stream addresses stay valid for hours); older files are deleted. If a download from the
kept info fails, the download simply starts again from a fresh look.
"""
import hashlib
import json
import os
import time
from pathlib import Path

from src.paths import cache_dir

MAX_AGE = 25 * 60
KEEP = 24 * 3600


def _dir():
    return Path(cache_dir) / "info"


def _file(url):
    return _dir() / (hashlib.sha1(str(url).strip().encode("utf-8")).hexdigest()[:16] + ".json")


def _prune(d):
    now = time.time()
    try:
        for f in d.iterdir():
            if f.suffix in (".json", ".tmp") and now - f.stat().st_mtime > KEEP:
                f.unlink()
    except OSError:
        pass


def store(url, info):
    """Keep `info` (a JSON-able yt-dlp info dict) for this link. Never raises."""
    try:
        d = _dir()
        d.mkdir(parents=True, exist_ok=True)
        _prune(d)
        f = _file(url)
        tmp = f.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(info, fh)
        os.replace(tmp, f)
    except (OSError, TypeError, ValueError):
        pass


def fresh_path(url, max_age=MAX_AGE):
    f = _file(url)
    try:
        st = f.stat()
        if st.st_size > 2 and time.time() - st.st_mtime <= max_age:
            return f
    except OSError:
        pass
    return None


def discard(url):
    try:
        os.remove(_file(url))
    except OSError:
        pass
