"""Telling "this needs a sign-in" and "the network is the problem" apart from other yt-dlp errors, and what to do about each.

  classify(text)          LOGIN (a sign-in / cookies would help), BAD (HTTP 400), SOFT (a bare 403 / 429), NET (can't connect) or None
  is_reload(text)         YouTube's passing "page needs to be reloaded": worth a quick automatic retry
  offer_signin(...)       show the Login required screen?  (a login error, or a failure on a "stubborn" site - but never again
                          right after a sign-in: then the real error is shown, so there is no loop)
  auth_info(url, ...)     what the Login required screen needs: the site's name, where to sign in, a note
  proxy_url() / note_net  when yt-dlp can't connect: retry through Dynamic's own connection (src/core/dns_proxy.py), and log it
  extract_with_retry()    the silent retries, for code that calls yt-dlp through a function (TrimLoad)
  AuthRequired            raised when the retries didn't help: the user is offered the sign-in
"""
import re
import time

from src.core import dns_proxy
from src.core.cookies import cookies_path, display_name, has_cookies, host_of, site_domain

LOGIN, SOFT, BAD, NET = "login", "soft", "bad", "net"
RELOAD_RETRIES, RELOAD_DELAY = 1, 1.5
STUBBORN_SITES = ("vimeo.com",)        # sites that fail in many ways until you are signed in: a failure offers the sign-in

_LOGIN_PHRASES = (
    "sign in to confirm", "page needs to be reloaded", "login required", "log in required", "login is required",
    "requires login", "requires authentication", "authentication is required", "need to log in", "you must be logged in",
    "please sign in", "use --cookies-from-browser or --cookies", "--cookies-from-browser", "cookies are no longer valid",
    "private video. sign in", "sign in if you've been granted access", "only available for registered users",
    "only works when logged-in", "only works when logged in", "to provide account credentials",
)
_SOFT = re.compile(r"http error (?:403|429)\b|too many requests")
_BAD = re.compile(r"http error 400\b|bad request|cookie too large|headers? too large")
_NET = re.compile(r"could not resolve host|timeout while contacting dns|name or service not known|getaddrinfo failed|"
                  r"temporary failure in name resolution|timed out|network is unreachable|no route to host|connection refused|"
                  r"failed to establish a new connection|unable to connect to proxy|tunnel connection failed|proxyerror|bad gateway")


def _norm(text):
    return " ".join(str(text or "").replace("\u2019", "'").replace("\u2018", "'").lower().split())


def classify(text):
    low = _norm(text)
    if not low:
        return None
    if any(p in low for p in _LOGIN_PHRASES):
        return LOGIN
    if _BAD.search(low):
        return BAD
    if _SOFT.search(low):
        return SOFT
    if _NET.search(low):
        return NET
    return None


def is_reload(text):
    return "page needs to be reloaded" in _norm(text)


def try_cookies(kind, url=None):
    """Worth a retry with the saved cookies: a login problem, a bare 403/429, or (on a stubborn site) a failure we don't recognise."""
    return kind in (LOGIN, SOFT) or (kind is None and url is not None and is_stubborn(url))


def needs_signin(kind, used_cookies):
    """A real login problem. A 400 only counts when cookies were sent: then they are what the site rejects."""
    return kind == LOGIN or (kind == BAD and used_cookies)


def is_stubborn(url):
    return site_domain(url) in STUBBORN_SITES


def offer_signin(kind, used_cookies, url, after_signin=False):
    """Show the Login required screen: for a login problem; on a stubborn site also for other failures while no cookies were used
    (not for a broken connection - a sign-in can't change that). Right AFTER a sign-in (after_signin) never: the cookies were used and
    it still fails, so the real error is shown instead of the screen coming back again and again."""
    if after_signin:
        return False
    return needs_signin(kind, used_cookies) or (is_stubborn(url) and kind != NET and not used_cookies)


# ---- the connection itself: yt-dlp.exe has its own network stack; when it can't connect, retry through Dynamic's (dns_proxy)
_proxy_sites = set()


def prefer_proxy(url):
    return site_domain(url) in _proxy_sites


def remember_proxy(url):
    """Connecting through Dynamic worked for this site: do it that way from now on (until Dynamic is restarted)."""
    _proxy_sites.add(site_domain(url))


def proxy_url():
    try:
        return dns_proxy.url()
    except OSError:
        return None


_cookie_sites = set()


def prefers_cookies(url):
    return site_domain(url) in _cookie_sites


def remember_cookies(url):
    """This site worked with its saved login: start with it next time (no wasted cookie-less try - on YouTube that is a whole JS puzzle)."""
    _cookie_sites.add(site_domain(url))


def note_net(url, via_dynamic, detail):
    """logs/network.log: every connection failure, with the full text yt-dlp gave."""
    try:
        from src.paths import logs_dir
        logs_dir.mkdir(parents=True, exist_ok=True)
        with open(logs_dir / "network.log", "a", encoding="utf-8") as f:
            f.write("%s  %-14s  %s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), "via Dynamic" if via_dynamic else "yt-dlp direct", site_domain(url),
                                             " ".join(str(detail or "").split())[:600]))
    except Exception:
        pass


