"""Toast notifications."""
from PySide6.QtCore import (
    QEasingCurve, QObject, QParallelAnimationGroup, QPoint, QPropertyAnimation, Qt, QTimer,
    Signal)
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QIcon
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QPushButton
from theme import ss as _ss
from src.paths import ICON_PATH


class ToastWidget(QFrame):
    dismissed = Signal(object)
    action = Signal()

    def __init__(self, message, parent=None, icon_pixmap=None, rich_text=False, action_text=None, persistent=False):
        super().__init__(parent)
        self.setWindowIcon(QIcon(ICON_PATH))
        height = 48
        if not rich_text:                           # a long message wraps onto more lines (and the toast grows) instead of being cut off
            f = QFont()
            f.setPixelSize(13)
            f.setWeight(QFont.Weight.Medium)
            text_h = QFontMetrics(f).boundingRect(0, 0, 180, 1000, 0x1000, message).height()      # 0x1000 = Qt.TextWordWrap
            height = max(48, text_h + 26)
        if action_text:
            height += 40                            # a row under the message for the button
        self.setFixedSize(290, height)
        _ss(self, "QFrame { background-color: #242424; border: 1px solid #333333; border-radius: 12px; }")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)
        grid = bool(action_text)
        layout = QGridLayout(self) if grid else QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 10, 8) if grid else layout.setContentsMargins(14, 0, 10, 0)
        layout.setSpacing(10)

        def put(widget, col, stretch=0):
            if grid:
                layout.addWidget(widget, 0, col)
            else:
                layout.addWidget(widget, stretch)
        if icon_pixmap is not None and not icon_pixmap.isNull():
            icon_lbl = QLabel()
            icon_lbl.setFixedSize(22, 22)
            icon_lbl.setPixmap(icon_pixmap)
            _ss(icon_lbl, "background: transparent; border: none;")
        else:
            icon_lbl = QLabel("✕")
            _ss(icon_lbl, "color: #EF4444; font-size: 15px; font-weight: bold; border: none; background: transparent;")
        put(icon_lbl, 0)
        msg_lbl = QLabel(message)
        msg_lbl.setWordWrap(True)
        if rich_text:
            msg_lbl.setTextFormat(Qt.TextFormat.RichText)
        _ss(msg_lbl, "color: #FFFFFF; font-size: 13px; font-weight: 500; border: none; background: transparent;")
        put(msg_lbl, 1, 1)
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(22, 22)
        close_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        _ss(close_btn, "QPushButton { color: #888888; font-size: 13px; font-weight: bold; border: none; background: transparent; } QPushButton:hover { color: #FFFFFF; }")
        close_btn.clicked.connect(self.close_toast)
        put(close_btn, 2)
        if grid:
            layout.setColumnStretch(1, 1)
            layout.setRowStretch(0, 1)
            btn = QPushButton(action_text)
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setFixedHeight(28)
            _ss(btn, "QPushButton { color: #00BFA5; font-size: 13px; font-weight: 500; background: transparent; border: 1px solid #00BFA5; border-radius: 14px; padding: 0px 16px; } QPushButton:hover { background-color: #0F3D38; }")
            btn.clicked.connect(self._on_action)
            layout.addWidget(btn, 1, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.close_toast)
        if not persistent:                          # a toast with a button stays until it is used or closed
            self.timer.start(4000)
        self._is_closing = False

    def _on_action(self):
        self.action.emit()
        self.close_toast()

    def close_toast(self):
        if self._is_closing: return
        self._is_closing = True
        self.timer.stop()
        self.dismissed.emit(self)


class ToastManager(QObject):
    def __init__(self, parent_window):
        super().__init__(parent_window)
        self.win = parent_window
        self.toasts = []
    def show_toast(self, message, icon_pixmap=None, rich_text=False, action_text=None, on_action=None, persistent=False):
        toast = ToastWidget(message, parent=self.win, icon_pixmap=icon_pixmap, rich_text=rich_text, action_text=action_text, persistent=persistent)
        toast.dismissed.connect(self._remove_toast)
        if on_action is not None:
            toast.action.connect(on_action)
        self.toasts.append(toast)
        toast.show()
        toast.raise_()
        self._reposition_toasts(animate_last=True)
        return toast
    def _reposition_toasts(self, animate_last=False):
        if not self.win: return
        w_width, w_height = self.win.width(), self.win.height()
        offset = 24
        for i, toast in enumerate(self.toasts):
            offset += toast.height()
            target_x = w_width - 24 - 290
            target_y = w_height - offset
            offset += 10
            if animate_last and i == len(self.toasts) - 1:
                toast.move(target_x, w_height + 20)
                anim = QPropertyAnimation(toast, b"pos", toast)
                anim.setDuration(250)
                anim.setStartValue(QPoint(target_x, w_height + 20))
                anim.setEndValue(QPoint(target_x, target_y))
                anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                anim.start()
                toast._pos_anim = anim
            else:
                anim = QPropertyAnimation(toast, b"pos", toast)
                anim.setDuration(200)
                anim.setStartValue(toast.pos())
                anim.setEndValue(QPoint(target_x, target_y))
                anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                anim.start()
                toast._pos_anim = anim
    def _remove_toast(self, toast):
        if toast in self.toasts:
            self.toasts.remove(toast)
            anim_group = QParallelAnimationGroup(toast)
            slide_anim = QPropertyAnimation(toast, b"pos", toast)
            slide_anim.setDuration(200)
            slide_anim.setStartValue(toast.pos())
            slide_anim.setEndValue(toast.pos() + QPoint(40, 0))
            slide_anim.setEasingCurve(QEasingCurve.Type.InCubic)
            anim_group.addAnimation(slide_anim)
            def _on_finish():
                toast.deleteLater()
                self._reposition_toasts(animate_last=False)
            anim_group.finished.connect(_on_finish)
            anim_group.start()
            toast._close_anim = anim_group
    def update_positions(self):
        self._reposition_toasts(animate_last=False)
