"""Widgets of the playlist card: the count badge, the rows of the Playlist container, its skeleton loader and the one-time hint."""
import math

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import theme
from theme import ss as _ss
from src.core import playlist
from src.paths import cache_dir, repo_root
from src.ui.components.controls import ModernScrollArea
from src.ui.styles import CARD_BG, TEAL_ACCENT, TEXT_MAIN, TEXT_MUTED

MENU_QSS = ("QMenu { background-color: #1E1E1E; border: 1px solid #2E2E2E; border-radius: 10px; padding: 6px; } "
            "QMenu::item { color: #DDDDDD; padding: 8px 24px; border-radius: 6px; font-size: 15px; } "
            "QMenu::item:selected { background-color: #0F3D38; color: #00BFA5; }")
MARKED_BG = "#0F3D38"          # the sidebar's highlight: a row that has been trimmed (TrimLoad)


def make_tickbox(text):
    """The tick box of the setup wizard."""
    from setup_wizard import TickBox
    try:
        return TickBox(text)
    except TypeError:
        box = TickBox()
        box.setText(text)
        return box


class CountBadge(QFrame):
    """The dark corner label on a thumbnail: '4 videos', centred - a black rectangle (about 10% see-through) whose only rounded corner is
    the one that sits in the thumbnail's corner."""

    def __init__(self, text, parent=None, font_px=24, radius=14, bg="rgba(0, 0, 0, 230)", **_ignored):
        super().__init__(parent)
        self.setObjectName("countBadge")
        self.radius = radius
        self.qss = "QFrame#countBadge { background-color: %s; border: none; border-radius: 0px; border-bottom-right-radius: %dpx; }" % (bg, radius)
        self.setStyleSheet(self.qss)                          # set directly (not through the theme): the badge looks the same in every theme
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 9, 22, 9)
        self.label = QLabel(text)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet(f"color: #FFFFFF; font-size: {font_px}px; background: transparent; border: none;")      # white in the light theme too
        lay.addWidget(self.label, 0, Qt.AlignmentFlag.AlignCenter)
        self.adjustSize()

    def set_text(self, text):
        self.label.setText(text)
        self.adjustSize()

    def place(self, w, h):
        """Bottom-right corner of a w x h thumbnail."""
        self.adjustSize()
        self.move(max(0, w - self.width()), max(0, h - self.height()))


class PlaylistRow(QFrame):
    """'1. The Begining      1080p': right-click selects / deselects it, a click opens it (TrimLoad), the quality opens a menu."""
    toggled = Signal(int)
    clicked = Signal(int)
    quality_clicked = Signal(int, object)

    def __init__(self, index, title, parent=None, compact=False):
        super().__init__(parent)
        self.index, self._selected, self._marked, self._current, self._compact = index, True, False, False, compact
        self.setObjectName("plRow")
        self.setFixedHeight(30 if compact else 46)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(*((12, 0, 6, 0) if compact else (18, 0, 12, 0)))
        lay.setSpacing(8 if compact else 10)
        self.title_lbl = QLabel("%d. %s" % (index + 1, playlist.truncate_title(title)))
        self.quality_btn = QPushButton("")
        self.quality_btn.setFlat(True)
        self.quality_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.quality_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.quality_btn.clicked.connect(lambda: self.quality_clicked.emit(self.index, self.quality_btn.mapToGlobal(QPoint(0, self.quality_btn.height()))))
        lay.addWidget(self.title_lbl, 1)
        lay.addWidget(self.quality_btn)
        self._restyle()

    def set_selected(self, flag):
        self._selected = bool(flag)
        self._restyle()

    def set_marked(self, flag):
        self._marked = bool(flag)
        self._restyle()

    def set_current(self, flag):
        self._current = bool(flag)
        self._restyle()

    def set_quality(self, text):
        if self.quality_btn.text() != text:
            self.quality_btn.setText(text)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.toggled.emit(self.index)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.index)
        super().mousePressEvent(event)

    def _restyle(self):
        key = (self._selected, self._marked, self._current)
        if key == getattr(self, "_style_key", None):
            return                                           # nothing changed: no new style sheets (dozens of rows made every click slow)
        self._style_key = key
        col = TEAL_ACCENT if self._selected else "#8A8A8A"
        bg = MARKED_BG if self._marked else CARD_BG
        border = TEAL_ACCENT if self._current else "#2A2A2A"
        px, rad = (14, 8) if self._compact else (17, 12)
        _ss(self, f"QFrame#plRow {{ background-color: {bg}; border: 1px solid {border}; border-radius: {rad}px; }}")
        _ss(self.title_lbl, f"color: {col}; font-size: {px}px; background: transparent; border: none;")
        _ss(self.quality_btn, f"QPushButton {{ color: {col}; font-size: {px}px; background: transparent; border: none; padding: 4px 6px; }} QPushButton:hover {{ color: #FFFFFF; }}")


