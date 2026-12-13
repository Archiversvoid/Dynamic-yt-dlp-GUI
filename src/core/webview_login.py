"""The sign-in window - runs as its OWN process, never inside the Qt app, so its event loop can't clash with Qt's.

    Dynamic --webview-login --url <page> --out <file.json> [--title T] [--log <file>] [--t0 <epoch>] [--storage <folder>]
    python3 webview_login.py --url ... --out ...            Linux: the system python (see cookie_capture.py)

It opens the site's login page in the system's own web engine (Edge WebView2 / WebKit / WebKitGTK, through pywebview), keeps
collecting the cookies while you sign in, and when you close the window writes them to the JSON file for Dynamic.
Exit code: 0 cookies saved, 2 none, 3 no web engine available (the reason is in the file), 1 bad arguments.

However it ends, the process LEAVES through os._exit(): a web-engine thread left stuck after the window closed must never
keep it alive (that made the app wait for ever and nothing was saved). Only the standard library and pywebview are used.

Switches for testing (environment variables):
    DYNAMIC_WEBVIEW_UA = native | firefox | <any user agent>     default: Firefox-style for Google/YouTube only, the engine's own elsewhere
    DYNAMIC_WEBVIEW_PRIVATE = 1                                   a private window: nothing stays in the web engine afterwards
"""
import importlib.metadata
import json
import os
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

FIREFOX_VERSION = "146.0"        # shown in the user agent; sites only check that the browser isn't ancient
POLL_SECONDS = 0.5
_GOOGLE = ("google.com", "youtube.com", "youtube-nocookie.com")


def _firefox_ua(platform=None):
    p = platform or sys.platform
    if p == "win32":
        system = "Windows NT 10.0; Win64; x64"
    elif p == "darwin":
        system = "Macintosh; Intel Mac OS X 10.15"
    else:
        system = "X11; Linux x86_64"
    return "Mozilla/5.0 (%s; rv:%s) Gecko/20100101 Firefox/%s" % (system, FIREFOX_VERSION, FIREFOX_VERSION)


def user_agent(url=None, platform=None):
    """None = the web engine's own user agent. Google's sign-in refuses embedded browsers, so Google/YouTube get a Firefox-style
    one; every other site gets the engine's own (a Firefox name on a Chromium engine trips the bot checks of Reddit and Vimeo)."""
    forced = (os.environ.get("DYNAMIC_WEBVIEW_UA") or "").strip()
    if forced.lower() in ("native", "engine", "default"):
        return None
    if forced.lower() == "firefox":
        return _firefox_ua(platform)
    if forced:
        return forced
    host = (urlparse(url or "").hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in _GOOGLE):
        return _firefox_ua(platform)
    return None


def _expires_epoch(m, now):
    """Seconds since 1970 when the cookie ends, 0 for a session cookie."""
    age = m["max-age"] if "max-age" in m else ""
    try:
        if str(age).strip():
            return max(0, int(now + int(float(age))))
    except (TypeError, ValueError):
        pass
    raw = m["expires"] if "expires" in m else ""
    if isinstance(raw, (int, float)):
        return max(0, int(raw))
    raw = str(raw or "").strip()
    if not raw:
        return 0
    try:
        return max(0, int(float(raw)))
    except ValueError:
        pass
    for parse in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            d = parse(raw)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return max(0, int(d.timestamp()))
        except (TypeError, ValueError, IndexError, OverflowError, OSError):
            continue
    return 0


def cookie_from_morsel(m, host, now=None):
    """One http.cookies.Morsel -> {domain, path, name, value, secure, httponly, expires}, or None."""
    now = int(now if now is not None else time.time())
    try:
        name = m.key
        domain = ((m["domain"] if "domain" in m else "") or host or "").strip()
        if not name or not domain:
            return None
        return {"domain": domain, "path": (m["path"] if "path" in m else "") or "/", "name": name, "value": m.value,
                "secure": bool(m["secure"]) if "secure" in m else False,
                "httponly": bool(m["httponly"]) if "httponly" in m else False, "expires": _expires_epoch(m, now)}
    except Exception:
        return None


class _Log:
    """logs/login_capture.log: what the window did and when (seconds since the click on Open ...)."""
    def __init__(self, path, t0):
        self.path = path
        try:
            self.t0 = float(t0) if t0 else time.time()
        except ValueError:
            self.t0 = time.time()

    def write(self, msg):
        if not self.path:
            return
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write("t+%5.2fs  %s\n" % (time.time() - self.t0, msg))
        except OSError:
            pass


def _fix_stdio():
    for name, mode in (("stdout", "w"), ("stderr", "w"), ("stdin", "r")):      # a windowed build has none of them
        if getattr(sys, name, None) is None:
            setattr(sys, name, open(os.devnull, mode, encoding="utf-8"))


