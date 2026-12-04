"""Builds Dynamic.

    py build.py                     PyInstaller, completes dist\\Dynamic, makes the installer
    py build.py --installer-only    skip PyInstaller (reuse dist\\Dynamic); refresh the extras and the installer
    py build.py --zip-only          only make the update zip (dist\\Dynamic-<version>-update.zip) from the app already built
    py build.py --version 1.2.3     first write 1.2.3 into src\\core\\app_info.py (the GitHub workflow does this from the tag)
    py build.py --ci                CI mode: a missing installer is an error (the GitHub workflow uses this)
    py build.py --zip              also make the update zip for the first release (normally skipped: nothing to update from)
    py build.py --sign              also code-sign Dynamic.exe and the installer (see SIGNING below)

Needs: Python with PyInstaller + PySide6 installed, and Inno Setup 6.3+.

The icons:  icons\\icon 2.ico  is the thumbnail (Dynamic.exe in Explorer, the installer file, the shortcuts, the installer's
            picture); it is used exactly as it is.   icons\\icon.ico  is what the running app shows (taskbar, tray, window).

Why this is a .py and not a .bat: Windows SmartScreen warns about scripts that came out of a downloaded zip.
It does not do that for a Python script run through `py`.

RELEASING: change APP_VERSION in src\\core\\app_info.py, run this, then publish a GitHub release tagged v<version> with the\ntwo files it lists at the end. Installed copies see the release, download the small update package and replace only\nthe files that changed.\n\nSIGNING (optional): set DYNAMIC_SIGN_PFX (path to your code-signing certificate .pfx) and, if it has one,
DYNAMIC_SIGN_PASS, make sure signtool.exe (Windows SDK) is on PATH, and run with --sign.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist" / "Dynamic"


def step(msg):
    print("\n=== %s ===" % msg, flush=True)


def run(cmd, env=None):
    print("> " + " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=ROOT, check=True, env=env)


# ---------------------------------------------------------------- the rest
def complete_dist():
    """Put the read-only app files next to Dynamic.exe, as the installer does, so dist\\Dynamic runs on its own.
    (Dynamic.spec does the same, so this is only a safety net.)"""
    if not DIST.exists():
        sys.exit("dist\\Dynamic not found - build the app first:  py build.py")
    for name in ("icons", "assets"):
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, DIST / name, dirs_exist_ok=True)
    for pattern in ("TERMS*", "CHANGELOG*"):
        for f in ROOT.glob(pattern):
            if f.is_file():
                shutil.copy2(f, DIST / f.name)
    (DIST / "bin").mkdir(exist_ok=True)
    print("copied icons, assets, Terms and Changelog into dist\\Dynamic")


def app_version():
    """The release version: APP_VERSION in src\\core\\app_info.py (the one place to change)."""
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (ROOT / "src" / "core" / "app_info.py").read_text(encoding="utf-8"))
    return m.group(1) if m else "0.0.0"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _package_files():
    """The app files an update may replace: everything in dist\\Dynamic except bin\\ and our own bookkeeping."""
    for p in sorted(DIST.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(DIST).as_posix()
        if rel.split("/")[0] in ("bin", "_update") or rel == "manifest.json" or ".dynold" in rel:
            continue
        yield rel, p


def make_update_package(version, make_zip=True):
    """Always writes dist\\Dynamic\\manifest.json (the installer ships it, so a later update knows which files to clean up).
    With make_zip, also dist\\Dynamic-<version>-update.zip. -> the zip's path, or None when no zip was made."""
    files = {rel: _sha256(p) for rel, p in _package_files()}
    manifest = json.dumps({"version": version, "files": files}, indent=1)
    (DIST / "manifest.json").write_text(manifest, encoding="utf-8")
    if not make_zip:
        return None
    out = DIST.parent                                # the dist folder, next to the Dynamic folder (never inside it)
    out.mkdir(parents=True, exist_ok=True)
    package = out / ("Dynamic-%s-update.zip" % version)
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("manifest.json", manifest)
        for rel, p in _package_files():
            z.write(p, rel)
    print("update package: %s (%d files, %.0f MB)" % (package.name, len(files), package.stat().st_size / 1048576))
    return package


