<p align="center">
  <img src="assets/DYN.png" alt="Dynamic logo" width="120" />
</p>

<h1 align="center">Dynamic</h1>

<h3 align="center">A simple, cutting-edge yt-dlp GUI</h3>

<p align="center">
  <a href="https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/releases/latest"><img src="https://img.shields.io/github/v/release/Archiversvoid/Dynamic-yt-dlp-GUI?color=1fc8aa&label=release" alt="Latest release"></a>
  <a href="https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/releases"><img src="https://img.shields.io/github/downloads/Archiversvoid/Dynamic-yt-dlp-GUI/total?color=1fc8aa" alt="Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Archiversvoid/Dynamic-yt-dlp-GUI?color=1fc8aa" alt="License: GPL-3.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0078d6" alt="Platform: Windows, macOS and Linux">
  <a href="https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/actions/workflows/build.yml"><img src="https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/actions/workflows/build.yml/badge.svg" alt="Build"></a>
  <a href="https://discord.gg/D2x2MVmre"><img src="https://img.shields.io/badge/chat-Discord-5865F2?logo=discord&logoColor=white" alt="Discord"></a>
</p>

<p align="center">
  <b>Dynamic is a free, open-source yt-dlp GUI.</b> Download video and audio from YouTube, YouTube Music, Instagram, TikTok, Reddit, SoundCloud and 1000+ more sites supported by the yt-dlp engine. Licensed under GPL-3.0.
</p>

<p align="center">
  <a href="#installation">Install</a> ·
  <a href="#features">Features</a> ·
  <a href="#trimload-notes">TrimLoad notes</a> ·
  <a href="#security-and-antivirus-warnings">Security</a> ·
  <a href="#build-from-source">Build from source</a> ·
  <a href="#contributing">Contribute</a>
</p>

---

## Screenshots

<p align="center">
  <img src="assets/home.gif" alt="Dynamic reading a link's streams" width="800" /><br/>
  <sub><b>Home</b> – paste a link and Dynamic reads the available streams.</sub>
</p>

<p align="center">
  <img src="assets/trimload.png" alt="TrimLoad previewing a video and trimming it" width="800" /><br/>
  <sub><b>TrimLoad</b> – preview the video, set a start and end, and download only that part.</sub>
</p>

## Features

- **Video or audio** – choose a resolution for video, or switch to audio and pick an MP3 bitrate. An estimated file size is shown before you download.
- **Precision clip trimming (TrimLoad)** – watch a preview, pick the exact start and end, and download only that segment instead of the whole video.
- **Downloads tab** – live progress, speed, ETA and thumbnails for every download. If something fails, you can see the reason why in the error log.
- **Dark and light themes** – follows your systems theme by default, or choose one in Settings.
- **Stays up to date** – one place (Settings > Update) keeps yt-dlp, ffmpeg, deno and Dynamic itself current. Updates replace only the files that changed, and yt-dlp/ffmpeg can update on a schedule.
- **Lives in the tray** – closing the window keeps Dynamic running quietly in the system tray; opening it again just brings it back.
- **First-run guide** – a short setup wizard walks you through the terms and downloads the three helper programs for you.
- **No ads, accounts or analytics.**

## Installation

### Windows installer (recommended)

