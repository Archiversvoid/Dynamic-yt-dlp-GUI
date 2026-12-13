"""yt-dlp / ffmpeg version lookup and updating. No UI in here."""
import json
import os
import shutil
import zipfile
import tarfile
import subprocess
import sys
import urllib.request
from pathlib import Path
from datetime import datetime
from src.core import platform_info as pi
from src.core.binaries import get_binary_path, load_config, run_version, save_config, set_binary_path
from src.paths import bin_dir, FROZEN, logs_dir, repo_root


def _pkg_version(name):
    if FROZEN and name in ("yt-dlp", "yt_dlp"):          # compiled build: the version of the file in bin\\
        p = get_binary_path("yt-dlp")
        try:
            return run_version(p) if p else None
        except Exception:
            return None
    try:
        from importlib.metadata import version   # reads metadata only; does not import the package
        return version(name)
    except Exception:
        return None


def _ffmpeg_version_text():
    try:
        exe = get_binary_path("ffmpeg")
        if not exe:
            return "Not found"
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        out = subprocess.run([str(exe), "-version"], capture_output=True, text=True, timeout=5, creationflags=flags).stdout
        first = out.splitlines()[0] if out else ""
        parts = first.split()
        return parts[2] if len(parts) >= 3 and parts[1] == "version" else (first or "Unknown")
    except Exception:
        return "Unknown"


def _no_window():
    return subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def _ytdlp_version_text():
    v = _pkg_version("yt-dlp")
    if not v:
        for n in ("yt-dlp.exe", "yt-dlp"):
            p = repo_root / n
            if p.exists():
                try:
                    v = subprocess.run([str(p), "--version"], capture_output=True, text=True,
                                       timeout=8, creationflags=_no_window()).stdout.strip() or None
                except Exception:
                    pass
                break
    return "Version " + v if v else "Not installed"


def _ffmpeg_display_text():
    t = _ffmpeg_version_text()
    return t if t in ("Not found", "Unknown") else "Version " + t


