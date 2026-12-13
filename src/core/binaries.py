"""Where yt-dlp and ffmpeg live, and how the app finds them.

  Windows   bin\\yt-dlp.exe, bin\\ffmpeg.exe, bin\\ffprobe.exe  (next to the app)
  macOS     <data folder>/bin/yt-dlp, ffmpeg, ffprobe  - or an install from Homebrew
  Linux     <data folder>/bin/yt-dlp, ffmpeg, ffprobe  - or one from your package manager

Locations are remembered in binary_dir.json (in the data folder), so the app never has to guess.
Running from source with the yt-dlp Python package installed, that package is used instead of the yt-dlp program.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from src.core import platform_info as pi
from src.paths import FROZEN, app_dir, bin_dir, binary_config

_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
# A GUI app on macOS doesn't inherit the shell's PATH, so Homebrew's folders are looked at explicitly
_EXTRA_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")


def _exe(name):
    return pi.exe_name(name)


def load_config():
    try:
        with open(binary_config, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    tmp = Path(str(binary_config) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, binary_config)


def set_binary_path(name, path):
    cfg = load_config()
    cfg[name] = str(path)
    cfg["bin_dir"] = str(bin_dir)
    save_config(cfg)


def _usable(p):
    return p.is_file() and (pi.IS_WIN or os.access(p, os.X_OK))


def _which(name):
    found = shutil.which(name)
    if found:
        return Path(found)
    if not pi.IS_WIN:
        for d in _EXTRA_DIRS:
            p = Path(d) / name
            if _usable(p):
                return p
    return None


def get_binary_path(name):
    """The saved location, else bin/ - and, where a system install is fine, PATH / Homebrew. None if not found.
    A compiled Windows app only trusts its own bin\\, so "not installed" is accurate there."""
    saved = load_config().get(name)
    candidates = [Path(saved)] if saved else []
    candidates.append(bin_dir / _exe(name))
    if not FROZEN:
        candidates.append(app_dir / _exe(name))
    if not FROZEN or not pi.IS_WIN:
        found = _which(_exe(name))
        if found:
            candidates.append(found)
    for c in candidates:
        if _usable(c):
            return c
    return None


def ffmpeg_location():
    """Folder holding ffmpeg (and ffprobe) for yt-dlp's ffmpeg location, or None."""
    p = get_binary_path("ffmpeg")
    return str(p.parent) if p else None


def ytdlp_exe():
    """The yt-dlp program, or None."""
    return get_binary_path("yt-dlp")


def ytdlp_installed():
    if not FROZEN:                       # running from source: a pip-installed yt-dlp counts
        import importlib.util
        if importlib.util.find_spec("yt_dlp") is not None:
            return True
    return ytdlp_exe() is not None


def run_version(path, timeout=30):
    """`<program> --version` -> its first line ('' if it printed nothing)."""
    out = subprocess.run([str(path), "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=timeout, creationflags=_NO_WINDOW, stdin=subprocess.DEVNULL).stdout
    out = (out or "").strip()
    return out.splitlines()[0].strip() if out else ""


def validate_binary(name, path):
    """-> (ok, reason). Checks that `path` really is ffmpeg / ffprobe / yt-dlp - a random program is refused."""
    path = Path(path)
    try:
        if not path.is_file():
            return False, "not a file"
        low = path.name.lower()
        if name == "yt-dlp":
            # yt-dlp.exe on Windows; yt-dlp / yt-dlp_macos / yt-dlp_linux ... elsewhere
            if not low.startswith("yt-dlp") or low.endswith(".exe") != pi.IS_WIN:
                return False, "expected %s" % ("yt-dlp.exe" if pi.IS_WIN else "the yt-dlp program")
        elif low != _exe(name):
            return False, "expected %s" % _exe(name)
        with open(path, "rb") as f:
            header = f.read(8)
        if not pi.header_ok(pi.OS, header):
            return False, "not a program for this system"
        if not pi.IS_WIN and not os.access(path, os.X_OK):
            try:
                os.chmod(path, path.stat().st_mode | 0o111)
            except OSError:
                return False, "not executable"
        if name == "yt-dlp":
            version = run_version(path)
            return (True, version) if re.match(r"^\d{4}\.\d{2}\.\d{2}", version) else (False, "not yt-dlp")
        if name == "deno":
            out = subprocess.run([str(path), "--version"], capture_output=True, text=True, timeout=15, creationflags=_NO_WINDOW,
                                 stdin=subprocess.DEVNULL).stdout
            first = (out or "").strip().splitlines()[0] if (out or "").strip() else ""
            if not first.lower().startswith("deno "):
                return False, "not deno"
            return True, first.split()[1]
        out = subprocess.run([str(path), "-version"], capture_output=True, text=True, timeout=15, creationflags=_NO_WINDOW,
                             stdin=subprocess.DEVNULL).stdout
        first = (out or "").strip().splitlines()[0].lower() if (out or "").strip() else ""
        if not first.startswith(name + " version"):
            return False, "not %s" % name
        return True, first.split()[2] if len(first.split()) > 2 else ""
    except Exception as e:
        return False, "could not be checked (%s)" % type(e).__name__


def register_validated(name, path):
    """Remember a validated binary (and, for ffmpeg, the ffprobe sitting next to it)."""
    path = Path(path)
    set_binary_path(name, path)
    if name == "ffmpeg":
        probe = path.with_name(_exe("ffprobe"))
        if probe.is_file():
            set_binary_path("ffprobe", probe)


def deno_exe():
    """The deno program (yt-dlp starts it to solve YouTube's JavaScript checks), or None."""
    return get_binary_path("deno")


def prepend_bin_to_path():
    """Put bin/ first on PATH (once), so yt-dlp - the program or the Python package - finds deno there."""
    d = str(bin_dir)
    parts = (os.environ.get("PATH") or "").split(os.pathsep)
    if parts and parts[0] == d:
        return
    os.environ["PATH"] = os.pathsep.join([d] + [p for p in parts if p and p != d])
