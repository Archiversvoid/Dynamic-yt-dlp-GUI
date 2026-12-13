"""Checks that every helper-program download link in src/core/platform_info.py still works.

Run by the CI before a build (a warning, never a blocker) and by hand:   python scripts/check_downloads.py
A moved or renamed file would otherwise only show up as a failed "Download" button on one system.
"""
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.core import platform_info as pi          # noqa: E402  (plain Python, no Qt)

SYSTEMS = (("win", "x86_64"), ("mac", "arm64"), ("mac", "x86_64"), ("linux", "x86_64"), ("linux", "arm64"))
EXTRA = (("win", "x86_64", "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"),)       # Windows' ffmpeg (src/core/updater.py)


def links():
    found = {}
    for os_key, arch in SYSTEMS:
        found[pi.YTDLP_BASE + pi.ytdlp_asset_name(os_key, arch)] = (os_key, arch)
        found[pi.deno_download_url(None, os_key, arch)] = (os_key, arch)
        for url, _kind in pi.ffmpeg_sources(os_key, arch):
            found[url] = (os_key, arch)
    for os_key, arch, url in EXTRA:
        found[url] = (os_key, arch)
    return found


def main(urlopen=urllib.request.urlopen):
    broken = 0
    for url, (os_key, arch) in sorted(links().items(), key=lambda kv: (kv[1], kv[0])):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="HEAD")
            with urlopen(req, timeout=30):
                print("OK      %-6s %-7s %s" % (os_key, arch, url))
        except Exception as e:
            broken += 1
            print("::warning::BROKEN download link (%s %s): %s -> %s" % (os_key, arch, url, e))
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
