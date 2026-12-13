"""The Cookies page's card: one per saved site."""
from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QDesktopServices, QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from theme import ss as _ss
from src.core.cookies import expiry_parts
from src.ui.styles import CARD_BG, TEAL_ACCENT, TEXT_MAIN, TEXT_MUTED


def _flat_button(text, color, size, hover=None):
    b = QPushButton(text)
    b.setFlat(True)
    b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    _ss(b, f"QPushButton {{ color: {color}; font-size: {size}px; background: transparent; border: none; padding: 0px; text-align: left; }}"
           f"{(' QPushButton:hover { color: %s; }' % hover) if hover else ''}")
    return b


class CookieCard(QFrame):
    """One saved login: icon, site name, how many cookies, where it is, Export cookie, an 'Added via import' badge, the trash button
    (click twice to delete) and when the login probably expires."""
    export_requested = Signal(object)
    delete_requested = Signal(object)

    def __init__(self, entry, icons, cookie_pixmap, parent=None, now=None):
        super().__init__(parent)
        self.entry, self._icons, self._armed = entry, icons, False
        self.setObjectName("cookieCard")
        self.setMinimumHeight(190)
        _ss(self, f"QFrame#cookieCard {{ background-color: {CARD_BG}; border: 1px solid #2A2A2A; border-radius: 16px; }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(32, 22, 26, 20)
        row.setSpacing(36)
        pic = QLabel()
        pic.setFixedSize(100, 100)
        if cookie_pixmap is not None and not cookie_pixmap.isNull():
            pic.setPixmap(cookie_pixmap)
        _ss(pic, "background: transparent; border: none;")
        row.addWidget(pic, 0, Qt.AlignmentFlag.AlignVCenter)

        col = QVBoxLayout()
        col.setSpacing(4)
        self.title_lbl = QLabel(entry["title"])
        _ss(self.title_lbl, f"color: {TEXT_MAIN}; font-size: 36px; font-weight: bold; background: transparent; border: none;")
        meta = QHBoxLayout()
        meta.setSpacing(10)
        n = entry["count"]
        self.count_lbl = QLabel("%d cookie%s" % (n, "" if n == 1 else "s"))
        _ss(self.count_lbl, f"color: {TEXT_MUTED}; font-size: 17px; background: transparent; border: none;")
        dot = QLabel("\u00b7")
        _ss(dot, f"color: {TEXT_MUTED}; font-size: 17px; background: transparent; border: none;")
        self.link_btn = _flat_button(entry["url"], "#2D9CF0", 17, "#6CC0FF")
        self.link_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(entry["url"])))
        meta.addWidget(self.count_lbl)
        meta.addWidget(dot)
        meta.addWidget(self.link_btn)
        meta.addStretch(1)
        self.export_btn = _flat_button("Export cookie", TEAL_ACCENT, 17, "#1ED6B8")
        self.export_btn.clicked.connect(lambda: self.export_requested.emit(self.entry))
        col.addWidget(self.title_lbl)
        col.addLayout(meta)
        col.addWidget(self.export_btn, 0, Qt.AlignmentFlag.AlignLeft)
        if entry["source"] == "imported":
            self.badge = QLabel("Added via import")
            _ss(self.badge, f"color: {TEAL_ACCENT}; font-size: 16px; background-color: #0F3D38; border: none; border-radius: 14px; padding: 5px 14px;")
            col.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignLeft)
        col.addStretch(1)
        row.addLayout(col, 1)

        right = QVBoxLayout()
        top = QHBoxLayout()
        top.addStretch(1)
        self.trash_btn = self._icon_button("trash", "#2A1A1A")
        self.trash_btn.clicked.connect(self._trash_click)
        top.addWidget(self.trash_btn)
        right.addLayout(top)
        right.addStretch(1)
        self.expires_lbl = QLabel("")
        self.expires_lbl.setTextFormat(Qt.TextFormat.RichText)
        _ss(self.expires_lbl, f"color: {TEXT_MUTED}; font-size: 18px; background: transparent; border: none;")
        if entry.get("expires"):
            prefix, value, red = expiry_parts(entry["expires"], now)
            self.expires_lbl.setText(prefix + ("<span style='color:#EF4444'>%s</span>" % value if red else value))
        right.addWidget(self.expires_lbl, 0, Qt.AlignmentFlag.AlignRight)
        row.addLayout(right)

    def _icon_button(self, name, hover_bg):
        b = QPushButton()
        b.setIcon(self._icons.get(name, QIcon()))
        b.setProperty("_icon_name", name)               # the theme switch re-tints icons through this
        b.setIconSize(QSize(30, 30))
        b.setFixedSize(40, 40)
        b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        _ss(b, f"QPushButton {{ background: transparent; border: none; }} QPushButton:hover {{ background: {hover_bg}; border-radius: 10px; }}")
        return b

    def _trash_click(self):
        """Like the Downloads tab: the first click turns the bin red, the second (within 3 s) deletes."""
        if self._armed:
            self.delete_requested.emit(self.entry)
            return
        self._armed = True
        self.trash_btn.setIcon(self._icons.get("trash red", QIcon()))
        self.trash_btn.setProperty("_icon_name", "trash red")
        QTimer.singleShot(3000, self._reset_trash)

    def _reset_trash(self):
        self._armed = False
        try:
            self.trash_btn.setIcon(self._icons.get("trash", QIcon()))
            self.trash_btn.setProperty("_icon_name", "trash")
        except RuntimeError:                            # the card is gone
            pass