def sign(path):
    pfx, tool = os.environ.get("DYNAMIC_SIGN_PFX"), shutil.which("signtool")
    if not (pfx and tool):
        print("signing skipped (DYNAMIC_SIGN_PFX not set or signtool.exe not on PATH): %s" % Path(path).name)
        return
    pw = os.environ.get("DYNAMIC_SIGN_PASS")
    run([tool, "sign", "/fd", "SHA256", "/tr", "http://timestamp.digicert.com", "/td", "SHA256", "/f", pfx] + (["/p", pw] if pw else []) + [path])


def write_checksum(path):
    """SHA-256 next to the installer: publish it with the download so people can verify the file."""
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    stem = path.name[:-len(".tar.gz")] if path.name.endswith(".tar.gz") else path.stem
    path.with_name(stem + ".sha256.txt").write_text("%s  %s\n" % (digest, path.name))
    print("SHA-256: %s" % digest)


def find_iscc():
    cands = [shutil.which("ISCC")]
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        cands.append(os.path.join(os.environ.get(var, ""), "Inno Setup 6", "ISCC.exe"))
    cands.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"))
    return next((c for c in cands if c and os.path.isfile(c)), None)


def _arg_value(argv, flag):
    if flag in argv:
        i = argv.index(flag)
        return argv[i + 1] if i + 1 < len(argv) else ""
    return None


def set_version(version):
    """Stamp APP_VERSION in src/core/app_info.py - the one place the app takes its version from. CI passes the git tag's
    version here, so the installed app, the installer and the release can never disagree (a mismatch would make the app
    offer an update to itself forever)."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version or ""):
        sys.exit("--version needs three numbers like 1.2.3 (got %r). Tag releases as v1.2.3." % (version,))
    path = ROOT / "src" / "core" / "app_info.py"
    text = path.read_bytes().decode("utf-8")                     # bytes: keeps the file's line endings as they are
    new, n = re.subn(r'(APP_VERSION\s*=\s*")[^"]*(")', lambda m: m.group(1) + version + m.group(2), text)
    if n != 1:
        sys.exit("could not find APP_VERSION in src/core/app_info.py")
    path.write_bytes(new.encode("utf-8"))


FIRST_RELEASE = "1.1.0"          # the first public version: nothing to update FROM, so it gets an installer only (no update zip)


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)) or (0,)


# ---------------------------------------------------------------- macOS (.dmg) and Linux (AppImage)
APPRUN = '#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\nexec "$HERE/usr/lib/dynamic/Dynamic" "$@"\n'
DESKTOP = ("[Desktop Entry]\nType=Application\nName=Dynamic\nComment=A simple, cutting-edge yt-dlp GUI\nExec=Dynamic\nIcon=dynamic\n"
           "Categories=AudioVideo;Network;\nTerminal=false\nStartupWMClass=Dynamic\n")


def _arch():
    import platform
    m = platform.machine().lower()
    return "arm64" if m in ("arm64", "aarch64") else ("x86_64" if m in ("x86_64", "amd64") else m)


def _pillow():
    try:
        from PIL import Image
        return Image
    except ImportError:
        sys.exit("Pillow is needed to make the macOS/Linux icon:  pip install Pillow")


def _icon_source():
    for n in ("icon 2.ico", "icon.ico"):
        if (ROOT / "icons" / n).exists():
            return ROOT / "icons" / n
    sys.exit("No icon found in the icons folder.")


def make_icns():
    """build/Dynamic.icns for the macOS app, from the .ico (the largest picture in it)."""
    Image = _pillow()
    out = ROOT / "build"
    out.mkdir(exist_ok=True)
    img = Image.open(_icon_source()).convert("RGBA").resize((1024, 1024), Image.LANCZOS)
    dest = out / "Dynamic.icns"
    img.save(dest, format="ICNS")
    return dest


def make_png(size=256):
    """build/dynamic.png: the AppImage's icon."""
    Image = _pillow()
    out = ROOT / "build"
    out.mkdir(exist_ok=True)
    dest = out / "dynamic.png"
    Image.open(_icon_source()).convert("RGBA").resize((size, size), Image.LANCZOS).save(dest, format="PNG")
    return dest


