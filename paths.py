"""Where everything lives. Everything else imports its folders from here.

Two kinds of folders:

  app_dir (repo_root)  READ-ONLY program files: icons, Terms/Changelog ...
                       Windows, installed:  the install folder, next to Dynamic.exe (the installer puts the files there)
                       macOS .app / Linux AppImage:  PyInstaller's data folder inside the bundle
                       from source:  the project folder
  data_dir             everything the app WRITES: settings, downloads list, cache, logs, binary_dir.json, bin\\ (not Windows)
                       platformdirs picks the right place:  %APPDATA%\\Dynamic  |  ~/Library/Application Support/Dynamic
                       |  ~/.local/share/Dynamic.   From source: the project folder.
"""
import os
import sys
from pathlib import Path

from src.core.platform_info import IS_WIN

FROZEN = bool(getattr(sys, "frozen", False))


def _frozen_app_dir():
    if IS_WIN:
        return Path(sys.executable).resolve().parent             # the installer puts the app files next to the exe
    return Path(getattr(sys, "_MEIPASS", None) or Path(sys.executable).resolve().parent)    # inside the .app / AppImage


app_dir = _frozen_app_dir() if FROZEN else Path(__file__).resolve().parents[1]
repo_root = app_dir                      # the older name: used for icons/ and the Terms/Changelog files
BASE_DIR = app_dir
ICON_PATH = str(app_dir / "icons" / "icon.ico")      # window, taskbar, tray and toast icon (Qt reads .ico on every system)
src_dir = app_dir / "src"


def _user_data_dir():
    try:
        import platformdirs
        return Path(platformdirs.user_data_dir("Dynamic", appauthor=False, roaming=True))      # roaming only matters on Windows
    except Exception:
        if IS_WIN:
            return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Dynamic"
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "Dynamic"
        return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "Dynamic"


data_dir = Path(os.environ["DYNAMIC_DATA_DIR"]) if os.environ.get("DYNAMIC_DATA_DIR") else (_user_data_dir() if FROZEN else app_dir)
cache_dir = data_dir / "cache"
thumb_dir = cache_dir / "thumbnails"
favicon_dir = cache_dir / "favicons"
logs_dir = data_dir / "logs"
settings_file = data_dir / "settings.json"
downloads_file = data_dir / "downloads.json"
binary_config = data_dir / "binary_dir.json"      # remembers where yt-dlp / ffmpeg / ffprobe are

for _d in (data_dir, cache_dir, thumb_dir, favicon_dir, logs_dir):
    _d.mkdir(parents=True, exist_ok=True)


def _writable(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write_test"
        probe.write_text("x")
        probe.unlink()
        return True
    except OSError:
        return False


# bin/ holds yt-dlp and ffmpeg. Windows: next to the app (if that folder can't be written to - e.g. a Program Files install
# without admin rights - in the data folder instead). macOS/Linux: always in the data folder: an .app or AppImage is read-only.
bin_dir = app_dir / "bin"
if not IS_WIN or not _writable(bin_dir):
    bin_dir = data_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

core_dir = src_dir / "core"
if not FROZEN:                           # running from source: make `import src...`, `import theme` and the bare legacy imports work
    if str(repo_root) not in sys.path: sys.path.insert(0, str(repo_root))
    if src_dir.exists() and str(src_dir) not in sys.path: sys.path.insert(0, str(src_dir))
    if core_dir.exists() and str(core_dir) not in sys.path: sys.path.insert(0, str(core_dir))


def default_download_dir():
    """The user's real Downloads folder (platformdirs knows Windows' relocated-folder setting, macOS and XDG), else ~/Downloads."""
    try:
        import platformdirs
        d = platformdirs.user_downloads_dir()
        if d:
            return str(Path(d))
    except Exception:
        pass
    home_downloads = Path.home() / "Downloads"
    return str(home_downloads) if home_downloads.is_dir() else str(data_dir / "downloads")
