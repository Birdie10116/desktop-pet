"""Overlay windows and settings UI for the local prank module."""

from __future__ import annotations

import math
from pathlib import Path

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPen,
    QPolygonF,
)
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from prank import MAX_QUOTE_LENGTH, PrankError

FONT_FAMILY = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"'


def _overlay_window_flags():
    flags = (
        Qt.FramelessWindowHint
        | Qt.WindowStaysOnTopHint
        | Qt.Tool
    )
    if hasattr(Qt, "WindowTransparentForInput"):
        flags |= Qt.WindowTransparentForInput
    if hasattr(Qt, "WindowDoesNotAcceptFocus"):
        flags |= Qt.WindowDoesNotAcceptFocus
    return flags


class SpeechBubbleWindow(QWidget):
    """Click-through speech bubble shown above (or below) the pet."""

    def __init__(self, owner=None) -> None:
        super().__init__(None, _overlay_window_flags())
        self._owner = owner
        self.setWindowTitle("桌宠语录")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self._font = QFont()
        self._font.setFamilies(["Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"])
        self._font.setPixelSize(14)
        self._text = ""
        self._text_width = 0.0
        self._text_height = 0.0
        self._tail_at_top = False
        self._tail_height = 9.0
        self.hide()

    def set_quote(self, text: str) -> None:
        self._text = str(text)
        self._recalculate()
        self.update()

    def set_tail_at_top(self, value: bool) -> None:
        value = bool(value)
        if value != self._tail_at_top:
            self._tail_at_top = value
            self.update()

    def _recalculate(self) -> None:
        metrics = QFontMetricsF(self._font)
        max_text_width = 250.0
        natural = metrics.horizontalAdvance(self._text) if self._text else 0.0
        text_width = min(max_text_width, max(70.0, natural))
        bounds = metrics.boundingRect(
            QRectF(0.0, 0.0, text_width, 10000.0),
            Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop,
            self._text,
        )
        text_height = max(metrics.height(), bounds.height())
        self._text_width = text_width
        self._text_height = text_height
        padding_x = 14.0
        padding_y = 10.0
        width = int(math.ceil(text_width + padding_x * 2.0))
        height = int(
            math.ceil(text_height + padding_y * 2.0 + self._tail_height)
        )
        self.setFixedSize(max(100, width), max(40, height))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        width = float(self.width())
        height = float(self.height())
        tail = self._tail_height
        if self._tail_at_top:
            bubble = QRectF(0.5, tail, width - 1.0, height - tail - 0.5)
            tail_points = QPolygonF(
                [
                    QPointF(width / 2.0 - 9.0, tail + 1.0),
                    QPointF(width / 2.0, 0.5),
                    QPointF(width / 2.0 + 9.0, tail + 1.0),
                ]
            )
        else:
            bubble = QRectF(0.5, 0.5, width - 1.0, height - tail - 1.0)
            tail_points = QPolygonF(
                [
                    QPointF(width / 2.0 - 9.0, bubble.bottom() - 1.0),
                    QPointF(width / 2.0, height - 0.5),
                    QPointF(width / 2.0 + 9.0, bubble.bottom() - 1.0),
                ]
            )

        background = QColor(255, 251, 235, 245)
        painter.setPen(Qt.NoPen)
        painter.setBrush(background)
        painter.drawRoundedRect(bubble, 13.0, 13.0)
        painter.drawPolygon(tail_points)

        border = QColor(96, 75, 45, 220)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(border, 1.2))
        painter.drawRoundedRect(bubble, 13.0, 13.0)
        painter.drawLine(tail_points[0], tail_points[1])
        painter.drawLine(tail_points[1], tail_points[2])

        painter.setFont(self._font)
        painter.setPen(QColor(45, 35, 25))
        text_rect = bubble.adjusted(14.0, 10.0, -14.0, -10.0)
        painter.drawText(
            text_rect,
            Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignVCenter,
            self._text,
        )
        painter.end()


class CloneWindow(QWidget):
    """Click-through clone window; it paints the owner's current pet."""

    def __init__(self, owner: QWidget) -> None:
        super().__init__(None, _overlay_window_flags())
        self._owner = owner
        self.setWindowTitle("桌宠分身")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(owner.size())

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        paint = getattr(self._owner, "_paint_pet_content", None)
        if callable(paint):
            paint(painter)
        painter.end()