def make_dmg(version, app):
    """Output/Dynamic-<version>-macos-<arch>.dmg: the app plus an Applications shortcut to drag it onto."""
    out = ROOT / "Output"
    out.mkdir(exist_ok=True)
    stage = ROOT / "build" / "dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    shutil.copytree(app, stage / "Dynamic.app", symlinks=True)           # symlinks=True: a .app is full of them
    (stage / "Applications").symlink_to("/Applications")
    dmg = out / ("Dynamic-%s-macos-%s.dmg" % (version, _arch()))
    if dmg.exists():
        dmg.unlink()
    run(["hdiutil", "create", "-volname", "Dynamic", "-srcfolder", stage, "-ov", "-format", "UDZO", dmg])
    return dmg


def make_appimage(version):
    """Output/Dynamic-<version>-<arch>.AppImage from dist/Dynamic (needs appimagetool: on PATH or in $APPIMAGETOOL)."""
    src = ROOT / "dist" / "Dynamic"
    if not (src / "Dynamic").exists():
        sys.exit("BUILD FAILED: dist/Dynamic/Dynamic was not produced.")
    appdir = ROOT / "build" / "Dynamic.AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    (appdir / "usr" / "lib").mkdir(parents=True)
    shutil.copytree(src, appdir / "usr" / "lib" / "dynamic", symlinks=True)
    (appdir / "AppRun").write_text(APPRUN, encoding="utf-8")
    os.chmod(appdir / "AppRun", 0o755)
    (appdir / "dynamic.desktop").write_text(DESKTOP, encoding="utf-8")
    shutil.copyfile(make_png(), appdir / "dynamic.png")
    os.symlink("dynamic.png", appdir / ".DirIcon")
    tool = os.environ.get("APPIMAGETOOL") or shutil.which("appimagetool")
    if not tool:
        sys.exit("appimagetool not found: get it from https://github.com/AppImage/appimagetool/releases and put it on PATH "
                 "(or set APPIMAGETOOL).")
    out = ROOT / "Output"
    out.mkdir(exist_ok=True)
    target = out / ("Dynamic-%s-%s.AppImage" % (version, _arch()))
    run([tool, appdir, target], env={**os.environ, "ARCH": "aarch64" if _arch() == "arm64" else _arch(), "APPIMAGE_EXTRACT_AND_RUN": "1"})
    os.chmod(target, 0o755)
    return target


def make_targz(version):
    """Output/Dynamic-<version>-linux-<arch>.tar.gz: the plain app folder, for systems that can't run an AppImage (no FUSE)."""
    import tarfile
    src = ROOT / "dist" / "Dynamic"
    if not (src / "Dynamic").exists():
        sys.exit("BUILD FAILED: dist/Dynamic/Dynamic was not produced.")
    out = ROOT / "Output"
    out.mkdir(exist_ok=True)
    target = out / ("Dynamic-%s-linux-%s.tar.gz" % (version, _arch()))
    with tarfile.open(target, "w:gz") as t:
        t.add(src, arcname="Dynamic")
    return target


def _pyinstaller(extra_env=None):
    run([sys.executable, "-m", "PyInstaller", "Dynamic.spec", "--noconfirm", "--clean"], env={**os.environ, **(extra_env or {})})


def _summary(version, items):
    print("\n" + "=" * 70)
    print("DONE - release %s. Attach to the GitHub release:" % version)
    for label, path in items:
        print("  %-11s: %s" % (label, path))
    print("=" * 70)


