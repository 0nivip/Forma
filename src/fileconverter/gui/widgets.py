"""Small widgets shared by the pages."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from fileconverter.gui import icons, theme

COMBO_HEIGHT = 36


def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("heading")
    return label


class ComboBox(QComboBox):
    """Styled like the other fields (a style sheet alone would lose the arrow)."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(COMBO_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def wheelEvent(self, event) -> None:
        event.ignore()  # scrolling a page must not change its settings

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = theme.MUTED if self.isEnabled() else theme.DISABLED
        round_cap = Qt.PenCapStyle.RoundCap
        painter.setPen(QPen(QColor(color), 1.7, c=round_cap, j=Qt.PenJoinStyle.RoundJoin))
        x, y = self.width() - 18, self.height() / 2
        painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class Switch(QCheckBox):
    """An on/off switch; behaves like a check box."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        width = QFontMetricsF(self.font()).horizontalAdvance(self.text())
        return QSize(round(50 + width), 28)

    def minimumSizeHint(self) -> QSize:
        return QSize(min(260, self.sizeHint().width()), 28)  # a long text is shortened

    def hitButton(self, position) -> bool:
        return self.rect().contains(position)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        y = self.height() / 2
        on, enabled = self.isChecked(), self.isEnabled()
        track = theme.RED if on else theme.mix(theme.RAISED, theme.TEXT, 0.12)
        if not enabled:
            track = theme.mix(track, theme.SURFACE, 0.6)
        painter.setBrush(QColor(track))
        focus = QPen(QColor(theme.RED_LIGHT), 2)
        painter.setPen(focus if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(1, y - 10, 36, 20), 10, 10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.ON_ACCENT if enabled else theme.DISABLED))
        painter.drawEllipse(QPointF(27 if on else 11, y), 7, 7)
        painter.setPen(QColor(theme.TEXT if enabled else theme.DISABLED))
        box = QRectF(47, 0, self.width() - 47, self.height())
        flags = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextShowMnemonic
        elide = Qt.TextElideMode.ElideRight
        text = painter.fontMetrics().elidedText(self.text(), elide, int(box.width()))
        painter.drawText(box, flags, text)


class Segmented(QWidget):
    """A few alternatives side by side, exactly one of them chosen."""

    chosen = Signal(str)

    def __init__(self, choices: list[tuple[str, str]], current: str) -> None:
        super().__init__()
        self.setObjectName("segmented")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._group = QButtonGroup(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self.buttons: dict[str, QPushButton] = {}
        for value, text in choices:
            button = QPushButton(text)
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, v=value: self.chosen.emit(v))
            self._group.addButton(button)
            self.buttons[value] = button
            row.addWidget(button)
        row.addStretch()
        self.set_value(current)

    def value(self) -> str:
        return next(value for value, button in self.buttons.items() if button.isChecked())

    def set_value(self, value: str) -> None:
        self.buttons.get(value, next(iter(self.buttons.values()))).setChecked(True)


class DropZone(QWidget):
    """Shown while the list is empty. The window itself handles the drop."""

    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._highlight = False
        self._hotkey = ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(250)

    def set_highlight(self, on: bool) -> None:
        if on != self._highlight:
            self._highlight = on
            self.update()

    def set_hotkey(self, text: str) -> None:
        self._hotkey = text
        self.update()

    def enterEvent(self, event) -> None:
        self.set_highlight(True)

    def leaveEvent(self, event) -> None:
        self.set_highlight(False)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() is Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        x = area.center().x()
        y = area.center().y() - (36 if self._hotkey else 14)
        # A soft light behind the icon instead of a flat surface.
        light = QRadialGradient(QPointF(x, y - 40), max(area.width(), area.height()) * 0.55)
        strength = 0.14 if self._highlight else 0.05
        light.setColorAt(0, QColor(theme.mix(theme.SURFACE, theme.RED, strength)))
        light.setColorAt(1, QColor(theme.SURFACE))
        painter.setBrush(light)
        edge = theme.RED if self._highlight else theme.BORDER
        painter.setPen(QPen(QColor(edge), 1.5))
        painter.drawRoundedRect(area, 18, 18)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.mix(theme.SURFACE, theme.RED, 0.16)))
        painter.drawEllipse(QPointF(x, y - 44), 38, 38)
        painter.setPen(
            QPen(
                QColor(theme.RED_LIGHT),
                3.2,
                c=Qt.PenCapStyle.RoundCap,
                j=Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.drawLine(QPointF(x, y - 58), QPointF(x, y - 38))
        painter.drawPolyline([QPointF(x - 8, y - 45), QPointF(x, y - 37), QPointF(x + 8, y - 45)])
        painter.drawPolyline(
            [QPointF(x - 14, y - 36), QPointF(x - 14, y - 29)]
            + [QPointF(x + 14, y - 29), QPointF(x + 14, y - 36)]
        )
        self._line(painter, area, y + 24, self.tr("Drop files here"), 17, theme.TEXT, True)
        self._line(
            painter, area, y + 54, self.tr("or click to choose them"), 10, theme.MUTED, False
        )
        if self._hotkey:
            self._hint(painter, x, y + 108)

    @staticmethod
    def _line(painter, area, y, text, size, color, bold) -> None:
        font = theme.font(size)
        font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(color))
        box = QRectF(area.left(), y - 18, area.width(), 36)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _hint(self, painter, x: float, y: float) -> None:
        """Text with the key drawn as a key cap."""
        before, _, after = self.tr("Select files in Explorer and press {0}").partition("{0}")
        font = theme.font(10)
        metrics = QFontMetricsF(font)
        widths = [metrics.horizontalAdvance(text) for text in (before, self._hotkey, after)]
        cap = widths[1] + 22
        left = x - (widths[0] + cap + widths[2]) / 2
        painter.setFont(font)
        painter.setPen(QColor(theme.MUTED))
        middle = Qt.AlignmentFlag.AlignVCenter
        painter.drawText(QRectF(left, y - 14, widths[0] + 4, 28), middle, before)
        painter.setBrush(QColor(theme.RAISED))
        painter.setPen(QPen(QColor(theme.mix(theme.BORDER, theme.TEXT, 0.15)), 1))
        painter.drawRoundedRect(QRectF(left + widths[0] + 2, y - 14, cap - 4, 28), 7, 7)
        painter.setPen(QColor(theme.TEXT))
        box = QRectF(left + widths[0], y - 14, cap, 28)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self._hotkey)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(QRectF(left + widths[0] + cap, y - 14, widths[2] + 4, 28), middle, after)


def set_icon(button: QPushButton, name: str, color: str, checked: str | None = None) -> None:
    button.setIcon(icons.icon(name, color, checked))
    button.setIconSize(QSize(20, 20))
