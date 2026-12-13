# -*- mode: python ; coding: utf-8 -*-
# Dynamic - PyInstaller spec for Windows, macOS and Linux. One-FOLDER builds (macOS also gets a Dynamic.app bundle).
#
#     py build.py  /  python3 build.py        runs this, then makes the installer / .dmg / AppImage
#     python -m PyInstaller Dynamic.spec --noconfirm --clean        (just this step)
#
# Where the read-only app files (icons, font, Terms/Changelog) live:
#   Windows  next to Dynamic.exe - the installer (or this spec, for dist\Dynamic) puts them there
#   macOS / Linux  inside the bundle: they are PyInstaller data files here (src/paths.py reads them from there)
#
# What is deliberately NOT in the build:
#   * PyQt6 / PyQt5     the app uses PySide6 only (two Qt bindings in one build make PyInstaller abort)
#   * Every Qt module the app doesn't import (WebEngine, Qml, Quick, 3D, Charts, PDF, ...)
#   * yt-dlp and ffmpeg they are separate programs the app starts (and downloads for you), never bundled
#   * Windows only: Qt's FFmpeg video backend (~75 MB) - the preview uses Windows' own media engine (launcher.py selects it)
#
# macOS: set DYNAMIC_TARGET_ARCH=universal2 (or arm64 / x86_64) to choose the architecture; by default the machine's own.
import os
import re
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
USE_QT_FFMPEG_BACKEND = False        # Windows only: True keeps Qt's FFmpeg backend (VP9/AV1 previews) at ~75 MB more

ROOT = Path(SPECPATH)


def app_version():
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (ROOT / "src" / "core" / "app_info.py").read_text(encoding="utf-8"))
    return m.group(1) if m else "0.0.0"


def project_modules():
    """Every module under src/, so modules that are only imported dynamically are not missed."""
    mods = ["src", "main", "theme", "setup_wizard"]
    for p in sorted((ROOT / "src").rglob("*.py")):
        m = ".".join(p.relative_to(ROOT).with_suffix("").parts)
        if m.endswith(".__init__"):
            m = m[:-9]
        if m.endswith(".__main__") or m.endswith("Fetcher"):      # Fetcher imports PyQt6 - never bundle it
            continue
        if m not in mods:
            mods.append(m)
    return mods


EXCLUDES = [
    "PyQt5", "PyQt6", "PySide2", "tkinter", "yt_dlp", "matplotlib", "numpy", "scipy", "pandas", "IPython", "pytest", "setuptools", "pip", "wheel",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.QtQuickWidgets", "PySide6.QtQuick3D", "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSensors",
    "PySide6.QtSerialPort", "PySide6.QtSerialBus", "PySide6.QtLocation", "PySide6.QtPositioning", "PySide6.QtRemoteObjects",
    "PySide6.QtScxml", "PySide6.QtStateMachine", "PySide6.QtTextToSpeech", "PySide6.QtWebChannel", "PySide6.QtWebSockets",
    "PySide6.QtHttpServer", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools", "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets", "PySide6.QtConcurrent", "PySide6.QtPrintSupport", "PySide6.QtSpatialAudio",
]

extra_datas = []
if not IS_WIN:
    for _name in ("icons", "assets"):
        if (ROOT / _name).is_dir():
            extra_datas.append((str(ROOT / _name), _name))
    for _pattern in ("TERMS*", "CHANGELOG*"):
        for _f in ROOT.glob(_pattern):
            if _f.is_file():
                extra_datas.append((str(_f), "."))

# >>> login window
# The sign-in window (pywebview) runs as its own process.
#   Windows / macOS: pywebview and its native glue are part of the build; Dynamic starts itself with --webview-login (launcher.py).
#   Linux: pywebview needs GTK and WebKitGTK from the system (PyGObject can't be bundled), so the window runs under the system's
#          python3 - the few pure-Python files it needs ride along in vendor/ (see src/core/cookie_capture.py).
extra_binaries, extra_hidden = [], []


