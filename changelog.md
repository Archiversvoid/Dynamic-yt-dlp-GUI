# Dynamic 1.2.0

Dynamic now runs natively on all three systems.

## What's new
- **macOS** (Apple Silicon and Intel) and **Linux** (x86_64) builds.
- yt-dlp and ffmpeg are downloaded for your system and kept in your user data folder, so they stay up to date and never touch the app itself.
- Dark/light theme follows the system on every platform.
- Opening a second copy brings the running one to the front.
- "Show in folder" uses your system's file manager.

## Downloads
| System | File |
|---|---|
| Windows | `Dynamic-Setup-1.2.0.exe` |
| macOS, Apple Silicon | `Dynamic-1.2.0-macos-arm64.dmg` |
| macOS, Intel | `Dynamic-1.2.0-macos-x86_64.dmg` |
| Linux | `Dynamic-1.2.0-x86_64.AppImage` or `Dynamic-1.2.0-linux-x86_64.tar.gz` |

Each file has a matching `.sha256.txt` to check your download.

## Good to know
- **Not code-signed.** If macOS blocks the app, right-click it and choose Open, or go to System Settings → Privacy & Security → Open Anyway. Windows SmartScreen may also warn: choose More info → Run anyway.
- **Linux:** the AppImage needs FUSE 2 (`sudo apt install libfuse2` on Ubuntu 22.04+). No FUSE? Use the `.tar.gz` and run `Dynamic/Dynamic`. Some desktops have no system tray (stock GNOME); closing the window quits Dynamic there.
- **Updates:** Windows updates inside the app. On macOS and Linux, download the new version from this page.
- **Apple Silicon:** the ffmpeg download is an Intel build and needs Rosetta (`softwareupdate --install-rosetta`), or install ffmpeg with `brew install ffmpeg`.