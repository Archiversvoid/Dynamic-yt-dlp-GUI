"""Starting the sign-in window (src/core/webview_login.py) as a separate process. No Qt in here, so it is testable anywhere.

  build_command(url, out)   (program, arguments, environment or None) for the window - raises CaptureUnavailable with a plain reason
  read_result(out)          (cookies, error) from the JSON file the window leaves behind

Windows / macOS: Dynamic starts itself with --webview-login (pywebview is part of the build, see launcher.py).
Linux: pywebview needs GTK and WebKitGTK from the system, which a bundled Python can't carry - so the window runs under the
system's python3, with the few pure-Python files it needs taken from the app's vendor/ folder.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from src.core.platform_info import IS_LINUX
from src.paths import FROZEN, app_dir, data_dir, repo_root

LINUX_HELP = ("The sign-in window needs GTK and WebKitGTK from your system: sudo apt install python3-gi gir1.2-webkit2-4.1 "
              "(Debian/Ubuntu), sudo dnf install python3-gobject webkit2gtk4.1 (Fedora) or sudo pacman -S python-gobject "
              "webkit2gtk-4.1 (Arch). Or put a cookies.txt exported from your browser in %s." % (Path(data_dir) / "cookies" / "<site>"))
_PROBE = ("import gi\n"
          "try:\n    gi.require_version('WebKit2', '4.1')\nexcept ValueError:\n    gi.require_version('WebKit2', '4.0')\n"
          "gi.require_version('Gtk', '3.0')\n"
          "from gi.repository import Gtk, WebKit2\n"
          "import webview\n")
_linux_cache = {}


class CaptureUnavailable(Exception):
    pass


def _system_env(pythonpath=None):
    """The environment for a program of the SYSTEM (not of the bundle): PyInstaller's library path would break it."""
    env = dict(os.environ)
    orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if orig is not None:
        env["LD_LIBRARY_PATH"] = orig
    elif FROZEN:
        env.pop("LD_LIBRARY_PATH", None)
    for k in ("PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        env.pop(k, None)
    if pythonpath:
        env["PYTHONPATH"] = str(pythonpath)
    return env


def _system_pythons():
    found = []
    for p in ("/usr/bin/python3", shutil.which("python3")):
        if p and Path(p).exists() and p not in found:
            found.append(p)
    return found


def _site_dir():
    """Source runs: the folder that holds the installed pywebview (the system python gets it through PYTHONPATH)."""
    spec = importlib.util.find_spec("webview")
    return str(Path(spec.origin).parent.parent) if spec and spec.origin else None


def _has_gtk(python, pythonpath):
    try:
        r = subprocess.run([python, "-c", _PROBE], capture_output=True, timeout=30, env=_system_env(pythonpath), stdin=subprocess.DEVNULL)
        return r.returncode == 0
    except Exception:
        return False


def _linux_python():
    """(python, PYTHONPATH or None) that can open the window, or None."""
    if "py" not in _linux_cache:
        vendor = str(app_dir / "vendor") if FROZEN else _site_dir()
        candidates = [] if FROZEN else [(sys.executable, None)]
        candidates += [(p, vendor) for p in _system_pythons()]
        _linux_cache["py"] = next(((p, pp) for p, pp in candidates if _has_gtk(p, pp)), None)
    return _linux_cache["py"]


def build_command(url, out_path, title="Sign in", log_path=None, t0=None, storage=None):
    args = ["--url", str(url), "--out", str(out_path), "--title", title]
    if log_path:
        args += ["--log", str(log_path)]
    if t0:
        args += ["--t0", "%.3f" % t0]
    if storage:
        args += ["--storage", str(storage)]
    if IS_LINUX:
        found = _linux_python()
        if found is None:
            raise CaptureUnavailable(LINUX_HELP)
        python, pythonpath = found
        script = (app_dir / "vendor" / "webview_login.py") if FROZEN else Path(__file__).with_name("webview_login.py")
        return python, [str(script)] + args, _system_env(pythonpath)
    if FROZEN:
        return sys.executable, ["--webview-login"] + args, None
    if importlib.util.find_spec("webview") is None:
        raise CaptureUnavailable("pywebview isn't installed (pip install pywebview).")
    return sys.executable, [str(repo_root / "launcher.py"), "--webview-login"] + args, None


def read_result(path):
    """-> (cookies, error): what the sign-in window left in its JSON file ([], '' if there is nothing)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, TypeError):
        return [], ""
    if not isinstance(data, dict):
        return [], ""
    return list(data.get("cookies") or []), str(data.get("error") or "")


class CaptureRun:
    """Runs the sign-in window as a child process on a background thread, so the UI thread never waits for it (starting a new
    program can take seconds the first time). The UI polls .done. If the window's result file is there but the process lingers
    (a stuck web-engine thread), the process is stopped after a short grace: the file is what counts."""
    GRACE = 1.5

    def __init__(self, program, args, env, out_path):
        self.out = Path(out_path)
        self.done, self.code, self.error = False, None, ""
        self._program, self._args, self._env = program, list(args), env
        self._proc, self._cancel = None, False

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self):
        self._cancel = True
        self._kill()

    def _kill(self):
        p = self._proc
        if p is not None:
            try:
                p.kill()
            except OSError:
                pass

    def _run(self):
        try:
            kw = {"creationflags": 0x08000000} if os.name == "nt" else {}          # no console flash for python.exe; the window itself is unaffected
            self._proc = subprocess.Popen([self._program] + self._args, env=self._env, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
            seen = None
            while True:
                if self._cancel:
                    self._kill()
                    break
                code = self._proc.poll()
                if code is not None:
                    self.code = code
                    break
                if self.out.exists():
                    seen = seen or time.time()
                    if time.time() - seen > self.GRACE:
                        self._kill()
                        self.code = 0
                        break
                time.sleep(0.15)
        except Exception as e:
            self.error = str(e)[:200]
        self.done = True


def read_user_agent(path):
    """The browser identity the sign-in window reported ('' if none: Google/YouTube, or the file isn't there)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return str(data.get("user_agent") or "") if isinstance(data, dict) else ""
    except (OSError, ValueError, TypeError):
        return ""