def network_message(url, detail=""):
    return ("Dynamic couldn't connect to %s (it also tried through its own connection). Check your internet connection, your DNS "
            "(try 1.1.1.1 or 8.8.8.8), any VPN or proxy, and your firewall or antivirus. Details: logs/network.log" % (site_domain(url) or "the site"))


def signin_rejected_message(url, detail=""):
    """Right after a sign-in the site still refuses the link: say what to try instead of only showing its raw error."""
    short = " ".join(str(detail or "").split())[:110]
    return ("Signed in, but %s still refused this link. The saved login may have been rejected: delete it in Settings > Cookies and sign in "
            "again, or import a cookies.txt exported from a private browser window.%s" % (display_name(url), (" (%s)" % short) if short else ""))


_LOGIN_URLS = {
    "youtube.com": "https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2F",
    "instagram.com": "https://www.instagram.com/accounts/login/",
    "reddit.com": "https://www.reddit.com/login/",
    "x.com": "https://x.com/i/flow/login",
    "facebook.com": "https://www.facebook.com/login/",
    "tiktok.com": "https://www.tiktok.com/login",
    "vimeo.com": "https://vimeo.com/log_in",
}


def login_url_for(url):
    domain = site_domain(url)
    return _LOGIN_URLS.get(domain) or "https://%s/" % (host_of(url) or domain)


def auth_info(url, detail="", reason="login"):
    """reason 'login': the site asked for a sign-in. 'error': a stubborn site failed some other way - the screen says so, and Cancel
    shows the real error (info['detail'])."""
    domain = site_domain(url)
    d = " ".join(str(detail or "").split())[:300]
    info = {"url": url, "domain": domain, "login_url": login_url_for(url), "detail": d, "reason": reason}
    if reason == "error":
        short = d[:110].rstrip()
        info["note"] = "Dynamic couldn't load this link%s. Signing in to %s may fix it - or press Cancel to see the error." % ((": " + short) if short else "", domain)
    return info


class AuthRequired(Exception):
    def __init__(self, info):
        super().__init__("Login required")
        self.info = info


def _reload_loop(extract, cookiefile, proxy):
    for i in range(RELOAD_RETRIES + 1):
        try:
            return extract(cookiefile, proxy)
        except Exception as e:
            if i < RELOAD_RETRIES and cookiefile is not None and is_reload(str(e)):         # a retry costs the whole JS puzzle again: only worth it with a login
                time.sleep(RELOAD_DELAY)
                continue
            raise


def _attempt(extract, url, cookiefile):
    """extract(cookiefile, proxy) with the small automatic retries: YouTube's 'page needs to be reloaded', and a connection failure
    (one more try through Dynamic's own connection)."""
    proxy = proxy_url() if prefer_proxy(url) else None
    try:
        return _reload_loop(extract, cookiefile, proxy)
    except Exception as e:
        if proxy or classify(str(e)) != NET:
            raise
        first = e
    note_net(url, False, str(first))
    proxy = proxy_url()
    if proxy is None:
        raise first
    try:
        result = _reload_loop(extract, cookiefile, proxy)
    except Exception as e2:
        if classify(str(e2)) == NET:
            note_net(url, True, str(e2))
        else:
            remember_proxy(url)                          # it connected through Dynamic: this error is something else
        raise
    remember_proxy(url)
    return result


def extract_with_retry(extract, url, prefer_cookies=False):
    """extract(cookiefile or None, proxy or None) -> result (it raises on an error).

    Step A: a login/bot error with this SITE's saved cookies -> one silent retry with them (prefer_cookies=True = right after the user
    signed in: they are used from the start). Step B: still failing with a login error (or the site rejecting the cookies with a 400, or
    a stubborn site failing) -> AuthRequired - but not right after a sign-in (prefer_cookies): then the real error. A connection failure
    -> a plain, helpful error."""
    saved = cookies_path(url) if has_cookies(url) else None
    first = saved if (prefer_cookies or (saved is not None and prefers_cookies(url))) else None
    try:
        result = _attempt(extract, url, first)
        if first is not None:
            remember_cookies(url)
        return result
    except Exception as e:
        kind, err = classify(str(e)), e
    if kind is None and not is_stubborn(url):
        raise err
    used = first is not None
    if first is None and saved is not None and try_cookies(kind, url):
        used = True
        try:
            result = _attempt(extract, url, saved)
            remember_cookies(url)
            return result
        except Exception as e2:
            kind, err = classify(str(e2)), e2
            if kind is None and not is_stubborn(url):
                raise
    if offer_signin(kind, used, url, prefer_cookies):
        raise AuthRequired(auth_info(url, str(err), "login" if needs_signin(kind, used) else "error")) from err
    if kind == NET:
        raise RuntimeError(network_message(url, str(err))) from err
    if prefer_cookies and needs_signin(kind, used):
        raise RuntimeError(signin_rejected_message(url, str(err))) from err
    raise err
