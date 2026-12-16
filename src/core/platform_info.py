"""Which system we are on - one place, no side effects (safe to import first).

IS_WIN / IS_MAC / IS_LINUX, OS ("win" | "mac" | "linux"), ARCH ("x86_64" | "arm64" | ...), and the few pure helpers that
decide which download or file name applies to a system. The helpers take the system as arguments, so every platform can be
tested from any machine.
"""
import platform
import sys

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
OS = "win" if IS_WIN else ("mac" if IS_MAC else "linux")


def normalize_arch(machine=None):
    m = (machine if machine is not None else (platform.machine() or "")).lower()
    if m in ("x86_64", "amd64", "x64"):
        return "x86_64"
    if m in ("arm64", "aarch64"):
        return "arm64"
    return m or "unknown"


ARCH = normalize_arch()


def exe_name(name, os_key=None):
    """'ffmpeg' -> 'ffmpeg.exe' on Windows, unchanged elsewhere."""
    return name + ".exe" if (os_key or OS) == "win" else name


YTDLP_BASE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
BTBN = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"


def ytdlp_asset_name(os_key=None, arch=None):
    """The yt-dlp release file for a system (Windows ARM runs the x64 build through Windows' own emulation)."""
    os_key, arch = os_key or OS, arch or ARCH
    if os_key == "win":
        return "yt-dlp.exe"
    if os_key == "mac":
        return "yt-dlp_macos"                      # one universal binary: Apple Silicon and Intel
    if arch == "arm64":
        return "yt-dlp_linux_aarch64"
    if arch.startswith("armv7"):
        return "yt-dlp_linux_armv7l"
    return "yt-dlp_linux"


def ffmpeg_sources(os_key=None, arch=None):
    """[(url, archive kind)] that provide ffmpeg and ffprobe for a system. [] for Windows (its zip is handled on its own)
    and for systems without a known build - the user can then install ffmpeg with a package manager / Homebrew."""
    os_key, arch = os_key or OS, arch or ARCH
    if os_key == "linux" and arch == "x86_64":
        return [(BTBN + "ffmpeg-master-latest-linux64-gpl.tar.xz", "tar")]
    if os_key == "linux" and arch == "arm64":
        return [(BTBN + "ffmpeg-master-latest-linuxarm64-gpl.tar.xz", "tar")]
    if os_key == "mac" and arch == "arm64":
        return [
            ("https://martin-riedl.de", "zip"),
            ("https://martin-riedl.de", "zip"),
        ]
    if os_key == "mac" and arch == "x86_64":
        return [
            ("https://martin-riedl.de", "zip"),
            ("https://martin-riedl.de", "zip"),
        ]
    return []


def header_ok(os_key, header):
    """Does the start of a file look like a program for this system?"""
    if os_key == "win":
        return header[:2] == b"MZ"
    if os_key == "mac":
        return header[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca") or header[:2] == b"#!"
    return header[:4] == b"\x7fELF" or header[:2] == b"#!"


DENO_RELEASES = "https://github.com/denoland/deno/releases/"


def deno_supported(os_key=None, arch=None):
    """Deno publishes programs for x86_64 and arm64 on all three systems."""
    return (arch or ARCH) in ("x86_64", "arm64")


def deno_triple(os_key=None, arch=None):
    """Deno's release name for a system (Windows ARM runs the x64 build through Windows' own emulation)."""
    os_key, arch = os_key or OS, arch or ARCH
    if os_key == "win":
        return "x86_64-pc-windows-msvc"
    if os_key == "mac":
        return "aarch64-apple-darwin" if arch == "arm64" else "x86_64-apple-darwin"
    return "aarch64-unknown-linux-gnu" if arch == "arm64" else "x86_64-unknown-linux-gnu"


def deno_asset_name(os_key=None, arch=None):
    return "deno-%s.zip" % deno_triple(os_key, arch)


def deno_download_url(tag=None, os_key=None, arch=None):
    """The latest release's zip, or a given release's ('v2.5.4')."""
    return DENO_RELEASES + (("download/%s/" % tag) if tag else "latest/download/") + deno_asset_name(os_key, arch)
