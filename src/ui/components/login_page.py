"""The "Login required" screen: covers the page stack when a site needs a sign-in. Rebuilt on every begin(), so it always
matches the current theme. Opening the sign-in window is the job of src/ui/mixins/login.py."""
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QCursor, QFont, QFontMetrics
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from theme import ss as _ss
from src.ui.styles import BG_DARK, CARD_BG, ERROR_RED, TEAL_ACCENT, TEXT_MAIN

COLUMN_W, CARD_W = 640, 492
NOTE = "This is a one time procedure. Cookies stay valid for weeks."
RETRY_NOTE = "That didn't work yet. Finish signing in before you close the window, then try again."
STEPS = (
    "Click on the \u201cOpen {domain}\u201d button.",
    "Fill in your login info in the new open window.",
    "Close the window when you're signed in.",
    "Dynamic carries on by itself.",
)


def _pill(text, primary=False):
    b = QPushButton(text)
    b.setFixedHeight(40)
    b.setMinimumWidth(156)
    b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if primary:
        _ss(b, f"QPushButton {{ background-color: {TEAL_ACCENT}; color: #0B0B0B; border: none; border-radius: 20px; padding: 0 22px; font-size: 16px; }} "
               f"QPushButton:hover {{ background-color: #1ED6B8; }} QPushButton:disabled {{ background-color: #2E4F4A; color: #7FA9A2; }}")
    else:
        _ss(b, f"QPushButton {{ background: transparent; color: {TEXT_MAIN}; border: 1.2px solid #3A3A3A; border-radius: 20px; padding: 0 22px; font-size: 16px; }} "
               f"QPushButton:hover {{ border-color: #5A5A5A; }}")
    return b


class LoginRequiredPage(QWidget):
    open_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, host):
        super().__init__(host)
        self._host = host
        self._domain = ""
        self._open = self._note = None
        self._extra_note = None
        self.setObjectName("loginPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        _ss(self, f"QWidget#loginPage {{ background-color: {BG_DARK}; }}")
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        host.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, event):
        if obj is self._host and event.type() == QEvent.Type.Resize and self.isVisible():
            self.setGeometry(self._host.rect())
        return super().eventFilter(obj, event)

    def begin(self, domain, retry=False, note=None):
        self._domain = domain or "the site"
        self._extra_note = note
        self._rebuild(retry)
        self.setGeometry(self._host.rect())
        self.raise_()
        self.show()

    def set_state(self, state, message=""):
        if self._open is None:
            return
        if state == "waiting":
            self._open.setText("Waiting\u2026")
            self._open.setEnabled(False)
            self._set_note("Opening the sign-in window - it can take a few seconds. Sign in there, then close it. Dynamic continues by itself.", TEAL_ACCENT)
        elif state == "error":
            self._open.setText("Try again")
            self._open.setEnabled(True)
            self._set_note(message or "Something went wrong.", ERROR_RED)
        else:
            self._set_idle(False)

    # ---- building
    def _label(self, text, size, color=TEXT_MAIN, weight=None, align=None):
        lbl = QLabel(text)
        _ss(lbl, f"color: {color}; font-size: {size}px; {('font-weight: %s; ' % weight) if weight else ''}background: transparent;")
        if align is not None:
            lbl.setAlignment(align)
        return lbl

    def _step(self, n, text):
        card = QFrame()
        card.setObjectName("loginStep")
        card.setFixedHeight(44)
        _ss(card, f"QFrame#loginStep {{ background-color: {CARD_BG}; border: 1px solid #2A2A2A; border-radius: 12px; }}")
        lay = QHBoxLayout(card)
        lay.setContentsMargins(0, 0, 16, 0)
        lay.setSpacing(0)
        num = self._label(str(n), 20, TEAL_ACCENT, align=Qt.AlignmentFlag.AlignCenter)
        num.setFixedWidth(56)
        lay.addWidget(num)
        lay.addWidget(self._label(text, 15))
        lay.addStretch(1)
        return card

    def _rebuild(self, retry):
        while self._root.count():
            item = self._root.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        column = QWidget()
        column.setFixedWidth(COLUMN_W)
        col = QVBoxLayout(column)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        center = Qt.AlignmentFlag.AlignHCenter
        col.addWidget(self._label("Login required", 52, weight=300, align=center))
        col.addSpacing(22)
        col.addWidget(self._label("The site requires login info to proceed. Follow the instructions to resume.", 16, align=center))
        col.addSpacing(30)
        holder = QWidget()
        holder.setFixedWidth(CARD_W)
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        for n, text in enumerate(STEPS, 1):
            hl.addWidget(self._step(n, text.format(domain=self._domain)))
        col.addWidget(holder, 0, Qt.AlignmentFlag.AlignLeft)
        col.addSpacing(22)
        self._note = QLabel("")
        self._note.setWordWrap(True)
        col.addWidget(self._note, 0, Qt.AlignmentFlag.AlignLeft)
        col.addSpacing(18)
        row = QWidget()
        row.setFixedWidth(CARD_W)
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        cancel = _pill("Cancel")
        cancel.clicked.connect(self.cancel_requested.emit)
        self._open = _pill("Open %s" % self._domain, True)
        self._open.clicked.connect(self.open_requested.emit)
        rl.addWidget(cancel)
        rl.addStretch(1)
        rl.addWidget(self._open)
        col.addWidget(row, 0, Qt.AlignmentFlag.AlignLeft)
        self._root.addStretch(1)
        self._root.addWidget(column, 0, Qt.AlignmentFlag.AlignHCenter)
        self._root.addStretch(1)
        self._set_idle(retry)

    def _set_idle(self, retry):
        self._open.setText("Open %s" % self._domain)
        self._open.setEnabled(True)
        if retry:
            self._set_note(RETRY_NOTE, ERROR_RED)
        elif self._extra_note:
            self._set_note(self._extra_note, TEXT_MAIN)
        else:
            self._set_note(NOTE, TEXT_MAIN)

    def _set_note(self, text, color):
        font = QFont()
        font.setPixelSize(15)                       # same size as the stylesheet below: the label is sized to its wrapped text
        h = QFontMetrics(font).boundingRect(0, 0, CARD_W, 1000, Qt.TextFlag.TextWordWrap.value, text).height() + 6
        _ss(self._note, f"color: {color}; font-size: 15px; background: transparent;")
        self._note.setText(text)
        self._note.setFixedSize(CARD_W, max(24, h))