1. Open the [**latest release**](https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/releases/latest) and download `Dynamic-Setup-x.y.z.exe`.
2. Run it. **Windows or your antivirus may warn you** because the app is not code-signed – see [Security and antivirus warnings](#security-and-antivirus-warnings) for what to do.
3. Leave *Launch Dynamic* ticked on the last page. The setup guide opens, asks you to accept the terms, and offers to download **yt-dlp** and **ffmpeg** (you can skip this and do it later from the Home page or Settings).

**Requirements:** Windows 10 or 11 (64-bit) and an internet connection for the first setup. No administrator rights are needed.

By default Dynamic installs to `%LOCALAPPDATA%\Programs\Dynamic`; you can pick another folder in the installer.

### macOS and Linux

Dynamic also runs natively on macOS (Apple Silicon and Intel) and on Linux (x86_64). These builds are **not code-signed or notarized**, so the system asks for confirmation the first time.

- **macOS:** download `Dynamic-x.y.z-macos-arm64.dmg` (M1/M2/M3/M4) or `Dynamic-x.y.z-macos-x86_64.dmg` (Intel), drag **Dynamic** into *Applications*, then **right-click > Open** the first time (or run `xattr -dr com.apple.quarantine /Applications/Dynamic.app`). Dynamic finds ffmpeg from Homebrew (`brew install ffmpeg`) automatically, or downloads one for you.
- **Linux:** download `Dynamic-x.y.z-x86_64.AppImage`, make it executable (`chmod +x Dynamic-*.AppImage`) and run it. AppImages need FUSE 2 - on Ubuntu 22.04 and newer run `sudo apt install libfuse2` (or start it with `--appimage-extract-and-run`). You may also need `sudo apt install libxcb-cursor0`. No FUSE at all? Use `Dynamic-x.y.z-linux-x86_64.tar.gz` instead: unpack it and run `Dynamic/Dynamic`. If your desktop has no system tray (stock GNOME), closing the window quits Dynamic.
- **Updates:** on macOS and Linux Dynamic still tells you when a new version is out, but you download it from the release page (the in-place updater is Windows-only). yt-dlp and ffmpeg update from **Settings > Update** as usual.

### Updating

Dynamic checks for new releases by itself and shows a notification. Press **Update** and it downloads the new version, swaps in only the files that changed, and offers to restart. You can also check manually under **Settings > Update > Dynamic**. If you press *Remind me later*, the notification stays quiet for 24 hours.

### Uninstalling

Use **Windows Settings > Apps > Installed apps > Dynamic > Uninstall**. The uninstaller asks whether to also delete your settings and download history; your downloaded files are never touched.

## Quick start

**To save a whole video or song (Home):**

1. On the **Home** page, paste a link and press Enter. Dynamic reads the site and shows a card for the video.
2. Choose **Video** or **Audio**, pick a quality or bitrate from the list, and press **Download**.
3. Follow it in the **Downloads** tab.

**To save just a clip (TrimLoad):**

1. Open the **TrimLoad** tab (the scissors icon), paste a link into its own box and press Enter.
2. Watch the preview, then drag the handles or type the **Start** and **End** times.
3. Choose **Video** or **Audio**, pick a quality, and press **Download**.

If yt-dlp or ffmpeg is missing, a notification on the Home and TrimLoad pages lets you download it with one click, or point Dynamic at a copy you already have (**From disk...**).

## How Home works

Home is Dynamic's quick downloader: paste a link, pick what you want, press **Download**. It always saves the **whole** video or audio track, so it needs no preview and is the most dependable way to get something. (For a clip, use [TrimLoad](#how-trimload-works).)

### What you see

Paste a link and press Enter. A progress screen shows Dynamic reading the site, then a card appears with the thumbnail, title, channel, site and length, a **Video / Audio** switch, one list of qualities, and a **Download** button. Pressing it hands the job to the **Downloads** tab.

### The quality and bitrate lists are not hard-coded

Many downloaders show the same fixed list (1080p, 720p, 320 kbps...) whatever you paste. Dynamic builds its lists from what the site actually offers for **that exact link**:

- **Video** – one entry per resolution the site has, highest first. A frame rate is added above 30 fps (for example `1080p 60fps`) and an estimated file size is shown next to each entry. A video that only exists in 480p shows 480p, never a 4K option that wouldn't work. Storyboard thumbnails are ignored. If a site doesn't report a resolution you get *Default Video*, and if it reports no usable streams at all there is a single *Best quality* entry.
- **Audio** – one entry per audio bitrate the site offers, highest first (for example `MP3 160kbps`), with an estimated size. Unknown bitrates show as *Best Audio*. Only when a site reports no audio streams at all does Dynamic fall back to a standard ladder (320, 256, 192, 128, 96 and 64 kbps).
- **Audio-only sites** such as SoundCloud skip the video list entirely.

### What your choice does

- A **video quality** tells yt-dlp to fetch exactly that stream plus the best audio, and merges them into one `.mp4`.
- An **audio bitrate** converts the audio to MP3 at the closest standard MP3 bitrate (a 130 kbps source is encoded at 128).
- **Live and scheduled streams** are turned away with a message.

### Home or TrimLoad?

| | Home | TrimLoad |
| --- | --- | --- |
| Best for | A whole video or song | Just a part of a video |
| Needs a preview | No | Yes |
| Most dependable | Yes | Depends on the site (see the [notes](#trimload-notes)) |

## How TrimLoad works

TrimLoad is a simple video player with live preview capabilities for audio and video sites, but a fair bit happens underneath. Here is how it works behind the scenes.



### 1. Reading the streams

When you paste a link into TrimLoad's own box (*Enter link to trim...*) and press Enter, Dynamic asks **yt-dlp** about the video: title, uploader, length, thumbnail and, most importantly, the list of **streams** the site offers. **Nothing is downloaded at this point.** A site usually offers many streams: several resolutions, video-only and audio-only versions, and sometimes a combined one. Live and scheduled streams are turned away here with a message, because they have no fixed length to trim.

The progress screen you see (*Start > Streams > Process > Preview > Done*) is exactly these steps.

### 2. Picking a stream for the preview

A player can open only **one** address, but many sites keep video and audio apart. So Dynamic tries to choose the single stream that is most likely to play directly, preferring formats that play reliably (usually H.264 MP4), and hands it to the player.

That is why the preview can sometimes be silent (only a video stream was playable) or show **Preview not available** (nothing playable was offered). It is also why the preview is not always the same quality as the file you download.

### 3. The preview player

The preview streams **straight from the website**, so nothing is saved to your disk while you watch. In the installed app it uses Qt's multimedia player with your OS built-in media engine, which keeps Dynamic small; the trade-off is the codec limits described in the [TrimLoad notes](#trimload-notes).

The two handles on the timeline and the **Start** / **End** boxes are kept in sync: drag a handle and the box updates, type a time and the handle moves. Some sites' stream links expire after a few hours, so if a video has been open for a long time and the preview stops, paste the link again.

### 4. Video, audio and the size estimate

The **Video / Audio** switch changes what the quality box offers: resolutions for video, **MP3 bitrates** for audio. Dynamic remembers your choice for each mode.

The **estimated size** is worked out from the quality you picked and the length of your selection, which is why it changes as you drag the handles. It is only an estimate; the final size depends on how the site encoded the video.

### 5. What happens when you press Download

Dynamic does **not** download the whole video and cut it afterwards. Instead:

1. **yt-dlp downloads only your section** (`--download-sections`), in parallel pieces where the site allows it.
2. **ffmpeg makes the cut frame-accurate.** Video can only be cut cleanly at certain "keyframes", so around each cut point a few seconds are re-encoded and the rest is copied untouched (`--force-keyframes-at-cuts`). You get precise cuts without re-encoding the whole clip.
3. **Video:** the best video and audio for your chosen quality are merged into one `.mp4`. **Audio:** the best audio is converted to MP3 at your chosen bitrate, with the cover art and tags embedded.
4. In the installed app the download is done in a temporary working folder inside your download folder and moved into place when it finishes, under a free name (`Title.mp4`, then `Title (1).mp4`, and so on), so nothing is ever overwritten.

This is also why **ffmpeg is required** for trimming, and why a download can succeed even when the preview can't.

### Under the hood

- **Loaded on demand.** The preview engine is heavy, so TrimLoad is built the first time you open it (you may briefly see *Loading TrimLoad…*). Dynamic warms the needed files up in the background right after launch, so it is usually instant.
- **One engine for everything.** The Home page, TrimLoad and the Downloads tab all use the same yt-dlp and ffmpeg that **Settings > Update** keeps current. The installed app runs `yt-dlp.exe` from its `bin` folder.

## TrimLoad notes

> [!NOTE]
> **TrimLoad is not 100% perfect.** The preview depends on what each website allows, so a few things can behave differently from site to site.

- **Some sites don't allow streaming with audio.** The preview may play without sound even though the finished download has it.
- **Some videos show "Preview not available".** The site may not offer a stream that can be played directly. Downloading usually still works – you just can't scrub through the preview first.
- **Some formats can't be previewed.** The preview uses your OS built-in media engine, so a few codecs (for example VP9/AV1) may not play even when downloading them works fine.
- **Live and scheduled streams are not supported** in TrimLoad.
- **The estimated size is only an estimate.** The real file can differ a little.
- Trimming needs **ffmpeg**.

If a site won't preview, you can still save the whole video from the **Home** page, which needs no preview.

If a site behaves badly, please [open an issue](https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/issues) with the link (if it's public) and what you saw.

## Sites that ask you to sign in

Some sites (YouTube's "Sign in to confirm you're not a bot", Reddit, Instagram, age-restricted videos ...) only hand their media to a signed-in visitor. Dynamic deals with it in three steps:

1. It tries without a login.
2. If the site asks for one and a saved login for that site exists (see below), it retries by itself with it.
3. Otherwise the **Login required** screen opens. Click **Open <site>**, sign in in the window that appears and close it. Dynamic saves your cookies and carries on with the link or download by itself.

The sign-in window is your system's own web view (Edge WebView2 on Windows, WebKit on macOS, WebKitGTK on Linux, through pywebview) running as a separate process, so nothing heavy is added to Dynamic. Each site gets its own folder in the data folder (Windows `%APPDATA%\\Dynamic`, macOS `~/Library/Application Support/Dynamic`, Linux `~/.local/share/Dynamic`; next to the project when run from source): `cookies/reddit.com/cookies.txt` (a plain-text Netscape file) and, for some sites, `cookies/reddit.com/user_agent.txt`. Only that site's own cookies are kept, they are only ever sent to that site, and signing in to one site can't overwrite another's. Delete a site's folder to sign out of it. A `cookies.txt` exported from your browser works too: put it in `cookies/<site>/`. If a sign-in doesn't work, `logs/login_capture.log` (in the same data folder) says what the window did. For testing, `DYNAMIC_WEBVIEW_UA=native|firefox` picks the user agent (default: Firefox-style for Google/YouTube only, the engine's own elsewhere) and `DYNAMIC_WEBVIEW_PRIVATE=1` makes the window private. When run from source, Dynamic uses the same standalone yt-dlp program as the compiled app as soon as it is installed (Settings > Update manages that one); `DYNAMIC_USE_PIP_YTDLP=1` uses the pip package instead (for Reddit and similar sites that one needs `pip install "yt-dlp[default,curl-cffi]"`). If yt-dlp can't connect to a site ("Could not resolve host", "timed out") Dynamic retries once with its own connection (a small helper on 127.0.0.1 that only exists for that retry); if that fails too, check your DNS (1.1.1.1 or 8.8.8.8), VPN, proxy and firewall/antivirus - `logs/network.log` has the details. Signing in can't fix a connection problem.

- **Windows** needs the Microsoft Edge WebView2 Runtime (part of Windows 11 and of Microsoft Edge).
- **Linux** needs GTK and WebKitGTK from your system: `sudo apt install python3-gi gir1.2-webkit2-4.1` (Debian/Ubuntu), `sudo dnf install python3-gobject webkit2gtk4.1` (Fedora) or `sudo pacman -S python-gobject webkit2gtk-4.1` (Arch).

## Settings > Cookies

Every saved login is a card: the site's name, how many cookies, its address, **Export cookie** (saves it in Netscape format wherever you pick) and the bin (click twice to delete it - it is not used again). "expires in ~14d" is an estimate of when the login ends; it turns red from 5 days down and says "expired" below one day. **Import** takes a `cookies.txt` (Netscape format) exported from your browser: it is kept in its own `cookies_imported/` folder, marked "Added via import", and a `user_agent.txt` is written next to it. A site has one login at a time: importing one for a site that already has a login says "Cookie already exist", and a fresh sign-in replaces an imported one. While a link is processed, a toast tells you when cookies are in use or when deno is solving YouTube's JS puzzle.

## deno (YouTube)

YouTube makes yt-dlp run a little JavaScript. yt-dlp does that with deno, one small program that is started when needed and stops again. Dynamic downloads it into the same `bin` folder as yt-dlp and ffmpeg (first-run setup, or Settings > Update), keeps it current, and tells yt-dlp where it is. A YouTube link is looked at once: what that found (including the solved puzzle) is kept for 25 minutes and the download reuses it, so it doesn't solve the puzzle again and sees exactly the qualities the list showed.

## Security and antivirus warnings

> [!WARNING]
> **Dynamic is not code-signed.** Code-signing certificates cost money, and a brand-new unsigned program has no reputation yet. Because of that, Windows SmartScreen or your antivirus can warn about the installer or even block it. This is a **false positive**, but you don't have to take my word for it – see below.

**What you might see**

- **Windows SmartScreen – "Windows protected your PC".** Click **More info**, then **Run anyway**.
- **Avast / other antivirus – "checking if the file contains malware" or a quarantine.** Let the scan finish. If the file is quarantined, restore it and add an exception, or submit it to your antivirus vendor as a false positive. The first launch after an update can be scanned again because the file is new.

**How to check for yourself**

- **The source is public.** Everything in this repository is what gets built – read it, or build it yourself (see [Build from source](#build-from-source)).
- **Releases are built automatically by GitHub Actions** from this repository, not on a private machine. You can read the [workflow](.github/workflows/build.yml) and see every build in the *Actions* tab.
- **Compare checksums.** Each release has a `.sha256.txt` file. In PowerShell, run the following in the folder you downloaded to, and compare the result with the file:

  ```powershell
  Get-FileHash .\Dynamic-Setup-x.y.z.exe -Algorithm SHA256
  ```

## Where Dynamic keeps its files

| What | Where |
| --- | --- |
| The app | `%LOCALAPPDATA%\Programs\Dynamic` (or the folder you chose) |
| yt-dlp and ffmpeg | the `bin` folder inside the app folder |
| Settings, download list, cache, logs | `%APPDATA%\Dynamic` |
| Your downloads | your OS **Downloads** folder (change it in Settings) |

## Build from source

Only required if you want to run or modify the code locally.

### Prerequisites

- **OS:** Windows 10/11 (64-bit), macOS (Apple Silicon/Intel), or Linux (x86_64)
- **Python:** [3.12+](https://python.org)
- **Linux dependencies:** `python3-gi`, `gir1.2-webkit2-4.1`, and `libxcb-cursor0`
- **Windows installer packaging:** [Inno Setup 6.3+](https://jrsoftware.org)

### Run from source

```bash
git clone https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI.git
cd Dynamic-yt-dlp-GUI
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt yt-dlp
python3 launcher.py
```



Place `ffmpeg` and `ffprobe` inside a local `bin/` folder, add them to your system `PATH`, or download them via the in-app prompt.

### Build packages & installers

```bash
# Windows (PyInstaller bundle + update zip + Inno Setup installer)
python build.py

# macOS (.app bundle / .dmg) & Linux (AppImage / .tar.gz)
python3 build.py --no-installer
```

## Project structure

```
Dynamic/
├── .github/
│    ├── ISSUE_TEMPLATE/
│    │   ├── bug_report.yml
│    │   └── feature_request.yml
│    └── workflows/
│        ├── build.yml
│        ├── live-desktop-test.yml
│        └── screenshots.yml 
├── assets/
│   ├── DYN.png
│   ├── home.gif
│   ├── home.png
│   └── trimload.png
├── icons/
│   └── ...
├── scripts/
│   └── check_downloads.py
├── src/
│   ├── core/
│   │   ├── __init__.py
│   │   ├── app_info.py
│   │   ├── app_updater.py
│   │   ├── binaries.py
│   │   ├── cookie_capture.py
│   │   ├── cookies.py
│   │   ├── dns_proxy.py
│   │   ├── downloader.py
│   │   ├── Fetcher.py
│   │   ├── infocache.py
│   │   ├── models.py
│   │   ├── notices.py
│   │   ├── platform_info.py
│   │   ├── playlist.py
│   │   ├── playlist_dl.py
│   │   ├── playlist_fetch.py
│   │   ├── prewarm.py
│   │   ├── single_instance.py
│   │   ├── universal_scraper.py
│   │   ├── updater.py
│   │   ├── wake_server.py
│   │   ├── webview_login.py
│   │   ├── ytdlp_auth.py
│   │   └── ytdlp_cli.py
│   ├── ui/
│   │   ├── components/
│   │   │   ├── __init__.py
│   │   │   ├── binary_toast.py
│   │   │   ├── combo.py
│   │   │   ├── controls.py
│   │   │   ├── cookie_widgets.py
│   │   │   ├── login_page.py
│   │   │   ├── navigation.py
│   │   │   ├── overlay.py
│   │   │   ├── playlist_widgets.py
│   │   │   ├── skeleton.py
│   │   │   └── toast.py
│   │   ├── mixins/
│   │   │   ├── __init__.py
│   │   │   ├── about.py
│   │   │   ├── appupdate.py
│   │   │   ├── binaries.py
│   │   │   ├── cookies.py
│   │   │   ├── downloads.py
│   │   │   ├── home.py
│   │   │   ├── login.py
│   │   │   ├── playlist_home.py
│   │   │   ├── settings.py
│   │   │   ├── updates.py
│   │   │   └── window.py
│   │   └── trim/
│   │       ├── __init__.py
│   │       ├── __main__.py
│   │       ├── download.py
│   │       ├── helpers.py
│   │       ├── player.py
│   │       ├── playlist.py
│   │       ├── processing.py
│   │       ├── signals.py
│   │       ├── standalone.py
│   │       ├── tab.py
│   │       ├── ui.py
│   │       └── widgets.py
│   ├── __init__.py
│   └── paths.py
├── .gitattributes
├── .gitignore
├── build.bat
├── build.py
├── changelog.md
├── Dynamic.iss
├── Dynamic.spec
├── launcher.py
├── LICENSE
├── main.py
├── make_zip.py
├── README.md
├── requirements.txt
├── setup_wizard.py
├── TERMS.md
├── theme.py
└── warmup.py
```

## Contributing

Bug reports, ideas and pull requests are welcome.

- **Found a bug or want a feature?** [Open an issue](https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/issues). Please include your OS, the Dynamic version (Settings > Update), what you expected, and what happened. Logs are in `<data-dir>/logs`.
- **Want to change the code?**
1. **Fork** the repository (the *Fork* button, top right).
2. **Clone your fork** and make a branch:
     ```powershell
     git clone https://github.com/<your-username>/Dynamic-yt-dlp-GUI.git
     cd Dynamic-yt-dlp-GUI
     git checkout -b my-change
     ```
3. Make your change, then save and upload it:
     ```powershell
     git add .
     git commit -m "Describe what you changed"
     git push origin my-change
     ```
4. On GitHub, press **Compare & pull request**.

## Community

- 💬 [Discord](https://discord.gg/D2x2MVmre)
- 👽 [Reddit – u/Archivers_void](https://reddit.com/users/Archivers_void)
- 🐛 [Bugs](https://github.com/Archiversvoid/Dynamic-yt-dlp-GUI/issues)

## Disclaimer

Dynamic is a graphical front end for [yt-dlp](https://github.com/yt-dlp/yt-dlp). It does not host, provide or endorse any content. You are responsible for following the terms of service of the sites you download from and the copyright laws that apply to you. Dynamic is not affiliated with yt-dlp, FFmpeg, deno or any website it can download from.

## License and credits

Dynamic is licensed under the **GNU General Public License v3.0** – see [LICENSE](LICENSE).

Built with the help of these projects (downloaded separately; not bundled in the app):

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) – the download engine
- [FFmpeg](https://ffmpeg.org/) – merging, trimming and converting (Windows builds by [gyan.dev](https://www.gyan.dev/ffmpeg/builds/))
- [deno](https://github.com/denoland/deno/) – the JavaScript runtime
- [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/) – the interface
- [PyInstaller](https://pyinstaller.org/) and [Inno Setup](https://jrsoftware.org/isinfo.php) – packaging and the installer
