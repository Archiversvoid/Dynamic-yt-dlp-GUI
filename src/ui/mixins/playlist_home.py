"""Home: the playlist card (smaller thumbnail with the count badge, the Playlist container, quality choices, the Download-all checkbox),
its skeleton loader, and starting the playlist download."""
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCursor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout

from theme import ss as _ss
from src.core import playlist, playlist_dl
from src.core.cookies import display_name
from src.core.models import DownloadItem
from src.paths import data_dir, default_download_dir
from src.ui.components.playlist_widgets import CountBadge, PlaylistPanel, PlaylistSkeleton, make_tickbox
from src.core.downloader import _site_name           # the same site names as the normal card ("YouTube Music", "SoundCloud" ...)
from src.ui.styles import TEAL_ACCENT, TEXT_MAIN, TEXT_MUTED
from src.ui.components.combo import AnimatedComboBox

_MENU_QSS = ("QMenu { background-color: #1E1E1E; border: 1px solid #2E2E2E; border-radius: 10px; padding: 6px; } "
             "QMenu::item { color: #DDDDDD; padding: 8px 24px; border-radius: 6px; font-size: 15px; } "
             "QMenu::item:selected { background-color: #0F3D38; color: #00BFA5; }")
# the quality dropdown of the normal Home card, as it is there
_COMBO_QSS = """
    QComboBox {
        background-color: #1A1A1A;
        color: #FFFFFF;
        font-size: 14px;
        border-radius: 6px;
        padding: 5px 12px;
        border: 1px solid #2A2A2A;
    }
    QComboBox::drop-down {
        border: none;
        width: 0px;
    }
    QComboBox::down-arrow {
        image: none;
        border: none;
    }
    QComboBox QAbstractItemView {
        background-color: #181818;
        color: #FFFFFF;
        selection-background-color: #B5B5B5;
        selection-color: #000000;
        border: 1px solid #FFFFFF;
        border-radius: 4px;
        outline: none;
        padding: 2px 0px;
    }
    QComboBox QAbstractItemView::item {
        min-height: 26px;
        padding-left: 10px;
        color: #FFFFFF;
    }
    QComboBox QAbstractItemView::item:selected {
        background-color: #B5B5B5;
        color: #000000;
    }
"""
_HINT_FILE = "playlist_hint_dismissed"


