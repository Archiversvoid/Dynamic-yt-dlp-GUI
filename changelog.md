<html>
<body>
<!--StartFragment--><html><head></head><body><h1>Dynamic 1.3.0 – sign-in, saved cookies and a better YouTube</h1>
<h2>What's new</h2>
<ul>
<li><strong>Sites that ask you to sign in now work.</strong> When a link needs a login (Reddit, Vimeo, YouTube's "confirm you're not a bot" …), Dynamic first retries with a saved login if it has one; otherwise a <strong>Login required</strong> screen opens. Sign in in the window that appears, close it, and the link or download carries on by itself.</li>
<li><strong>Settings &gt; Cookies.</strong> Every saved login is a card: the site, how many cookies, an estimate of when it expires, <strong>Export cookie</strong> (Netscape format) and a bin (click twice to delete). <strong>Import</strong> takes a <code>cookies.txt</code> from your browser; imported logins are kept apart and marked "Added via import". A site has one login at a time.</li>
<li><strong>deno</strong> is installed with yt-dlp and ffmpeg (first-run setup or Settings &gt; Update, with a "From disk…" option and a reminder toast if it's missing). It runs only when YouTube needs it – no server.</li>
<li><strong>Better YouTube.</strong> Dynamic no longer forces YouTube's older client list, so yt-dlp can offer the qualities it can currently get. A link is looked at once: the download reuses that result, so the JS puzzle isn't solved twice and the quality you picked is the one that downloads.</li>
<li><strong>Fewer wasted waits.</strong> "Page needs to be reloaded" is no longer retried blindly; with no saved login you go straight to the sign-in screen, and a login that worked is used from the start next time.</li>
<li><strong>Connection fallback.</strong> If <code>yt-dlp.exe</code> can't connect (DNS or network errors), Dynamic retries through its own connection. Details are in <code>logs/network.log</code>.</li>
<li><strong>Toasts while a link is processed:</strong> "Cookies are in use" and "deno is solving a JS puzzle".</li>
</ul>
<h2>Downloads</h2>

System | File
-- | --
Windows | Dynamic-Setup-1.3.0.exe
macOS, Apple Silicon | Dynamic-1.3.0-macos-arm64.dmg
macOS, Intel | Dynamic-1.3.0-macos-x86_64.dmg
Linux | Dynamic-1.3.0-x86_64.AppImage or Dynamic-1.3.0-linux-x86_64.tar.gz


<p>Each file has a matching <code>.sha256.txt</code>.</p>
<h2>Good to know</h2>
<ul>
<li><strong>Logins are plain-text files</strong> in Dynamic's data folder (<code>cookies/</code> and <code>cookies_imported/</code>), readable only by you on macOS and Linux. Delete a site's card to sign out of it.</li>
<li><strong>Windows</strong> needs the Microsoft Edge WebView2 Runtime for the sign-in window (included in Windows 11 and Edge). <strong>Linux</strong> needs <code>python3-gi</code> and <code>gir1.2-webkit2-4.1</code> (or your distro's equivalents); without them you can still import a <code>cookies.txt</code>.</li>
<li>If a site still refuses a link right after you sign in, delete its login in Settings &gt; Cookies and sign in again, or import a fresh <code>cookies.txt</code>.</li>
<li>MP3 output tops out at 320 kbps, whatever bitrate the source stream shows.</li>
<li>Not code-signed: if macOS or Windows warns, see the 1.2.0 notes. Windows updates inside the app; macOS and Linux: download the new version from this page.</li>
</ul></body></html><!--EndFragment-->
</body>
</html>
