"""Saved logins, one folder per site, in the data folder:

    cookies/reddit.com/cookies.txt            what Dynamic collected when you signed in (Netscape format, what yt-dlp's --cookies reads)
    cookies/reddit.com/user_agent.txt         the browser identity they were made with (only for sites that tie cookies to it)
    cookies_imported/reddit.com/...           the same, for a cookies.txt YOU imported (Settings > Cookies): never mixed with the above

A site never touches another site's folder, and a site has ONE login at a time (importing one for a site that already has one is
refused; a fresh sign-in replaces an imported one). The folder is named after the SITE (reddit.com, not www.reddit.com), so every
address of it - old.reddit.com, redd.it - shares one login. Delete a site's folder (or use the trash icon) to sign out of it.
"""
import os
import re
import shutil
import time
from pathlib import Path
from urllib.parse import urlparse

from src.paths import data_dir

SESSION_DAYS = 14          # a cookie the site gave no end date (it would die with the browser) is kept this long
IMPORT_DIRNAME = "cookies_imported"
DEFAULT_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
_HEADER = ("# Netscape HTTP Cookie File\n"
           "# Written by Dynamic - delete this folder to forget this site's login.\n\n")

_ALIASES = {"youtu.be": "youtube.com", "youtube-nocookie.com": "youtube.com", "redd.it": "reddit.com", "twitter.com": "x.com",
            "t.co": "x.com", "fb.watch": "facebook.com"}
_TWO_PART_SUFFIXES = ("co.uk", "com.au", "co.jp", "com.br", "co.in", "com.mx", "co.nz", "co.za")
_SITE_DOMAINS = {      # which cookies belong to a site (everything else the web view collected is left out)
    "youtube.com": ("youtube.com", "google.com"),
    "reddit.com": ("reddit.com", "redd.it"),
    "x.com": ("x.com", "twitter.com"),
    "facebook.com": ("facebook.com", "fb.com"),
}
_TRACKING = re.compile(r"^(?:_ga|_gid|_gat|_gcl_|__utm|_hj|ajs_|_uet|_pin_|_scid|_tt_|_clck|_clsk|_fbp$|_fbc$|OptanonConsent$|OptanonAlertBoxClosed$)")
_NAMES = {"youtube.com": "YouTube", "reddit.com": "Reddit", "vimeo.com": "Vimeo", "instagram.com": "Instagram", "x.com": "X",
          "facebook.com": "Facebook", "tiktok.com": "TikTok", "twitch.tv": "Twitch", "soundcloud.com": "SoundCloud",
          "dailymotion.com": "Dailymotion", "pinterest.com": "Pinterest", "linkedin.com": "LinkedIn", "bilibili.com": "Bilibili"}
_AUTH_COOKIES = {      # the cookies that ARE the login: when they end, the login ends
    "youtube.com": {"SAPISID", "__Secure-3PAPISID", "__Secure-1PSID", "__Secure-3PSID", "SID", "LOGIN_INFO"},
    "reddit.com": {"reddit_session", "token_v2"},
    "vimeo.com": {"vimeo", "vimeo_sid"},
    "instagram.com": {"sessionid"},
    "x.com": {"auth_token"},
    "facebook.com": {"c_user", "xs"},
    "tiktok.com": {"sessionid", "sid_tt"},
}


