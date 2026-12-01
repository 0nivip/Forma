"""Circular menu at the mouse pointer: one segment per target format.

Mouse: click a segment, or drag files onto it. Wheel or Tab: next page. Keyboard: arrows and
Enter, Esc closes. It costs nothing while hidden: no timer or animation is running then.
"""

import math
import os
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from fileconverter.core.formats import Format
from fileconverter.gui.profiles import WheelItem
from fileconverter.gui.wheel_paint import (
    INNER,
    MARGIN,
    OUTER,
    PAGE_SIZE,
    paint_wheel,
    segment_at,
)

__all__ = ["INNER", "OUTER", "PAGE_SIZE", "RadialMenu", "segment_at"]

type Item = Format | WheelItem

FADE_MS = 110
HOVER_MS = 130


class RadialMenu(QWidget):
    chosen = Signal(str, list)  # item id, dropped files ([]: the offered files)
    center_clicked = Signal()
    files_dragged = Signal(list)  # files entered the menu; answer with set_content()

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        size = 2 * (OUTER + MARGIN)
        self.setFixedSize(size, size)
        self._targets: list[Item] = []
        self._caption = ""
        self._page = 0
        self._hover = -1
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(FADE_MS)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.valueChanged.connect(lambda value: self.setWindowOpacity(float(value)))
        self._grow = 1.0
        self._hover_animation = QVariantAnimation(self)
        self._hover_animation.setDuration(HOVER_MS)
        self._hover_animation.setStartValue(0.0)
        self._hover_animation.setEndValue(1.0)
        self._hover_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_animation.valueChanged.connect(self._set_grow)
        # Runs only while the menu is open during a drag: tells when the drag has ended.
        self._drag_watch = QTimer(self)
        self._drag_watch.setInterval(100)
        self._drag_watch.timeout.connect(self._close_after_drag)

    # --- opening ------------------------------------------------------------

    def open_at(
        self, position: QPoint, targets: list[Item], caption: str, dragging: bool = False
    ) -> None:
        self.set_content(targets, caption)
        # Taking the focus would disturb a running drag.
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, dragging)
        screen = QGuiApplication.screenAt(position) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(position.x() - self.width() // 2, area.left()), area.right() - self.width())
        y = min(max(position.y() - self.height() // 2, area.top()), area.bottom() - self.height())
        self.move(x, y)
        self.setWindowOpacity(0.0)
        self.show()
        self._fade.start()
        self.raise_()
        if dragging:
            self._drag_watch.start()
        else:
            self.activateWindow()
            self.setFocus()

    def set_content(self, targets: list[Item], caption: str) -> None:
        self._targets, self._caption = list(targets), caption
        self._page, self._hover = 0, -1
        self.update()

    def page_count(self) -> int:
        return max(1, math.ceil(len(self._targets) / PAGE_SIZE))

    def visible_targets(self) -> list[Item]:
        start = self._page * PAGE_SIZE
        return self._targets[start : start + PAGE_SIZE]

    def _turn_page(self, step: int) -> None:
        self._page = (self._page + step) % self.page_count()
        self._hover = -1
        self.update()

    def _close_after_drag(self) -> None:
        if not left_button_down():
            self._drag_watch.stop()
            QTimer.singleShot(200, self.hide)  # a drop is delivered before this

    def hideEvent(self, event) -> None:
        self._drag_watch.stop()
        self._fade.stop()
        self._hover_animation.stop()
        super().hideEvent(event)

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate and not self._drag_watch.isActive():
            self.hide()
        return super().event(event)

    def focusNextPrevChild(self, forward: bool) -> bool:
        return False  # Tab turns the page instead

    # --- choosing -----------------------------------------------------------

    def _segment(self, position: QPointF) -> int:
        center = self.rect().center()
        return segment_at(
            position.x() - center.x(), position.y() - center.y(), len(self.visible_targets())
        )

    def _in_center(self, position: QPointF) -> bool:
        center = self.rect().center()
        return math.hypot(position.x() - center.x(), position.y() - center.y()) < INNER

    def _set_hover(self, index: int) -> None:
        if index != self._hover:
            self._hover = index
            self._hover_animation.stop()
            if index >= 0 and self.isVisible():
                self._hover_animation.start()
            self.update()

    def _set_grow(self, value) -> None:
        self._grow = float(value)
        self.update()

    def _choose(self, index: int, dropped: list[Path]) -> None:
        targets = self.visible_targets()
        if 0 <= index < len(targets):
            self.hide()
            self.chosen.emit(targets[index].id, dropped)

    def mouseMoveEvent(self, event) -> None:
        self._set_hover(self._segment(event.position()))

    def leaveEvent(self, event) -> None:
        self._set_hover(-1)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() is not Qt.MouseButton.LeftButton:
            self.hide()
        elif self._in_center(event.position()):
            self.hide()
            self.center_clicked.emit()
        elif (index := self._segment(event.position())) >= 0:
            self._choose(index, [])
        else:
            self.hide()

    def wheelEvent(self, event) -> None:
        self._turn_page(-1 if event.angleDelta().y() > 0 else 1)

    def keyPressEvent(self, event) -> None:
        count = len(self.visible_targets())
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.hide()
        elif key == Qt.Key.Key_Tab:
            self._turn_page(1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._choose(self._hover, [])
        elif Qt.Key.Key_1 <= key <= Qt.Key.Key_8:
            self._choose(key - Qt.Key.Key_1, [])
        elif count and key in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self._set_hover((self._hover + 1) % count)
        elif count and key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self._set_hover((self._hover - 1) % count if self._hover >= 0 else count - 1)

    # --- drag and drop --------------------------------------------------------

    def dragEnterEvent(self, event) -> None:
        files = _local_files(event.mimeData())
        if files:
            _accept_as_copy(event)
            self.files_dragged.emit(files)

    def dragMoveEvent(self, event) -> None:
        index = self._segment(event.position())
        self._set_hover(index)
        if index >= 0:
            _accept_as_copy(event)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_hover(-1)

    def dropEvent(self, event) -> None:
        index = self._segment(event.position())
        files = _local_files(event.mimeData())
        if index >= 0 and files:
            _accept_as_copy(event)
            self._choose(index, files)

    # --- painting -----------------------------------------------------------

    def paintEvent(self, event) -> None:
        paint_wheel(
            QPainter(self),
            QPointF(self.rect().center()),
            self.visible_targets(),
            hover=self._hover,
            grow=self._grow,
            caption=self._caption,
            page=self._page,
            pages=self.page_count(),
        )


def _accept_as_copy(event) -> None:
    """Always a copy: Explorer must never move or delete the user's originals."""
    event.setDropAction(Qt.DropAction.CopyAction)
    event.accept()


def _local_files(mime) -> list[Path]:
    return [Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()]


def left_button_down() -> bool:
    """Physical state of the main mouse button: during a drag that started in another
    program Qt does not know about it."""
    if os.name != "nt" or QGuiApplication.platformName() != "windows":
        return False
    import ctypes

    user32 = ctypes.windll.user32
    button = 0x02 if user32.GetSystemMetrics(23) else 0x01  # swapped mouse buttons
    return bool(user32.GetAsyncKeyState(button) & 0x8000)


def cursor_position() -> QPoint:
    return QCursor.pos()
