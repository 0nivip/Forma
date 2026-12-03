"""The window of the first start, in Forma's own look.

It shows steps one after the other. A step is a widget with a title and, if it wants, its own
buttons on the left of the footer. Today there is one step (the key that opens Orbit); a
later one, such as choosing a theme, is another Step subclass in the list given to the
window, and the window then offers Back and Next by itself.
"""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from fileconverter.core.formats import FormatFamily
from fileconverter.gui import icons, theme
from fileconverter.gui.wheel_paint import MARGIN, OUTER, paint_wheel

# The shadow must fade out completely inside the window: a margin smaller than the blur
# cuts it off with a straight edge, which shows as a grey frame on light backgrounds.
BLUR, DROP = 28, 5
MARGIN_AROUND = BLUR + 14
WIDTH = 560


class Step(QWidget):
    """One page of the welcome window."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title

    def actions(self) -> list[QPushButton]:
        """Buttons of this step, shown on the left of the footer."""
        return []


class _Sample:
    """A format as Orbit shows it, for the picture only."""

    def __init__(self, name: str, family: FormatFamily) -> None:
        self.display_name, self.family = name, family


_SAMPLES = [
    _Sample(name, FormatFamily.DOCUMENT if name == "PDF" else FormatFamily.IMAGE)
    for name in ("JPEG", "WebP", "PDF", "AVIF", "GIF", "ICO", "BMP", "TIFF")
]


class OrbitPicture(QWidget):
    """A small Orbit, painted like the real one in the colours of the current theme."""

    def __init__(self, caption: str, scale: float = 0.42) -> None:
        super().__init__()
        self.caption, self.scale = caption, scale
        side = round(2 * (OUTER + MARGIN) * scale)
        self.setFixedSize(side, side)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.scale, self.scale)
        center = QPointF(self.width(), self.height()) / (2 * self.scale)
        paint_wheel(painter, center, _SAMPLES, hover=0, grow=1.0, caption=self.caption)


class KeyStep(Step):
    """Which key opens Orbit, and that the user can change it or turn it off (Microsoft
    Store policy 10.2.8: changes to how Windows behaves need the user's consent)."""

    change_requested = Signal()

    def __init__(self, hotkey: str) -> None:
        super().__init__(self.tr("{0} opens Orbit.").format(hotkey))
        text = QLabel(
            self.tr(
                "Select files in File Explorer and press {0}: Orbit opens at the mouse pointer "
                "with the formats these files can become. Forma reacts only to this key and does "
                "not record or send anything you type. You can choose another key or turn it off "
                "at any time under Shortcuts."
            ).format(hotkey)
        )
        text.setObjectName("muted")
        text.setWordWrap(True)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(20)
        row.addWidget(OrbitPicture(hotkey), alignment=Qt.AlignmentFlag.AlignTop)
        row.addWidget(text, stretch=1, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.change_button = QPushButton(self.tr("Change or turn off"))
        self.change_button.clicked.connect(self.change_requested)

    def actions(self) -> list[QPushButton]:
        return [self.change_button]


class _Brand(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(120, 28)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        icons.paint_mark(painter, QRectF(0, 2, 24, 24))
        painter.setFont(icons.wordmark_font(19))
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(QRectF(32, 0, 88, 28), Qt.AlignmentFlag.AlignVCenter, "forma")


class WelcomeDialog(QDialog):
    """Frameless, over the main window; it follows the theme like every other widget."""

    def __init__(self, parent: QWidget, steps: list[Step]) -> None:
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("welcome")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("QDialog#welcome { background: transparent; }")
        self.setWindowTitle("Forma")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.steps = steps
        outer = QVBoxLayout(self)
        side = MARGIN_AROUND
        outer.setContentsMargins(side, side - DROP, side, side + DROP)
        panel = QWidget()
        panel.setObjectName("panel")
        panel.setFixedWidth(WIDTH)
        self.shadow = QGraphicsDropShadowEffect(panel)
        self.shadow.setBlurRadius(BLUR)
        self.shadow.setOffset(0, DROP)
        panel.setGraphicsEffect(self.shadow)
        outer.addWidget(panel)
        column = QVBoxLayout(panel)
        column.setContentsMargins(26, 20, 26, 20)
        column.setSpacing(14)
        column.addWidget(_Brand())
        self.title = QLabel()
        self.title.setObjectName("title")
        self.title.setWordWrap(True)
        column.addWidget(self.title)
        self.pages = QStackedWidget()
        for step in steps:
            self.pages.addWidget(step)
        column.addWidget(self.pages)
        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(10)
        footer.addLayout(self.actions)
        footer.addStretch()
        self.back_button = QPushButton(self.tr("Back"))
        self.back_button.clicked.connect(lambda: self.show_step(self.pages.currentIndex() - 1))
        self.next_button = QPushButton()
        self.next_button.setObjectName("primary")
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(self._next)
        footer.addWidget(self.back_button)
        footer.addWidget(self.next_button)
        column.addLayout(footer)
        self.show_step(0)

    def show_step(self, index: int) -> None:
        index = max(0, min(index, len(self.steps) - 1))
        step = self.steps[index]
        self.pages.setCurrentIndex(index)
        self.title.setText(step.title)
        while (item := self.actions.takeAt(0)) is not None:
            if item.widget():
                item.widget().hide()
        for button in step.actions():
            self.actions.addWidget(button)
            button.show()
        last = index == len(self.steps) - 1
        self.back_button.setVisible(index > 0)
        self.next_button.setText(self.tr("Got it") if last else self.tr("Next"))
        self.next_button.setFocus()

    def _next(self) -> None:
        if self.pages.currentIndex() == len(self.steps) - 1:
            self.accept()
        else:
            self.show_step(self.pages.currentIndex() + 1)

    def showEvent(self, event) -> None:
        # Softer on a light background, where a dark shadow looks dirty.
        light = QColor(theme.BLACK).lightness() > 128
        self.shadow.setColor(QColor(0, 0, 0, 45 if light else 120))
        super().showEvent(event)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None and parent.isVisible():
            center = parent.frameGeometry().center()
        else:
            center = self.screen().availableGeometry().center()
        self.move(center - self.rect().center())

    # Frameless: the panel moves the window.
    def mousePressEvent(self, event) -> None:
        if event.button() is Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