def host_of(url):
    s = str(url or "").strip()
    host = (urlparse(s if "://" in s else "//" + s).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def site_domain(url):
    """'https://music.youtube.com/watch?v=1' -> 'youtube.com'; 'reddit.com' -> 'reddit.com'."""
    host = host_of(url)
    for alias, real in _ALIASES.items():
        if host == alias or host.endswith("." + alias):
            return real
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    keep = 3 if any(host.endswith("." + s) for s in _TWO_PART_SUFFIXES) else 2
    return ".".join(parts[-keep:])


def display_name(site):
    """'youtube.com' -> 'YouTube' ... any other site: its name with a capital ('example.com' -> 'Example')."""
    site = site_domain(site)
    if site in _NAMES:
        return _NAMES[site]
    label = site.split(".")[0] or site or "Unknown"
    return label[:1].upper() + label[1:]


def cookie_domains(site):
    return _SITE_DOMAINS.get(site, (site,))


def _belongs(cookie_domain, site):
    d = str(cookie_domain or "").lstrip(".").lower()
    return any(d == s or d.endswith("." + s) for s in cookie_domains(site))


def site_for_cookie_domain(domain):
    """The site a cookie's domain belongs to ('.google.com' -> 'youtube.com': YouTube's login lives there too)."""
    host = str(domain or "").lstrip(".").lower()
    for site in _SITE_DOMAINS:
        if _belongs(host, site):
            return site
    return site_domain(host)


def _safe(site):
    name = re.sub(r"[^a-z0-9.-]", "_", site_domain(site))
    return "unknown" if name in ("", ".", "..") else name


def _app_site_dir(site):
    return Path(data_dir) / "cookies" / _safe(site)


def _imported_site_dir(site):
    return Path(data_dir) / IMPORT_DIRNAME / _safe(site)


def active_dir(url_or_site):
    """The folder of the login in use: the imported one if there is one (you put it there, so it wins), else Dynamic's own."""
    imp = _imported_site_dir(url_or_site)
    return imp if (imp / "cookies.txt").is_file() else _app_site_dir(url_or_site)


site_dir = active_dir


def cookies_path(url_or_site):
    return active_dir(url_or_site) / "cookies.txt"


def _parse_line(line):
    line = line.rstrip("\r\n")
    httponly = line.startswith("#HttpOnly_")
    if httponly:
        line = line[len("#HttpOnly_"):]
    elif not line.strip() or line.lstrip().startswith("#"):
        return None
    parts = line.split("\t")
    if len(parts) != 7 or not parts[5]:
        return None
    domain, _flag, path, secure, expires, name, value = parts
    try:
        exp = int(float(expires)) if expires.strip() else 0
    except ValueError:
        exp = 0
    return {"domain": domain, "path": path or "/", "name": name, "value": value,
            "secure": secure.strip().upper() == "TRUE", "httponly": httponly, "expires": exp}


def load_cookies(path):
    """{(domain, path, name): cookie} from a Netscape cookies.txt ({} if there is none or it can't be read). Comments and blank lines
    are not cookies; the '#HttpOnly_' lines ARE."""
    jar = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                c = _parse_line(line)
                if c:
                    jar[(c["domain"], c["path"], c["name"])] = c
    except OSError:
        pass
    return jar


def has_cookies(url_or_site):
    return bool(load_cookies(cookies_path(url_or_site)))


def _normalize(c, now):
    """-> (cookie, already_expired), or (None, False) for something unusable."""
    try:
        name = str(c.get("name") or "").strip()
        domain = str(c.get("domain") or "").strip().lower()
        if not name or not domain:
            return None, False
        if not domain.startswith(".") and domain.count(".") == 1:
            domain = "." + domain                        # 'youtube.com' -> '.youtube.com': also sent to www.youtube.com
        exp = int(float(c.get("expires") or 0))
        value = c.get("value")
        value = "" if value is None else str(value)
    except (AttributeError, TypeError, ValueError):
        return None, False
    value = value.replace("\t", " ").replace("\r", "").replace("\n", "")
    cookie = {"domain": domain, "path": str(c.get("path") or "/"), "name": name, "value": value,
              "secure": bool(c.get("secure")), "httponly": bool(c.get("httponly")),
              "expires": exp if exp > 0 else now + SESSION_DAYS * 86400}
    return cookie, 0 < exp <= now


def _line(c):
    return "\t".join([("#HttpOnly_" if c["httponly"] else "") + c["domain"], "TRUE" if c["domain"].startswith(".") else "FALSE",
                      c["path"], "TRUE" if c["secure"] else "FALSE", str(int(c["expires"])), c["name"], c["value"]])


def write_cookies(jar, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(_HEADER)
        for key in sorted(jar):
            f.write(_line(jar[key]) + "\n")
    os.replace(tmp, path)
    if os.name != "nt":
        try:
            os.chmod(path, 0o600)                        # a login is a secret: only this user may read it
        except OSError:
            pass


def _remove_dir(path):
    shutil.rmtree(path, ignore_errors=True)


def merge_cookies(new, url_or_site, now=None, stats=None):
    """Add what the sign-in window collected to the site's cookies.txt -> how many were saved.
    Only the site's own cookies are kept (the web view also holds other sites' and trackers'): a smaller file, no cross-site
    leakage, and no oversized Cookie header (some sites answer that with HTTP 400). A fresh sign-in replaces an imported cookie of
    the same site: there is never more than one login per site."""
    site = site_domain(url_or_site)
    path = _app_site_dir(site) / "cookies.txt"
    now = int(now if now is not None else time.time())
    jar = load_cookies(path)
    saved, seen_domains = 0, set()
    for raw in new or []:
        cookie, expired = _normalize(raw, now)
        if cookie is None:
            continue
        seen_domains.add(cookie["domain"].lstrip("."))
        if not _belongs(cookie["domain"], site) or _TRACKING.match(cookie["name"]):
            continue
        key = (cookie["domain"], cookie["path"], cookie["name"])
        if expired:                                      # the site deleting a cookie
            jar.pop(key, None)
            continue
        jar[key] = cookie
        saved += 1
    jar = {k: v for k, v in jar.items() if v["expires"] <= 0 or v["expires"] > now}
    if stats is not None:
        stats.update(seen=len(new or []), kept=saved, domains=sorted(seen_domains))
    if saved or jar:
        write_cookies(jar, path)
        if saved:
            _remove_dir(_imported_site_dir(site))
    return saved


def user_agent_for(url_or_site):
    """The browser identity the site's cookies were made with (None: yt-dlp's own)."""
    try:
        with open(active_dir(url_or_site) / "user_agent.txt", encoding="utf-8") as f:
            return f.readline().strip() or None
    except OSError:
        return None


def save_user_agent(url_or_site, ua):
    """After a sign-in (Dynamic's own folder)."""
    path = _app_site_dir(url_or_site) / "user_agent.txt"
    ua = (ua or "").strip().splitlines()[0] if (ua or "").strip() else ""
    try:
        if ua:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(ua + "\n", encoding="utf-8")
        elif path.exists():
            path.unlink()
    except OSError:
        pass


def clear_cookies(url_or_site):
    """Forget the site's login wherever it is stored: it is not used again."""
    _remove_dir(_app_site_dir(url_or_site))
    _remove_dir(_imported_site_dir(url_or_site))


delete_site = clear_cookies


# ---------------------------------------------------------------- Settings > Cookies
def estimate_expiry(jar, site):
    """When the login probably ends (epoch seconds): the soonest end among the cookies that ARE the login; for a site we don't know,
    the middle one of all. None if there are no end dates."""
    auth = _AUTH_COOKIES.get(site, set())
    picks = [c["expires"] for c in jar.values() if c["name"] in auth and c["expires"] > 0]
    if picks:
        return min(picks)
    exps = sorted(c["expires"] for c in jar.values() if c["expires"] > 0)
    return exps[len(exps) // 2] if exps else None


def expiry_parts(expires, now=None):
    """-> (prefix, value, red): ('expires in ~', '14d', False); red from 5 days down; ('', 'expired', True) below one day."""
    now = time.time() if now is None else now
    left = (expires - now) / 86400.0
    if left < 1:
        return "", "expired", True
    days = int(left + 0.5)
    return "expires in ~", "%dd" % days, days <= 5


def entries():
    """One entry per site with a login: {site, title, count, url, source ('app' | 'imported'), path, expires}. Dynamic's own first."""
    found = {}
    for source, base in (("app", Path(data_dir) / "cookies"), ("imported", Path(data_dir) / IMPORT_DIRNAME)):
        if not base.is_dir():
            continue
        for d in sorted(base.iterdir()):
            f = d / "cookies.txt"
            jar = load_cookies(f) if (d.is_dir() and f.is_file()) else {}
            if not jar:
                continue
            e = {"site": d.name, "title": display_name(d.name), "count": len(jar), "url": "https://%s/" % d.name, "source": source,
                 "path": f, "expires": estimate_expiry(jar, d.name)}
            if d.name not in found or source == "imported":          # imported wins: it is the one in use
                found[d.name] = e
    return sorted(found.values(), key=lambda e: (e["source"] != "app", e["title"].lower()))


def site_exists(site):
    return bool(load_cookies(_app_site_dir(site) / "cookies.txt")) or bool(load_cookies(_imported_site_dir(site) / "cookies.txt"))


def import_file(path, now=None):
    """Import a cookies.txt (Netscape format) the user made. A file may hold several sites: each gets its own entry in
    cookies_imported/<site>/ (with a user_agent.txt). A site that already has a login (Dynamic's or an imported one) is skipped.
    -> {'status': 'imported' | 'exists' | 'invalid', 'sites': [...imported], 'skipped': [...already there]}"""
    now = int(now if now is not None else time.time())
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError:
        return {"status": "invalid", "sites": [], "skipped": []}
    groups = {}
    for line in text.splitlines():
        c = _parse_line(line)
        if c:
            groups.setdefault(site_for_cookie_domain(c["domain"]), []).append(c)
    imported, skipped = [], []
    for site, items in groups.items():
        kept = {}
        for raw in items:
            cookie, expired = _normalize(raw, now)
            if cookie is None or expired or _TRACKING.match(cookie["name"]):
                continue
            kept[(cookie["domain"], cookie["path"], cookie["name"])] = cookie
        if not kept:
            continue
        if site_exists(site):
            skipped.append(site)
            continue
        folder = _imported_site_dir(site)
        write_cookies(kept, folder / "cookies.txt")
        (folder / "user_agent.txt").write_text(DEFAULT_UA + "\n", encoding="utf-8")
        imported.append(site)
    status = "imported" if imported else ("exists" if skipped else "invalid")
    return {"status": status, "sites": imported, "skipped": skipped}


def export_entry(entry, dest):
    """Write the site's cookies to `dest` in Netscape format (the file already is)."""
    shutil.copyfile(entry["path"], dest)