def _write(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def _parse(argv):
    opts, i = {}, 0
    while i < len(argv):
        if argv[i] in ("--url", "--out", "--title", "--log", "--t0", "--storage") and i + 1 < len(argv):
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            i += 1
    return opts


def _engine_help(e):
    if sys.platform == "win32":
        hint = "On Windows it needs the Microsoft Edge WebView2 Runtime (it comes with Windows 11 and with Microsoft Edge)."
    elif sys.platform == "darwin":
        hint = "It uses the WebKit engine that comes with macOS."
    else:
        hint = "On Linux it needs GTK and WebKitGTK (python3-gi and gir1.2-webkit2-4.1 on Debian/Ubuntu)."
    return "The sign-in window couldn't start (%s). %s" % ((str(e)[:160] or type(e).__name__), hint)


def _call_with_timeout(fn, seconds):
    """fn() on a helper thread -> (finished, result). A call that never comes back can't hold the caller."""
    box = {}

    def work():
        try:
            box["r"] = fn()
        except Exception as e:
            box["e"] = e
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(seconds)
    return (not t.is_alive()), box.get("r")


def _run_window(url, out, opts, log):
    try:
        import webview
    except Exception as e:
        log.write("pywebview couldn't be imported: %s" % e)
        _write(out, {"error": "The sign-in window needs pywebview, which couldn't be loaded (%s)." % e})
        return 3
    try:
        version = importlib.metadata.version("pywebview")
    except Exception:
        version = "?"
    ua = user_agent(url)
    gui = {"win32": "edgechromium", "darwin": "cocoa"}.get(sys.platform, "gtk")
    private = os.environ.get("DYNAMIC_WEBVIEW_PRIVATE") == "1"
    storage = opts.get("storage") or os.path.join(tempfile.gettempdir(), "DynamicSignIn")
    log.write("pywebview %s, engine %s, %s window, user agent: %s" % (version, gui, "private" if private else "normal", ua or "the engine's own"))

    jar, lock, last = {}, threading.Lock(), {"url": url}
    state, seen_errors = {"closed": False, "loaded": False, "count": 0, "ua": ""}, []
    kw = {"width": 560, "height": 820, "min_size": (420, 560)}
    try:
        window = webview.create_window(opts.get("title") or "Sign in", url, background_color="#111111", **kw)
    except TypeError:
        window = webview.create_window(opts.get("title") or "Sign in", url, **kw)

    def harvest():
        try:
            batch = window.get_cookies()
        except Exception as e:
            note = "%s: %s" % (type(e).__name__, str(e)[:160])
            if note not in seen_errors and len(seen_errors) < 5:
                seen_errors.append(note)
                log.write("get_cookies failed - %s" % note)
            return False
        try:
            current = window.get_current_url() or ""
        except Exception:
            current = ""
        host = urlparse(current).hostname or ""
        with lock:
            if current:
                last["url"] = current
            for sc in batch or []:
                try:
                    morsels = list(sc.values())
                except Exception:
                    continue
                for m in morsels:
                    c = cookie_from_morsel(m, host)
                    if c:
                        jar[(c["domain"], c["path"], c["name"])] = c
            if len(jar) != state["count"]:
                state["count"] = len(jar)
                log.write("cookies collected: %d (%s)" % (len(jar), ", ".join(sorted({k[0] for k in jar})[:6])))
        return True

    def safe_harvest(seconds=3.0):
        finished, result = _call_with_timeout(harvest, seconds)
        if not finished:
            log.write("get_cookies did not answer within %.0fs" % seconds)
        return bool(finished and result)

    def on_loaded(*_a):
        if not state["loaded"]:
            state["loaded"] = True
            log.write("first page loaded")
        safe_harvest()                                           # right after every page load ...
        if ua is None and not state["ua"]:                       # the engine's own identity: yt-dlp must present the same one with these cookies
            finished, value = _call_with_timeout(lambda: window.evaluate_js("navigator.userAgent"), 3.0)
            if finished and isinstance(value, str) and value.strip():
                state["ua"] = value.strip()
                log.write("browser identity: %s" % state["ua"][:120])

    def on_closing(*_a):
        log.write("window closing")
        safe_harvest(2.0)                                        # ... one last look as it closes ...

    def on_closed(*_a):
        state["closed"] = True
        log.write("window closed")

    for name, fn in (("loaded", on_loaded), ("closing", on_closing), ("closed", on_closed)):
        try:
            ev = getattr(window.events, name)
            ev += fn
        except Exception:
            pass

    def poll():                                                  # ... and every half second in between
        ever, misses = False, 0
        while not state["closed"]:
            time.sleep(POLL_SECONDS)
            if state["closed"]:
                break
            if safe_harvest():
                ever, misses = True, 0
            else:
                misses += 1
                if misses >= (4 if ever else 120):               # gone (after it had opened) / never opened
                    break

    poller = threading.Thread(target=poll, daemon=True)
    poller.start()
    kwargs = {"gui": gui, "private_mode": private}
    if ua:
        kwargs["user_agent"] = ua
    if not private:
        try:
            os.makedirs(storage, exist_ok=True)
            kwargs["storage_path"] = storage                     # a profile that stays: faster next time, and the site's own checks work
        except OSError:
            pass
    try:
        try:
            webview.start(**kwargs)                              # blocks until the window is closed
        except TypeError:                                        # an older pywebview without one of these options
            kwargs.pop("private_mode", None)
            kwargs.pop("storage_path", None)
            webview.start(**kwargs)
    except Exception as e:
        log.write("webview.start failed: %s: %s" % (type(e).__name__, e))
        _write(out, {"error": _engine_help(e)})
        return 3
    state["closed"] = True
    poller.join(2)
    with lock:
        cookies = list(jar.values())
    _write(out, {"cookies": cookies, "url": last["url"], "user_agent": state["ua"]})
    log.write("finished: %d cookies written" % len(cookies))
    return 0 if cookies else 2


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    _fix_stdio()
    opts = _parse(argv)
    url, out = opts.get("url"), opts.get("out")
    if not url or not out:
        return 1
    log = _Log(opts.get("log"), opts.get("t0"))
    log.write("sign-in window process started")
    try:
        return _run_window(url, out, opts, log)
    except Exception as e:
        import traceback
        log.write("crashed:\n" + traceback.format_exc())
        try:
            _write(out, {"error": "The sign-in window failed (%s: %s)." % (type(e).__name__, str(e)[:120])})
        except OSError:
            pass
        return 3


def run(argv=None):
    """The entry point of the separate process: finish, then leave at once (see the top of this file)."""
    rc = 1
    try:
        rc = main(argv)
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        os._exit(rc)


if __name__ == "__main__":
    run()
