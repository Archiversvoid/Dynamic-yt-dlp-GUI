# Dynamic 1.3.0 – sign-in, saved cookies and a better YouTube

## What's new
- **Sites that ask you to sign in now work.** When a link needs a login (Reddit, Vimeo, YouTube's "confirm you're not a bot" …), Dynamic first retries with a saved login if it has one; otherwise a **Login required** screen opens. Sign in in the window that appears, close it, and the link or download carries on by itself.
- **Settings > Cookies.** Every saved login is a card: the site, how many cookies, an estimate of when it expires, **Export cookie** (Netscape format) and a bin (click twice to delete). **Import** takes a `cookies.txt` from your browser; imported logins are kept apart and marked "Added via import". A site has one login at a time.
- **deno** is installed with yt-dlp and ffmpeg (first-run setup or Settings > Update, with a "From disk…" option and a reminder toast if it's missing). It runs only when YouTube needs it – no server.
- **Better YouTube.** Dynamic no longer forces YouTube's older client list, so yt-dlp can offer the qualities it can currently get. A link is looked at once: the download reuses that result, so the JS puzzle isn't solved twice and the quality you picked is the one that downloads.
- **Fewer wasted waits.** "Page needs to be reloaded" is no longer retried blindly; with no saved login you go straight to the sign-in screen, and a login that worked is used from the start next time.
- **Connection fallback.** If `yt-dlp.exe` can't connect (DNS or network errors), Dynamic retries through its own connection. Details are in `logs/network.log`.
- **Toasts while a link is processed:** "Cookies are in use" and "deno is solving a JS puzzle".

## Downloads
| System | File |
|---|---|
| Windows | `Dynamic-Setup-1.3.0.exe` |
| macOS, Apple Silicon | `Dynamic-1.3.0-macos-arm64.dmg` |
| macOS, Intel | `Dynamic-1.3.0-macos-x86_64.dmg` |
| Linux | `Dynamic-1.3.0-x86_64.AppImage` or `Dynamic-1.3.0-linux-x86_64.tar.gz` |

Each file has a matching `.sha256.txt`.

## Good to know
- **Logins are plain-text files** in Dynamic's data folder (`cookies/` and `cookies_imported/`), readable only by you on macOS and Linux. Delete a site's card to sign out of it.
- **Windows** needs the Microsoft Edge WebView2 Runtime for the sign-in window (included in Windows 11 and Edge). **Linux** needs `python3-gi` and `gir1.2-webkit2-4.1` (or your distro's equivalents); without them you can still import a `cookies.txt`.
- If a site still refuses a link right after you sign in, delete its login in Settings > Cookies and sign in again, or import a fresh `cookies.txt`.
- MP3 output tops out at 320 kbps, whatever bitrate the source stream shows.
- Not code-signed: if macOS or Windows warns, see the 1.2.0 notes. Windows updates inside the app; macOS and Linux: download the new version from this page.