def _collect(pkg):
    try:
        from PyInstaller.utils.hooks import collect_all
        d, b, h = collect_all(pkg)
        extra_datas.extend(d)
        extra_binaries.extend(b)
        extra_hidden.extend(h)
    except Exception as e:
        print("note: could not collect %s for the sign-in window: %s" % (pkg, e))


if IS_WIN:
    for _pkg in ("webview", "clr_loader", "pythonnet"):
        _collect(_pkg)
elif IS_MAC:
    for _pkg in ("webview", "objc", "Foundation", "AppKit", "WebKit", "Quartz", "Security", "PyObjCTools"):
        _collect(_pkg)
else:
    import importlib.util
    for _mod in ("webview", "proxy_tools", "bottle", "typing_extensions"):
        _spec = importlib.util.find_spec(_mod)
        if _spec is None:
            print("note: %s not found - the Linux sign-in window will not work" % _mod)
        elif _spec.submodule_search_locations:
            extra_datas.append((list(_spec.submodule_search_locations)[0], "vendor/" + _mod))
        elif _spec.origin:
            extra_datas.append((_spec.origin, "vendor"))
    extra_datas.append((str(ROOT / "src" / "core" / "webview_login.py"), "vendor"))
# <<< login window

a = Analysis(
    [str(ROOT / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=extra_binaries,
    datas=extra_datas,
    hiddenimports=project_modules() + ["platformdirs"] + extra_hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

# Trim what PyInstaller's Qt hooks still pull in (Windows)
_DROP = []
if IS_WIN:
    _DROP = ["opengl32sw"]                                                   # software OpenGL (~20 MB) - not needed
    if not USE_QT_FFMPEG_BACKEND:
        _DROP += ["avcodec", "avformat", "avutil", "swresample", "swscale", "avdevice", "avfilter", "postproc", "ffmpegmediaplugin"]
if _DROP:
    a.binaries = [b for b in a.binaries if not Path(b[0]).name.lower().startswith(tuple(_DROP))]
a.datas = [d for d in a.datas if not d[0].lower().endswith(".qm")]            # Qt's own translation files

pyz = PYZ(a.pure)

if IS_WIN:
    _icon = ROOT / "icons" / "icon 2.ico"                    # the thumbnail Explorer shows for Dynamic.exe
    if not _icon.exists():
        _icon = ROOT / "icons" / "icon.ico"
elif IS_MAC:
    _icon = Path(os.environ["DYNAMIC_ICNS"]) if os.environ.get("DYNAMIC_ICNS") else None      # made by build.py
else:
    _icon = None
_icon_arg = str(_icon) if (_icon is not None and _icon.exists()) else None

exe_kwargs = {}
if IS_MAC and os.environ.get("DYNAMIC_TARGET_ARCH"):
    exe_kwargs["target_arch"] = os.environ["DYNAMIC_TARGET_ARCH"]
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,           # one-folder build
    name="Dynamic",
    debug=False,
    strip=False,
    upx=False,                       # UPX slows startup and upsets antivirus
    console=False,
    icon=_icon_arg,
    **exe_kwargs,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Dynamic")

if IS_MAC:
    app = BUNDLE(
        coll,
        name="Dynamic.app",
        icon=_icon_arg,
        bundle_identifier="com.archiversvoid.dynamic",
        info_plist={
            "CFBundleName": "Dynamic",
            "CFBundleDisplayName": "Dynamic",
            "CFBundleShortVersionString": app_version(),
            "CFBundleVersion": app_version(),
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )

# >>> app files next to the exe (Windows)
# Put the read-only app files next to Dynamic.exe (the installer does the same), so dist\Dynamic runs on its own
# however this spec was started - the icons, the font, Terms and Changelog, and an empty bin\ folder.
if IS_WIN:
    import shutil
    _dist = Path(DISTPATH) / "Dynamic"
    for _name in ("icons", "assets"):
        if (ROOT / _name).is_dir():
            shutil.copytree(ROOT / _name, _dist / _name, dirs_exist_ok=True)
    for _pattern in ("TERMS*", "CHANGELOG*"):
        for _f in ROOT.glob(_pattern):
            if _f.is_file():
                shutil.copy2(_f, _dist / _f.name)
    (_dist / "bin").mkdir(exist_ok=True)
# <<< app files next to the exe