def _log_update_error(name, err):
    try:
        d = logs_dir; d.mkdir(parents=True, exist_ok=True)
        with open(d / "update_errors.log", "a", encoding="utf-8") as f:
            f.write("[%s] %s: %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), name, str(err).replace("\n", " ")))
    except Exception:
        pass


UPDATE_SCHEDULES = ["Manual only", "On startup", "Every 2 days", "Every week", "Every 15 days"]
_SCHEDULE_DAYS = {"Every 2 days": 2, "Every week": 7, "Every 15 days": 15}
YTDLP_LATEST_API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
FFMPEG_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FFMPEG_LATEST_URL = "https://www.gyan.dev/ffmpeg/builds/release-version"


def _clear_quarantine(path):
    """macOS: Gatekeeper's quarantine mark on a downloaded program (ours was written by Dynamic itself, but be safe)."""
    if pi.IS_MAC:
        try:
            subprocess.run(["xattr", "-d", "com.apple.quarantine", str(path)], capture_output=True, timeout=10)
        except Exception:
            pass


def _install_ytdlp_exe():
    """Download the latest yt-dlp program for this system (yt-dlp.exe / yt-dlp_macos / yt-dlp_linux ...) into bin\\ and register it."""
    asset = pi.ytdlp_asset_name()
    name = pi.exe_name("yt-dlp")
    part = bin_dir / (name + ".part")
    dest = bin_dir / name
    try:
        req = urllib.request.Request(pi.YTDLP_BASE + asset, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r, open(part, "wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        if part.stat().st_size < 5 * 1024 * 1024:
            raise RuntimeError("The downloaded yt-dlp file is too small - try again")
        with open(part, "rb") as f:
            if not pi.header_ok(pi.OS, f.read(8)):
                raise RuntimeError("The downloaded file isn't a program for this system")
        if not pi.IS_WIN:
            os.chmod(part, 0o755)
        try:
            os.replace(part, dest)
        except PermissionError:
            raise RuntimeError("yt-dlp is in use - wait for downloads to finish and try again")
    finally:
        if part.exists():
            try:
                os.remove(part)
            except OSError:
                pass
    _clear_quarantine(dest)
    set_binary_path("yt-dlp", dest)


def _latest_ytdlp_tag():
    try:
        req = urllib.request.Request(YTDLP_LATEST_API, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8")).get("tag_name") or None
    except Exception:
        return None


def _update_ytdlp():
    """-> ('updated' | 'current', ''). Raises RuntimeError with a short reason.

    From source with the pip package installed: updates the package. Otherwise (and always in the compiled app):
    keeps the standalone yt-dlp.exe in bin\\ current - no download when it already is the latest release."""
    import importlib
    if not FROZEN and _pkg_version("yt-dlp"):
        before = _pkg_version("yt-dlp")
        cmd = [sys.executable, "-m", "pip", "install", "-U", "--disable-pip-version-check", "--no-input",
               "--no-warn-script-location", "--progress-bar", "off", "--timeout", "30", "--retries", "2", "yt-dlp"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, creationflags=_no_window(), stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            err = (r.stderr or r.stdout).strip()
            raise RuntimeError(err.splitlines()[-1][:200] if err else "pip failed")
        importlib.invalidate_caches()
        return ("updated" if _pkg_version("yt-dlp") != before else "current"), ""
    current = get_binary_path("yt-dlp")
    if current is not None and not pi.IS_WIN and Path(current).resolve().parent != Path(bin_dir).resolve():
        return "current", ""                       # installed by the system (apt, Homebrew ...): leave it to the package manager
    latest = _latest_ytdlp_tag()
    if current is not None and latest:
        try:
            installed = run_version(current)
        except Exception:
            installed = ""
        if installed and installed == latest:
            return "current", ""
    _install_ytdlp_exe()
    return "updated", ""


def _update_ffmpeg_windows():
    """-> ('updated' | 'current', version). Windows release build from gyan.dev,
    placed next to the app (the app already looks there first). Checks the
    tiny release-version file first so an up-to-date install costs nothing."""
    if sys.platform != "win32":
        raise RuntimeError("Automatic ffmpeg update is Windows-only")
    import zipfile, tempfile
    ua = {"User-Agent": "Mozilla/5.0"}
    before = _ffmpeg_version_text()
    try:
        with urllib.request.urlopen(urllib.request.Request(FFMPEG_LATEST_URL, headers=ua), timeout=15) as r:
            latest = r.read().decode("utf-8", "ignore").strip()
    except Exception:
        latest = ""
    if latest and before.startswith(latest):
        return "current", before
    tmp_zip = None
    try:
        fd, tmp_zip = tempfile.mkstemp(suffix=".zip"); os.close(fd)
        with urllib.request.urlopen(urllib.request.Request(FFMPEG_ZIP_URL, headers=ua), timeout=30) as r, open(tmp_zip, "wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        with zipfile.ZipFile(tmp_zip) as z:
            wanted = {"ffmpeg.exe": None, "ffprobe.exe": None}
            for member in z.namelist():
                base = member.rsplit("/", 1)[-1].lower()
                if base in wanted and "/bin/" in member:
                    wanted[base] = member
            if not wanted["ffmpeg.exe"]:
                raise RuntimeError("ffmpeg.exe not found in the download")
            for base, member in wanted.items():
                if not member:
                    continue
                part = bin_dir / (base + ".part")
                with z.open(member) as src, open(part, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                try:
                    os.replace(part, bin_dir / base)
                except PermissionError:
                    try: os.remove(part)
                    except OSError: pass
                    raise RuntimeError("%s is in use - try again when nothing is downloading" % base)
    finally:
        if tmp_zip:
            try: os.remove(tmp_zip)
            except OSError: pass
    for base in ("ffmpeg.exe", "ffprobe.exe"):                 # remember where they went (binary_dir.json)
        if (bin_dir / base).is_file():
            set_binary_path(base[:-4], bin_dir / base)
    # Don't run the exe we just wrote to read its version: antivirus (Avast CyberCapture) holds a
    # never-seen-before .exe for analysis, which would stall this for no benefit.
    if latest:
        return "updated", latest
    after = _ffmpeg_version_text()
    return ("current" if after == before else "updated"), after


# ---------------------------------------------------------------- ffmpeg on macOS / Linux
def _remote_stamp(url):
    """Something that changes when the file at `url` does (ETag / Last-Modified / size); '' if it can't be read."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method="HEAD")
        with urllib.request.urlopen(req, timeout=20) as r:
            h = r.headers
            return h.get("ETag") or h.get("Last-Modified") or h.get("Content-Length") or ""
    except Exception:
        return ""


def _place_binary(fileobj, base, label="ffmpeg"):
    part = bin_dir / (base + ".part")
    final = bin_dir / base
    try:
        with open(part, "wb") as f:
            shutil.copyfileobj(fileobj, f, 1024 * 1024)
        with open(part, "rb") as f:
            head = f.read(8)
        if not pi.header_ok(pi.OS, head):
            raise RuntimeError("The %s download isn't a program for this system" % label)
        os.chmod(part, 0o755)
        os.replace(part, final)
    finally:
        if part.exists():
            try:
                os.remove(part)
            except OSError:
                pass
    _clear_quarantine(final)
    return final


def _install_ffmpeg_archive(url, kind):
    """Download a .zip / .tar.xz and take ffmpeg and ffprobe out of it, wherever they sit inside."""
    archive = bin_dir / "ffmpeg-download.part"
    wanted, found = {"ffmpeg", "ffprobe"}, 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(archive, "wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        if kind == "zip":
            with zipfile.ZipFile(archive) as z:
                for info in z.infolist():
                    base = Path(info.filename).name
                    if not info.is_dir() and base in wanted:
                        with z.open(info) as src:
                            _place_binary(src, base)
                        found += 1
        else:
            with tarfile.open(archive, "r:*") as t:
                for m in t.getmembers():
                    base = Path(m.name).name
                    if m.isfile() and base in wanted:
                        src = t.extractfile(m)
                        _place_binary(src, base)
                        found += 1
        if not found:
            raise RuntimeError("The ffmpeg download didn't contain ffmpeg")
    finally:
        if archive.exists():
            try:
                os.remove(archive)
            except OSError:
                pass


def _update_ffmpeg():
    """-> ('updated' | 'current', version text). Windows: the gyan.dev build. macOS/Linux: a build for this system, kept in the
    data folder; an ffmpeg installed by apt / Homebrew is left alone."""
    if pi.IS_WIN:
        return _update_ffmpeg_windows()
    sources = pi.ffmpeg_sources()
    if not sources:
        raise RuntimeError("No ffmpeg download is available for this system (%s %s) - install ffmpeg with your package manager "
                           "or Homebrew, then use 'Load from disk...'" % (pi.OS, pi.ARCH))
    current = get_binary_path("ffmpeg")
    if current is not None and Path(current).resolve().parent != Path(bin_dir).resolve():
        return "current", _ffmpeg_version_text()
    stamp = "|".join(_remote_stamp(u) for u, _ in sources)
    if current is not None and stamp and load_config().get("ffmpeg_stamp") == stamp:
        return "current", _ffmpeg_version_text()
    for url, kind in sources:
        _install_ffmpeg_archive(url, kind)
    for n in ("ffmpeg", "ffprobe"):
        p = bin_dir / n
        if p.is_file():
            set_binary_path(n, p)
    shown = _ffmpeg_version_text()
    if pi.IS_MAC and shown in ("Unknown", "Not found"):
        raise RuntimeError("ffmpeg was downloaded but can't run on this Mac: it is an Intel build, so Apple Silicon needs Rosetta "
                           "('softwareupdate --install-rosetta') - or install ffmpeg with Homebrew ('brew install ffmpeg')")
    if stamp:
        cfg = load_config()
        cfg["ffmpeg_stamp"] = stamp
        save_config(cfg)
    return "updated", shown


# ---------------------------------------------------------------- deno: yt-dlp starts it as a program (no server) to solve YouTube's JavaScript checks
DENO_LATEST_API = "https://api.github.com/repos/denoland/deno/releases/latest"


def _deno_version(path):
    """'deno 2.5.4 (stable, release, ...)' -> '2.5.4' ('' if it can't be read)."""
    parts = run_version(path).split()
    return parts[1] if len(parts) > 1 and parts[0].lower() == "deno" else ""


def _deno_version_text():
    p = get_binary_path("deno")
    if not p:
        return "Not found"
    try:
        return _deno_version(p) or "Unknown"
    except Exception:
        return "Unknown"


def _deno_display_text():
    v = _deno_version_text()
    return "Not installed" if v == "Not found" else "Version " + v


def _latest_deno_tag():
    try:
        req = urllib.request.Request(DENO_LATEST_API, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8")).get("tag_name") or None
    except Exception:
        return None


def _install_deno(tag=None):
    """Download deno (a .zip holding one program) into bin/ and register it."""
    if not pi.deno_supported():
        raise RuntimeError("No deno download is available for this system (%s %s)" % (pi.OS, pi.ARCH))
    name = pi.exe_name("deno")
    archive = bin_dir / "deno-download.part"
    try:
        req = urllib.request.Request(pi.deno_download_url(tag), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(archive, "wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        try:
            with zipfile.ZipFile(archive) as z:
                member = next((i for i in z.infolist() if not i.is_dir() and Path(i.filename).name == name), None)
                if member is None:
                    raise RuntimeError("The deno download didn't contain deno")
                with z.open(member) as src:
                    final = _place_binary(src, name, "deno")
        except zipfile.BadZipFile:
            raise RuntimeError("The deno download isn't valid - try again")
        except PermissionError:
            raise RuntimeError("deno is in use - wait for downloads to finish and try again")
    finally:
        if archive.exists():
            try:
                os.remove(archive)
            except OSError:
                pass
    set_binary_path("deno", final)


def _update_deno():
    """-> ('updated' | 'current', ''). Keeps the standalone deno in bin/ current - no download when it already is the latest."""
    if not pi.deno_supported():
        raise RuntimeError("No deno download is available for this system (%s %s)" % (pi.OS, pi.ARCH))
    current = get_binary_path("deno")
    if current is not None and not pi.IS_WIN and Path(current).resolve().parent != Path(bin_dir).resolve():
        return "current", ""                          # installed by the system (Homebrew, apt ...): leave it to the package manager
    latest = _latest_deno_tag()
    if current is not None:
        if not latest:
            return "current", ""                      # GitHub can't be asked right now: keep what works
        try:
            installed = _deno_version(current)
        except Exception:
            installed = ""
        if installed and installed == latest.lstrip("v"):
            return "current", ""
    _install_deno(latest)
    return "updated", ""