class PlaylistPanel(QFrame):
    """The 'Playlist' container: a header and a scrolling list of rows, with room for the pill scroll bar beside them."""
    row_toggled = Signal(int)
    row_clicked = Signal(int)
    row_quality = Signal(int, object)

    def __init__(self, icons, parent=None, height=300, width=None, compact=False):
        super().__init__(parent)
        self.rows, self.compact = [], compact
        self.setObjectName("plPanel")
        self.setFixedHeight(height)
        if width:
            self.setFixedWidth(width)
        _ss(self, "QFrame#plPanel { background-color: #161616; border: 1px solid #2A2A2A; border-radius: %dpx; }" % (12 if compact else 16))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(*((10, 8, 2, 8) if compact else (14, 12, 6, 12)))
        outer.setSpacing(4 if compact else 8)
        head = QHBoxLayout()
        head.setContentsMargins(6, 0, 0, 0)
        head.setSpacing(8 if compact else 12)
        px = 22 if compact else 30
        icon = QLabel()
        icon.setFixedSize(px, px)
        _ss(icon, "background: transparent; border: none;")
        ic = icons.get("playlist") if icons else None
        if ic is not None:
            icon.setPixmap(ic.pixmap(px, px))
        title = QLabel("Playlist")
        _ss(title, f"color: {TEXT_MAIN}; font-size: {18 if compact else 28}px; background: transparent; border: none;")
        head.addWidget(icon)
        head.addWidget(title)
        head.addStretch(1)
        outer.addLayout(head)
        self.scroll = ModernScrollArea()
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        host = QWidget()
        _ss(host, "background: transparent;")
        self._lay = QVBoxLayout(host)
        self._lay.setContentsMargins(0, 0, 12 if compact else 16, 0)          # room for the scroll bar: the rows never touch it
        self._lay.setSpacing(6 if compact else 10)
        self.scroll.setWidget(host)
        outer.addWidget(self.scroll, 1)

    def set_rows(self, titles):
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.rows = []
        for i, t in enumerate(titles):
            row = PlaylistRow(i, t, compact=self.compact)
            row.toggled.connect(self.row_toggled.emit)
            row.clicked.connect(self.row_clicked.emit)
            row.quality_clicked.connect(self.row_quality.emit)
            self._lay.addWidget(row)
            self.rows.append(row)
        self._lay.addStretch(1)


class _Bone(QFrame):
    def __init__(self, w=None, h=None, radius=8, parent=None):
        super().__init__(parent)
        if w:
            self.setFixedWidth(w)
        if h:
            self.setFixedHeight(h)
        _ss(self, f"background-color: #1E1E1E; border: none; border-radius: {radius}px;")


class PlaylistSkeleton(QWidget):
    """The placeholder shown while the playlist card is being built: the same layout, as grey pulsing boxes."""

    def __init__(self, parent=None, rows=4):
        super().__init__(parent)
        self.setMaximumWidth(900)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(26)
        left = QVBoxLayout()
        left.setSpacing(14)
        for w, h, r in ((480, 270, 14), (300, 34, 8), (190, 18, 8), (260, 18, 8), (150, 40, 12)):
            left.addWidget(_Bone(w, h, r))
        btns = QHBoxLayout()
        btns.setSpacing(14)
        btns.addWidget(_Bone(130, 42, 21))
        btns.addWidget(_Bone(110, 42, 21))
        btns.addStretch(1)
        left.addLayout(btns)
        left.addStretch(1)
        right = QVBoxLayout()
        right.setSpacing(14)
        panel = QFrame()
        panel.setFixedSize(340, 300)
        _ss(panel, "background-color: #161616; border: 1px solid #2A2A2A; border-radius: 16px;")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(20, 18, 20, 14)
        pl.setSpacing(10)
        pl.addWidget(_Bone(150, 26, 8))
        for _ in range(rows):
            pl.addWidget(_Bone(None, 46, 12))
        pl.addStretch(1)
        right.addWidget(panel)
        right.addWidget(_Bone(340, 44, 12))
        right.addWidget(_Bone(240, 24, 8))
        right.addStretch(1)
        root.addLayout(left)
        root.addLayout(right)
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._pulse)
        self._timer.start(50)

    def _pulse(self):
        self._phase += 0.07
        self._fx.setOpacity(0.62 + 0.38 * (0.5 + 0.5 * math.sin(self._phase)))