def _rounded(pm, w, h, r):
    """pm filled into w x h (cropped from the centre) with rounded corners."""
    scaled = pm.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(w, h)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, w, h, r, r)
    p.setClipPath(path)
    p.drawPixmap(-((scaled.width() - w) // 2), -((scaled.height() - h) // 2), scaled)
    p.end()
    return out


class PlaylistHomeMixin:
    # ---- what Home calls (home.py dispatches here)
    def _build_skeleton_for_link(self):
        if playlist.REGISTRY.get(getattr(self, "_last_url", None)):
            return self._build_playlist_skeleton_card()
        return self._build_home_skeleton_card()

    def _build_playlist_skeleton_card(self):
        return PlaylistSkeleton()

    def _render_link_card(self, info, url, thumb_path, fav_path, start_time, end_time):
        if playlist.REGISTRY.get(url):
            return self._render_playlist_card_ui(info, url, thumb_path, fav_path, start_time, end_time)
        return self._render_media_card_ui(info, url, thumb_path, fav_path, start_time, end_time)

    # ---- the card
    def _render_playlist_card_ui(self, info, url, thumb_path, fav_path, start_time=None, end_time=None):
        payload = playlist.REGISTRY[url]
        self._clear_home_slot()
        st = playlist.PlaylistState(payload)
        audio_only = bool(payload["audio"])               # SoundCloud, YouTube Music ...: only the Audio side, as on a normal link
        st.set_audio(audio_only)
        entries = payload["entries"]
        n = len(entries)
        site = _site_name(url)
        outer = QFrame()
        outer.setMaximumWidth(900)
        _ss(outer, "QFrame { border: none; background: transparent; }")
        root = QHBoxLayout(outer)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(26)

        # left: thumbnail with the badge, title, channel, length + site, Video/Audio, buttons
        left = QVBoxLayout()
        left.setSpacing(12)
        thumb = QLabel()
        thumb.setFixedSize(480, 270)
        _ss(thumb, "background-color: #1A1A1A; border: none; border-radius: 14px;")
        if thumb_path and os.path.isfile(str(thumb_path)):
            pm = QPixmap(str(thumb_path))
            if not pm.isNull():
                thumb.setPixmap(_rounded(pm, 480, 270, 14))
        badge = CountBadge(playlist.count_label(n, payload["audio"]), font_px=24, radius=14)
        badge.setParent(thumb)
        badge.place(480, 270)
        badge.show()
        title = QLabel(payload["title"])
        title.setWordWrap(True)
        title.setMaximumWidth(480)
        _ss(title, f"color: {TEXT_MAIN}; font-size: 34px; font-weight: normal; border: none; background: transparent;")
        chan = QLabel(payload["uploader"] or "")
        _ss(chan, f"color: {TEXT_MAIN}; font-size: 18px; border: none; background: transparent;")
        info_row = QHBoxLayout()
        info_row.setSpacing(15)
        dur = QLabel(playlist.duration_str(payload["total_duration"]))
        _ss(dur, f"color: {TEXT_MAIN}; font-size: 16px; border: none; background: transparent;")
        info_row.addWidget(dur)
        site_layout = QHBoxLayout()
        site_layout.setSpacing(6)
        if fav_path and os.path.exists(str(fav_path)):
            fav_lbl = QLabel()
            _ss(fav_lbl, "border: none; background: transparent;")
            fav_lbl.setPixmap(QPixmap(str(fav_path)).scaled(18, 18, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            site_layout.addWidget(fav_lbl)
        else:
            youtube = "youtube" in str(site).lower()
            site_icon = QLabel("\u25b6" if youtube else "\U0001F310")
            _ss(site_icon, f"color: {'#FF0000' if youtube else TEAL_ACCENT}; font-size: 18px; border: none; background: transparent;")
            site_layout.addWidget(site_icon)
        site_lbl = QLabel(str(site))
        site_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        _ss(site_lbl, f"color: {TEXT_MAIN}; font-size: 16px; border: none; background: transparent;")
        if hasattr(self, "_open_qurl"):
            site_lbl.mousePressEvent = lambda e: self._open_qurl(QUrl(url))
        site_layout.addWidget(site_lbl)
        info_row.addLayout(site_layout)
        info_row.addStretch(1)
        seg = QFrame()                                    # the Video / Audio switch of the normal card
        _ss(seg, "QFrame { background-color: #222222; border-radius: 8px; }")
        seg.setFixedHeight(38)
        seg_l = QHBoxLayout(seg)
        seg_l.setContentsMargins(4, 4, 4, 4)
        seg_l.setSpacing(2)
        btn_video, btn_audio = QPushButton("Video"), QPushButton("Audio")
        for b in (btn_video, btn_audio):
            b.setFixedHeight(30)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            seg_l.addWidget(b)
        if audio_only:
            btn_video.setDisabled(True)
        btns = QHBoxLayout()
        btns.setSpacing(14)
        download = QPushButton("Download")
        cancel = QPushButton("Cancel")
        for b in (download, cancel):
            b.setFixedHeight(42)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        _ss(download, f"QPushButton {{ background-color: {TEAL_ACCENT}; color: #04110F; border: none; border-radius: 21px; padding: 0px 30px; font-size: 18px; }} QPushButton:hover {{ background-color: #1ED6B8; }}")
        _ss(cancel, "QPushButton { background: transparent; color: #E8E8E8; border: 1px solid #3A3A3A; border-radius: 21px; padding: 0px 30px; font-size: 18px; } QPushButton:hover { border-color: #666666; }")
        btns.addWidget(download)
        btns.addWidget(cancel)
        btns.addStretch(1)
        left.addWidget(thumb)
        left.addWidget(title)
        if payload["uploader"]:
            left.addWidget(chan)
        left.addLayout(info_row)
        left.addWidget(seg, 0, Qt.AlignmentFlag.AlignLeft)
        left.addLayout(btns)
        left.addStretch(1)

        # right: the Playlist container, the quality for all (the normal Home dropdown), the checkbox
        right = QVBoxLayout()
        right.setSpacing(14)
        panel = PlaylistPanel(self._icons, height=300, width=340)
        panel.set_rows([e["title"] for e in entries])
        combo = AnimatedComboBox()
        combo.setFixedHeight(38)
        combo.setFixedWidth(340)
        _ss(combo, _COMBO_QSS)
        box = make_tickbox("Download all in this quality")
        right.addWidget(panel)
        right.addWidget(combo)
        right.addWidget(box)
        right.addStretch(1)
        root.addLayout(left)
        root.addLayout(right)
        self.home_slot_layout.addWidget(outer, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        def style_seg():
            act = f"QPushButton {{ background-color: #333333; color: {TEAL_ACCENT}; font-size: 14px; border-radius: 6px; border: none; padding: 0 15px; }}"
            inact = f"QPushButton {{ background-color: transparent; color: {TEXT_MUTED}; font-size: 14px; border-radius: 6px; border: none; padding: 0 15px; }} QPushButton:hover {{ background-color: #2A2A2A; }}"
            faded = "QPushButton { background-color: transparent; color: #444; font-size: 14px; border-radius: 6px; border: none; padding: 0 15px; }"
            _ss(btn_video, faded if audio_only else (inact if st.audio else act))
            _ss(btn_audio, act if st.audio else inact)

        def refresh():
            for i, row in enumerate(panel.rows):
                row.set_selected(st.selected[i])
                row.set_quality(st.short_of(i))
            combo.blockSignals(True)
            combo.clear()
            if st.use_global:                                 # one quality for all: the list of qualities, each with the total at that quality
                combo.addItems(st.global_labels())
                combo.setCurrentIndex(min(st.global_choice[st.mode], max(0, combo.count() - 1)))
            else:                                             # otherwise its first line is the real total of what is chosen, title by title
                combo.addItems([st.selection_label()] + st.global_labels())
                combo.setCurrentIndex(0)
            combo.blockSignals(False)
            box.setText("Download all in this bitrate" if st.audio else "Download all in this quality")
            style_seg()

        def on_toggle(i):
            st.toggle(i)
            refresh()

        def on_row_quality(i, pos):
            labels = [it["label"] for it in st.ladder()]
            self._pl_menu_open(labels, pos, lambda k: pick_row(i, k))

        def pick_row(i, k):
            if st.use_global:
                box.setChecked(False)                      # picking for one item means "not all the same"
            st.set_row(i, k)
            refresh()

        def on_global(k):
            if st.use_global:
                if k >= 0:
                    st.set_global(k)
                    refresh()
            elif k > 0:                                       # a quality picked from the list = 'all in this quality'
                st.set_global(k - 1)
                box.setChecked(True)

        def on_all(flag):
            st.set_use_global(flag)
            refresh()

        def set_mode(audio):
            if audio_only and not audio:
                return
            st.set_audio(audio)
            refresh()

        panel.row_toggled.connect(on_toggle)
        panel.row_quality.connect(on_row_quality)
        combo.currentIndexChanged.connect(on_global)
        box.toggled.connect(on_all)
        btn_video.clicked.connect(lambda: set_mode(False))
        btn_audio.clicked.connect(lambda: set_mode(True))
        cancel.clicked.connect(lambda: self._on_processing_cancel())
        download.clicked.connect(lambda: self._start_playlist_download(st, payload, url, thumb_path, fav_path))
        refresh()
        self._pl_ui = {"state": st, "panel": panel, "combo": combo, "box": box, "badge": badge, "download": download, "cancel": cancel, "video": btn_video, "audio": btn_audio, "outer": outer}
        self._maybe_show_playlist_hint(outer)

    # ---- the per-row quality menu
    def _pl_menu_open(self, labels, pos, on_pick):
        menu = QMenu(self)
        _ss(menu, _MENU_QSS)
        for k, text in enumerate(labels):
            act = menu.addAction(text)
            act.triggered.connect(lambda _checked=False, k=k: on_pick(k))
        self._pl_menu = menu
        menu.popup(pos)

    # ---- the one-time hint (right-click selects): a normal toast with a Dismiss button
    def _maybe_show_playlist_hint(self, card):
        marker = os.path.join(str(data_dir), _HINT_FILE)
        if os.path.exists(marker):
            return
        icon = self._icons.get("info")
        toast = self.toast_mgr.show_toast("Right-click a title to select or deselect it", icon_pixmap=icon.pixmap(22, 22) if icon is not None else None,
                                          action_text="Dismiss", on_action=lambda: self._playlist_hint_dismissed(marker), persistent=True)
        card.destroyed.connect(toast.close_toast)              # gone with the card
        self._pl_hint = toast

    @staticmethod
    def _playlist_hint_dismissed(marker):
        try:
            os.makedirs(os.path.dirname(marker), exist_ok=True)
            with open(marker, "w", encoding="utf-8") as fh:
                fh.write("1")
        except OSError:
            pass

    # ---- Download
    def _start_playlist_download(self, st, payload, url, thumb_path, fav_path):
        reqs = st.requests()
        if not reqs:
            self.toast_mgr.show_toast("Select at least one item to download")
            return
        base = self.settings.get("download_dir") or default_download_dir()
        folder = playlist.unique_folder(base, playlist.folder_name(payload["title"]))        # "Name", "Name (1)" ... never into an older playlist's folder
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            pass
        item = playlist_dl.make_item(DownloadItem, {
            "url": url, "title": payload["title"], "channel": payload["uploader"], "thumb_path": thumb_path, "fav_path": fav_path, "out_dir": folder,
            "is_audio": st.audio, "selected_fid": playlist.marker(len(reqs), st.audio), "audio_bitrate": 0, "start_time": None, "end_time": None,
            "duration_str": playlist.duration_str(sum(r["duration"] for r in reqs)), "site_name": _site_name(url)})
        playlist_dl.register(item.id, reqs, folder)
        self._dl_items.append(item)
        self._dl_item_added(item)
        self._start_download(item)
        self._show_tab(2)
        self._on_processing_cancel()

    # ---- the Downloads card: the badge, and "3/10" in front of the status
    def _add_playlist_badge(self, thumb_lbl, item):
        parsed = playlist.parse_marker(getattr(item, "selected_fid", ""))
        if not parsed:
            return
        count, audio = parsed
        badge = CountBadge(playlist.count_label(count, audio), parent=thumb_lbl, font_px=16, radius=12)
        badge.place(thumb_lbl.width(), thumb_lbl.height())
        badge.show()

    def _pl_status(self, item, text):
        data = playlist_dl.PLAYLISTS.get(getattr(item, "id", None))
        if not data:
            return text                                          # a normal download, or a playlist restored after a restart
        done, total, failed = len(data["done"]), len(data["entries"]), len(data.get("failed_urls", ()))
        if getattr(item, "status", "") == "done":
            if not failed:
                return "%d/%d  \u00b7  Download complete" % (done, total)
            reason = str(data.get("last_reason") or "")[:60]
            return "%d/%d  \u00b7  Finished - %d failed%s" % (done, total, failed, (" (%s)" % reason) if reason else "")
        return "%d/%d  \u00b7  %s" % (done, total, text)