def _main_macos(argv):
    version = app_version()
    print("build.py (macOS %s): makes Output/Dynamic-%s-macos-%s.dmg" % (_arch(), version, _arch()), flush=True)
    step("1/3  Icon")
    icns = make_icns()
    step("2/3  PyInstaller")
    _pyinstaller({"DYNAMIC_ICNS": str(icns)})
    app = ROOT / "dist" / "Dynamic.app"
    if not app.exists():
        sys.exit("BUILD FAILED: dist/Dynamic.app was not produced.")
    run(["codesign", "--force", "--deep", "-s", "-", app])               # ad-hoc signature: Apple Silicon refuses to run unsigned code
    step("3/3  Disk image")
    dmg = make_dmg(version, app)
    write_checksum(dmg)
    _summary(version, [("disk image", dmg)])


def _main_linux(argv):
    version = app_version()
    print("build.py (Linux %s): makes Output/Dynamic-%s-%s.AppImage" % (_arch(), version, _arch()), flush=True)
    step("1/2  PyInstaller")
    _pyinstaller()
    step("2/2  AppImage and .tar.gz")
    image = make_appimage(version)
    write_checksum(image)
    tarball = make_targz(version)
    write_checksum(tarball)
    _summary(version, [("AppImage", image), (".tar.gz", tarball)])


def _main_windows(argv):
    installer_only, do_sign, zip_only = "--installer-only" in argv, "--sign" in argv, "--zip-only" in argv
    ci = "--ci" in argv
    print("build.py: makes the installer (in the Output folder) and, from the second release on, the update zip (in dist)", flush=True)
    wanted = _arg_value(argv, "--version")
    if wanted is not None:
        set_version(wanted)
        print("version set to %s (src/core/app_info.py)" % wanted, flush=True)
    if not zip_only and not installer_only:
        step("1/3  PyInstaller")
        run([sys.executable, "-m", "PyInstaller", "Dynamic.spec", "--noconfirm", "--clean"])
    step("Update zip" if zip_only else "2/3  Extras and update zip")
    complete_dist()
    if do_sign:
        sign(str(DIST / "Dynamic.exe"))
    version = app_version()
    first = _vtuple(version) <= _vtuple(FIRST_RELEASE)
    want_zip = zip_only or "--zip" in argv or not first
    package = make_update_package(version, want_zip)     # always writes manifest.json (the installer ships it); the zip only when wanted
    if package is None:
        print("No update zip for %s: it is the first release, so there is nothing to update from. (--zip forces one.)" % version)
    else:
        write_checksum(package)
    setup = None
    if not zip_only:
        step("3/3  Inno Setup")
        iscc = find_iscc()
        if not iscc:
            print("Inno Setup (ISCC.exe) not found - the installer was NOT built.")
            print("Install Inno Setup 6.3+ (or add ISCC.exe to PATH), then run:  py build.py --installer-only")
        else:
            run([iscc, "/DMyAppVersion=" + version, "Dynamic.iss"])
            setups = sorted((ROOT / "Output").glob("Dynamic-Setup-*.exe"), key=lambda f: f.stat().st_mtime)
            if setups:
                setup = setups[-1]
                if do_sign:
                    sign(str(setup))
                write_checksum(setup)
        if ci and setup is None:
            sys.exit("BUILD FAILED: the installer was not produced.")
    print("\n" + "=" * 70)
    print("DONE - release %s. Attach to the GitHub release:" % version)
    if package is not None:
        print("  update zip : %s   <- what the in-app updater downloads" % package)
    if setup is not None:
        print("  installer  : %s   <- for new installs" % setup)
    print("=" * 70)


def main(argv):
    if sys.platform == "win32":
        return _main_windows(argv)
    wanted = _arg_value(argv, "--version")
    if wanted is not None:
        set_version(wanted)
        print("version set to %s (src/core/app_info.py)" % wanted, flush=True)
    return _main_macos(argv) if sys.platform == "darwin" else _main_linux(argv)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except subprocess.CalledProcessError as e:
        sys.exit("\nBUILD FAILED (exit code %s) - see the messages above." % e.returncode)
