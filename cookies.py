"""Settings > Cookies: the saved logins (one card per site: export / delete), importing a cookies.txt, and the two small toasts that
tell you cookies / deno are at work while a link is being processed."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QFileDialog, QLabel, QVBoxLayout, QWidget

import theme
from theme import ss as _ss
from src.core import cookies as ck
from src.paths import cache_dir, default_download_dir, repo_root
from src.ui.components.controls import ModernScrollArea
from src.ui.components.cookie_widgets import CookieCard
from src.ui.styles import TEXT_MUTED


class CookiesMixin:
    # ---- the page (index 6 of settings_stack), laid out like the Downloads tab: the list and its pill scroll bar run to the window's edge
    def _build_settings_cookies_page(self):
        host = QWidget()
        _ss(host, "background: transparent;")
        self._cookie_lay = QVBoxLayout(host)
        self._cookie_lay.setContentsMargins(0, 0, 32, 16)
        self._cookie_lay.setSpacing(18)
        self._cookie_scroll = ModernScrollArea()
        self._cookie_scroll.setWidget(host)
        self._cookie_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)     # the Downloads tab switches its scroll bar on the same way
        page, _title = self._settings_subpage("Cookies", self._cookie_scroll, expand=True)
        lay = page.layout()
        lay.setContentsMargins(32, 28, 0, 0)
        head = lay.itemAt(0).layout()                       # the header row: back arrow, title, stretch ... and now Import
        head.setContentsMargins(0, 0, 32, 0)
        btn = self._settings_button("Import", primary=True)
        btn.setFixedHeight(44)
        btn.setMinimumWidth(118)
        btn.clicked.connect(self._on_cookies_import)
        head.addWidget(btn)
        return page

    def _cookie_pixmap(self):
        """icons/cookies_set.png at 100 px (decoded at 2x), drawn in a gray that suits the theme."""
        pm = theme.image_pixmap("cookies_set", repo_root / "icons", cache_dir, 200)
        if pm is None or pm.isNull():
            return QPixmap()
        pm.setDevicePixelRatio(2.0)
        return theme.tint_pixmap(pm, "#5F6368" if theme.is_light() else "#A9ABB0")

    def _refresh_cookies_page(self):
        lay = self._cookie_lay
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        entries = ck.entries()
        if not entries:
            empty = QLabel("Saved cookies appear here.")
            _ss(empty, f"color: {TEXT_MUTED}; font-size: 16px; background: transparent; padding: 6px 2px;")
            lay.addWidget(empty)
        pm = self._cookie_pixmap()
        for e in entries:
            card = CookieCard(e, self._icons, pm)
            card.export_requested.connect(self._on_cookie_export)
            card.delete_requested.connect(self._on_cookie_delete)
            lay.addWidget(card)
        lay.addStretch(1)

    # ---- the buttons
    def _on_cookie_export(self, entry):
        start = os.path.join(self.settings.get("download_dir") or default_download_dir(), "%s_cookies.txt" % entry["site"])
        path, _filter = QFileDialog.getSaveFileName(self, "Export cookie", start, "Cookie files (*.txt)")
        if not path:
            return
        if not path.lower().endswith(".txt"):
            path += ".txt"
        try:
            ck.export_entry(entry, path)
        except OSError:
            self._cookie_toast("Couldn't export the cookie")
            return
        self._cookie_toast("Cookie exported", "check")

    def _on_cookie_delete(self, entry):
        ck.delete_site(entry["site"])                       # wherever it was stored: it is not used again
        self._refresh_cookies_page()

    def _on_cookies_import(self):
        path, _filter = QFileDialog.getOpenFileName(self, "Import cookies", os.path.expanduser("~"), "Cookie files (*.txt)")
        if not path:
            return
        res = ck.import_file(path)
        if res["status"] == "imported":
            self._cookie_toast("Cookies imported", "check")
            self._refresh_cookies_page()
        elif res["status"] == "exists":
            self._cookie_toast("Cookie already exist", "info")
        else:
            self._cookie_toast("Invalid cookies")

    def _cookie_toast(self, text, icon=None):
        pm = self._icons.get(icon, QIcon()).pixmap(22, 22) if icon else None
        self.toast_mgr.show_toast(text, icon_pixmap=pm)

    # ---- toasts while a link is being processed (Home / TrimLoad)
    def _show_processing_notice(self, kind, key):
        seen = self.__dict__.setdefault("_notice_seen", set())
        if (key, kind) in seen:
            return                                          # once per link
        if len(seen) > 200:
            seen.clear()
        seen.add((key, kind))
        if kind == "deno":
            self._cookie_toast("deno is solving a JS puzzle", "info")
        elif kind == "cookies":
            self._cookie_toast("Cookies are in use", "cookies")

    def _on_home_notice(self, run_id, kind):
        if run_id == self._proc_run_id:
            self._show_processing_notice(kind, "home:%d" % run_id)
