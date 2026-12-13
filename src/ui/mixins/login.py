"""Login required: the screen (src/ui/components/login_page.py) and the sign-in window that collects the cookies.

The window is pywebview in a separate process (src/core/webview_login.py), run on a background thread so the UI never waits
for it (starting a new program can take seconds the first time: antivirus). This mixin checks on it every quarter of a second,
merges what it collected into cookies.txt and then calls the `resume` it was given: the link or download carries on by itself."""
import time

from PySide6.QtCore import QCoreApplication, QTimer

from src.core import cookie_capture
from src.core.cookies import cookies_path, merge_cookies, save_user_agent
from src.paths import cache_dir, logs_dir
from src.ui.components.login_page import LoginRequiredPage


class LoginMixin:
    RETRY_HINT_SECONDS = 600          # asked again for the same site this soon after a sign-in: say it didn't work yet
    POLL_MS = 250

    def _login_page_widget(self):
        page = getattr(self, "_login_page", None)
        if page is None:
            page = LoginRequiredPage(self.stack)
            page.open_requested.connect(self._on_login_open)
            page.cancel_requested.connect(self._on_login_cancel)
            self._login_page, self._login_ctx, self._login_run, self._login_signed = page, None, None, {}
            app = QCoreApplication.instance()
            if app is not None:
                app.aboutToQuit.connect(self._login_shutdown)        # never leave a sign-in window behind
        return page

    def _login_state(self, state, message=""):
        try:
            self._login_page.set_state(state, message)
        except RuntimeError:                                         # the screen is already gone (the app is closing)
            pass

    def _show_login_required(self, auth, resume, cancel):
        """Show the Login required screen. `resume()` runs once the cookies are saved, `cancel()` if the user gives up.
        False (nothing shown) if the screen is already up for something else."""
        page = self._login_page_widget()
        if page.isVisible():
            return False
        auth = auth or {}
        domain = auth.get("domain") or ""
        recent = (time.time() - self._login_signed.get(domain, 0)) < self.RETRY_HINT_SECONDS
        self._login_ctx = {"auth": auth, "resume": resume, "cancel": cancel, "out": None, "log": None}
        page.begin(domain, retry=recent, note=auth.get("note"))
        return True

    def _on_login_open(self):
        ctx = self._login_ctx
        if not ctx or self._login_run is not None:
            return
        out, log = cache_dir / "login_capture.json", logs_dir / "login_capture.log"
        try:
            out.unlink()
        except OSError:
            pass
        try:
            logs_dir.mkdir(parents=True, exist_ok=True)
            log.write_text("")                                       # a fresh log for every attempt
        except OSError:
            pass
        url = ctx["auth"].get("login_url") or ctx["auth"].get("url")
        try:
            program, args, env = cookie_capture.build_command(url, out, log_path=log, t0=time.time(), storage=cache_dir / "webview")
        except cookie_capture.CaptureUnavailable as e:
            self._login_state("error", str(e))
            return
        run = cookie_capture.CaptureRun(program, args, env, out)
        self._login_run, ctx["out"], ctx["log"] = run, out, log
        self._login_state("waiting")
        run.start()
        QTimer.singleShot(self.POLL_MS, self._login_poll)

    def _login_poll(self):
        run, ctx = self._login_run, self._login_ctx
        if run is None or ctx is None:
            return                                                   # cancelled or shut down meanwhile
        if not run.done:
            QTimer.singleShot(self.POLL_MS, self._login_poll)
            return
        self._login_run = None
        self._login_finished(ctx, run)

    def _login_finished(self, ctx, run):
        if run.error:
            self._login_state("error", "The sign-in window couldn't be started (%s)." % run.error)
            return
        cookies, error = cookie_capture.read_result(ctx.get("out"))
        if error:
            self._login_state("error", error)
            return
        site = ctx["auth"].get("domain") or ctx["auth"].get("url")
        saved, stats = 0, {}
        if cookies:
            try:
                saved = merge_cookies(cookies, site, stats=stats)
            except OSError:
                saved = 0
            self._login_log(ctx, "cookies for %s: %d of %d kept (collected on: %s)%s" % (
                site, saved, stats.get("seen", len(cookies)), ", ".join(stats.get("domains", [])[:8]), " -> %s" % cookies_path(site) if saved else ""))
        if saved:
            save_user_agent(site, cookie_capture.read_user_agent(ctx.get("out")))
        if not saved:
            self._login_state("error", "No sign-in was saved. Try again. (Details: %s)" % ctx.get("log"))
            return
        self._login_signed[ctx["auth"].get("domain") or ""] = time.time()
        self._login_ctx = None
        try:
            self._login_page.hide()
        except RuntimeError:
            pass
        if ctx.get("resume"):
            ctx["resume"]()

    def _login_log(self, ctx, msg):
        try:
            with open(ctx.get("log"), "a", encoding="utf-8") as f:
                f.write("        %s\n" % msg)
        except (OSError, TypeError):
            pass

    def _on_login_cancel(self):
        ctx, run = self._login_ctx, self._login_run
        self._login_ctx, self._login_run = None, None
        if run is not None:
            run.cancel()
        try:
            self._login_page.hide()
        except RuntimeError:
            pass
        if ctx and ctx.get("cancel"):
            ctx["cancel"]()

    def _login_shutdown(self):
        """The app is quitting: stop the sign-in window, and touch no widget any more."""
        run, self._login_run, self._login_ctx = getattr(self, "_login_run", None), None, None
        if run is not None:
            run.cancel()

    def _login_tab_changed(self):
        """Another page was picked while the screen only waits for a click: that is a Cancel. (While the window is open it stays.)"""
        page = getattr(self, "_login_page", None)
        if page is not None and page.isVisible() and self._login_run is None:
            self._on_login_cancel()