class FunSettingsDialog(QDialog):
    """Non-modal settings dialog: quotes and local sound library."""

    def __init__(self, owner: QWidget) -> None:
        super().__init__(owner)
        self._owner = owner
        self._refreshing = False
        self.setWindowTitle("搞怪整活设置")
        self.setModal(False)
        self.setMinimumSize(540, 620)
        self.resize(580, 680)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 14)
        root.setSpacing(10)

        intro = QLabel(
            "语录和音效都保存在本机，不使用网络或 AI。"
            "修改会立即写入本地文件。"
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #555;")
        root.addWidget(intro)

        quote_group = QGroupBox("沙雕语录（quotes.json）")
        quote_layout = QVBoxLayout(quote_group)
        self.quote_count_label = QLabel("")
        quote_layout.addWidget(self.quote_count_label)
        self.quote_list = QListWidget(self)
        self.quote_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.quote_list.setMinimumHeight(170)
        quote_layout.addWidget(self.quote_list)

        quote_input_row = QHBoxLayout()
        self.quote_edit = QLineEdit(self)
        self.quote_edit.setMaxLength(MAX_QUOTE_LENGTH)
        self.quote_edit.setPlaceholderText(
            f"输入一条新语录，最多 {MAX_QUOTE_LENGTH} 个字符"
        )
        self.add_quote_button = QPushButton("添加", self)
        quote_input_row.addWidget(self.quote_edit, 1)
        quote_input_row.addWidget(self.add_quote_button)
        quote_layout.addLayout(quote_input_row)

        quote_button_row = QHBoxLayout()
        quote_button_row.addStretch(1)
        self.delete_quote_button = QPushButton("删除所选语录", self)
        quote_button_row.addWidget(self.delete_quote_button)
        quote_layout.addLayout(quote_button_row)
        root.addWidget(quote_group)

        sound_group = QGroupBox("搞怪音效（assets/sounds）")
        sound_layout = QVBoxLayout(sound_group)
        self.sound_count_label = QLabel("")
        sound_layout.addWidget(self.sound_count_label)
        self.sound_list = QListWidget(self)
        self.sound_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.sound_list.setMinimumHeight(120)
        sound_layout.addWidget(self.sound_list)

        sound_button_row = QHBoxLayout()
        self.import_sound_button = QPushButton("导入音效（WAV/MP3）…", self)
        self.delete_sound_button = QPushButton("删除所选音效", self)
        sound_button_row.addWidget(self.import_sound_button)
        sound_button_row.addWidget(self.delete_sound_button)
        sound_button_row.addStretch(1)
        sound_layout.addLayout(sound_button_row)

        self.mute_checkbox = QCheckBox("静音（不播放点击音效）", self)
        sound_layout.addWidget(self.mute_checkbox)

        volume_row = QHBoxLayout()
        volume_row.addWidget(QLabel("音量", self))
        self.volume_slider = QSlider(Qt.Horizontal, self)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setTracking(False)
        volume_row.addWidget(self.volume_slider, 1)
        self.volume_label = QLabel("60%", self)
        self.volume_label.setMinimumWidth(42)
        volume_row.addWidget(self.volume_label)
        sound_layout.addLayout(volume_row)

        sound_hint = QLabel(
            "默认静音，不扰民；取消静音后，点击桌宠会从列表中随机播放一个音效。"
            "导入的音频文件保存在 assets/sounds 中。"
        )
        sound_hint.setWordWrap(True)
        sound_hint.setStyleSheet("color: #666;")
        sound_layout.addWidget(sound_hint)
        root.addWidget(sound_group)
        root.addStretch(1)

        close_row = QHBoxLayout()
        close_row.addStretch(1)
        self.close_button = QPushButton("关闭", self)
        close_row.addWidget(self.close_button)
        root.addLayout(close_row)

        self.add_quote_button.clicked.connect(self._on_add_quote)
        self.quote_edit.returnPressed.connect(self._on_add_quote)
        self.delete_quote_button.clicked.connect(self._on_delete_quotes)
        self.import_sound_button.clicked.connect(self._on_import_sounds)
        self.delete_sound_button.clicked.connect(self._on_delete_sounds)
        self.mute_checkbox.toggled.connect(self._on_mute_toggled)
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        self.volume_slider.sliderMoved.connect(self._on_volume_moved)
        self.close_button.clicked.connect(self.close)

        self.refresh()

    def refresh(self) -> None:
        self._refreshing = True
        try:
            owner = self._owner
            quotes = list(getattr(owner, "_quotes", []))
            self.quote_list.clear()
            self.quote_list.addItems(quotes)
            self.quote_count_label.setText(f"当前共 {len(quotes)} 条语录")

            sound_files = list(getattr(owner, "_sound_files", []))
            self.sound_list.clear()
            self.sound_list.addItems([path.name for path in sound_files])
            self.sound_count_label.setText(
                f"当前共 {len(sound_files)} 个音效；点击桌宠时随机播放"
            )

            settings = getattr(owner, "_prank_settings", None)
            if settings is not None:
                self.mute_checkbox.setChecked(bool(settings.sound_muted))
                self.volume_slider.setValue(int(settings.sound_volume))
                self.volume_label.setText(f"{int(settings.sound_volume)}%")
        finally:
            self._refreshing = False

    def _dialog_warning(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)

    def _on_add_quote(self) -> None:
        text = self.quote_edit.text()
        if not text.strip():
            self._dialog_warning("添加语录", "语录不能为空。")
            return
        try:
            self._owner._dialog_add_quote(text)
        except (PrankError, OSError) as exc:
            self._dialog_warning("添加语录", str(exc))
            return
        self.quote_edit.clear()
        self.refresh()
        if self.quote_list.count():
            self.quote_list.setCurrentRow(self.quote_list.count() - 1)
            self.quote_list.scrollToBottom()

    def _on_delete_quotes(self) -> None:
        selected = self.quote_list.selectedItems()
        if not selected:
            self._dialog_warning("删除语录", "请先在列表中选择要删除的语录。")
            return
        indices = sorted(self.quote_list.row(item) for item in selected)
        try:
            self._owner._dialog_delete_quotes(indices)
        except (PrankError, OSError) as exc:
            self._dialog_warning("删除语录", str(exc))
            return
        self.refresh()

    def _on_import_sounds(self) -> None:
        start_dir = str(getattr(self._owner, "_sounds_dir", Path.home()))
        paths, _selected_filter = QFileDialog.getOpenFileNames(
            self,
            "导入搞怪音效",
            start_dir,
            "音频文件 (*.wav *.mp3);;WAV 音效 (*.wav);;MP3 音效 (*.mp3)",
        )
        if not paths:
            return
        owner = self._owner
        import_method = getattr(owner, "_dialog_import_sounds", None)
        if not callable(import_method):
            self._dialog_warning("导入音效", "当前窗口不支持导入音效。")
            return
        try:
            imported, errors = import_method(paths)
        except (PrankError, OSError) as exc:
            self._dialog_warning("导入音效", str(exc))
            imported, errors = 0, [str(exc)]
        self.refresh()
        if errors:
            self._dialog_warning(
                "导入音效",
                f"已导入 {imported} 个音效；以下文件未导入：\n" + "\n".join(errors),
            )

    def _on_delete_sounds(self) -> None:
        selected = self.sound_list.selectedItems()
        if not selected:
            self._dialog_warning("删除音效", "请先在列表中选择要删除的音效。")
            return
        names = [item.text() for item in selected]
        owner = self._owner
        delete_method = getattr(owner, "_dialog_delete_sounds", None)
        if not callable(delete_method):
            self._dialog_warning("删除音效", "当前窗口不支持删除音效。")
            return
        try:
            deleted, errors = delete_method(names)
        except (PrankError, OSError) as exc:
            self._dialog_warning("删除音效", str(exc))
            deleted, errors = 0, [str(exc)]
        self.refresh()
        if errors:
            self._dialog_warning(
                "删除音效",
                f"已删除 {deleted} 个音效；以下文件未删除：\n" + "\n".join(errors),
            )

    def _on_mute_toggled(self, checked: bool) -> None:
        if self._refreshing:
            return
        try:
            self._owner._set_sound_muted(bool(checked))
        except (PrankError, OSError) as exc:
            self._dialog_warning("静音设置", str(exc))
            self.refresh()

    def _on_volume_changed(self, value: int) -> None:
        self.volume_label.setText(f"{int(value)}%")
        if self._refreshing:
            return
        try:
            self._owner._set_sound_volume(int(value))
        except (PrankError, OSError) as exc:
            self._dialog_warning("音量设置", str(exc))
            self.refresh()

    def _on_volume_moved(self, value: int) -> None:
        self.volume_label.setText(f"{int(value)}%")
