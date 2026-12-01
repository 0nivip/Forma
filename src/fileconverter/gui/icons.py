"""Forma's own line icons and logo, drawn on a 24 x 24 grid. No icon font is needed."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from fileconverter.gui import theme

WORDMARK_FONTS = ["Bahnschrift", "Segoe UI Variable Display", "Segoe UI"]


def _home(p: QPainterPath) -> None:
    p.moveTo(3.5, 11)
    p.lineTo(12, 4)
    p.lineTo(20.5, 11)
    p.moveTo(6, 9.5)
    p.lineTo(6, 20)
    p.lineTo(18, 20)
    p.lineTo(18, 9.5)
    p.moveTo(10, 20)
    p.lineTo(10, 14.5)
    p.lineTo(14, 14.5)
    p.lineTo(14, 20)


def _wheel(p: QPainterPath) -> None:
    p.addEllipse(QPointF(12, 12), 10, 10)
    p.addEllipse(QPointF(12, 12), 4, 4)
    for degrees in (0, 60, 120, 180, 240, 300):
        x, y = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        p.moveTo(12 + 4 * x, 12 + 4 * y)
        p.lineTo(12 + 10 * x, 12 + 10 * y)


def _presets(p: QPainterPath) -> None:
    for y, knob in ((6.5, 15.5), (12, 8), (17.5, 13)):
        p.moveTo(4, y)
        p.lineTo(knob - 2, y)
        p.addEllipse(QPointF(knob, y), 2, 2)
        p.moveTo(knob + 2, y)
        p.lineTo(20, y)


def _shortcuts(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(3, 6, 18, 12), 2.5, 2.5)
    for x in (7, 10.3, 13.7, 17):
        p.moveTo(x - 0.2, 10)
        p.lineTo(x + 0.2, 10)
    p.moveTo(8.5, 14.2)
    p.lineTo(15.5, 14.2)


def _theme(p: QPainterPath) -> None:
    p.moveTo(12, 3.5)
    p.cubicTo(15, 7.5, 18, 10.5, 18, 14.3)
    p.cubicTo(18, 17.8, 15.3, 20.5, 12, 20.5)
    p.cubicTo(8.7, 20.5, 6, 17.8, 6, 14.3)
    p.cubicTo(6, 10.5, 9, 7.5, 12, 3.5)
    p.moveTo(9, 14.5)
    p.cubicTo(9, 16.4, 10.2, 17.5, 12, 17.6)


def _engines(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(6.5, 6.5, 11, 11), 2, 2)
    p.addRoundedRect(QRectF(10, 10, 4, 4), 1, 1)
    for at in (9.5, 14.5):
        for a, b in ((3.5, 6.5), (17.5, 20.5)):
            p.moveTo(at, a)
            p.lineTo(at, b)
            p.moveTo(a, at)
            p.lineTo(b, at)


def _general(p: QPainterPath) -> None:
    teeth, points = 8, []
    for step in range(teeth * 4):
        angle = math.radians((step - 0.5) * 360 / (teeth * 4))
        radius = 9 if step % 4 in (0, 1) else 6.9
        points.append(QPointF(12 + math.cos(angle) * radius, 12 + math.sin(angle) * radius))
    p.moveTo(points[0])
    for point in points[1:]:
        p.lineTo(point)
    p.closeSubpath()
    p.addEllipse(QPointF(12, 12), 2.8, 2.8)


def _about(p: QPainterPath) -> None:
    p.addEllipse(QPointF(12, 12), 8.5, 8.5)
    p.moveTo(12, 11.2)
    p.lineTo(12, 16)
    p.moveTo(12, 7.8)
    p.lineTo(12, 8)


def _heart(p: QPainterPath) -> None:
    p.moveTo(12, 19.5)
    p.cubicTo(5, 14.8, 3.5, 11.8, 3.5, 9.2)
    p.cubicTo(3.5, 4.2, 9.8, 3.4, 12, 7.6)
    p.cubicTo(14.2, 3.4, 20.5, 4.2, 20.5, 9.2)
    p.cubicTo(20.5, 11.8, 19, 14.8, 12, 19.5)


def _link(p: QPainterPath) -> None:
    p.moveTo(11, 5.5)
    p.lineTo(5, 5.5)
    p.lineTo(5, 19)
    p.lineTo(18.5, 19)
    p.lineTo(18.5, 13)
    p.moveTo(14, 4.5)
    p.lineTo(19.5, 4.5)
    p.lineTo(19.5, 10)
    p.moveTo(19.5, 4.5)
    p.lineTo(11.5, 12.5)


def _plus(p: QPainterPath) -> None:
    p.moveTo(12, 5)
    p.lineTo(12, 19)
    p.moveTo(5, 12)
    p.lineTo(19, 12)


def _minimize(p: QPainterPath) -> None:
    p.moveTo(7, 12)
    p.lineTo(17, 12)


def _maximize(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(7.5, 7.5, 9, 9), 1.5, 1.5)


def _restore(p: QPainterPath) -> None:
    p.addRoundedRect(QRectF(7, 9.5, 7.5, 7.5), 1.5, 1.5)
    p.moveTo(10, 7)
    p.lineTo(15.5, 7)
    p.quadTo(17, 7, 17, 8.5)
    p.lineTo(17, 14)


def _close(p: QPainterPath) -> None:
    p.moveTo(7.5, 7.5)
    p.lineTo(16.5, 16.5)
    p.moveTo(16.5, 7.5)
    p.lineTo(7.5, 16.5)


def _left(p: QPainterPath) -> None:
    p.moveTo(14.5, 6)
    p.lineTo(8.5, 12)
    p.lineTo(14.5, 18)


def _right(p: QPainterPath) -> None:
    p.moveTo(9.5, 6)
    p.lineTo(15.5, 12)
    p.lineTo(9.5, 18)


_DRAWINGS = {
    name[1:]: function
    for name, function in list(globals().items())
    if name.startswith("_") and not name.startswith("__") and callable(function)
}
NAMES = tuple(_DRAWINGS)


def paint_icon(painter: QPainter, name: str, box: QRectF, color: str, width: float = 1.6) -> None:
    path = QPainterPath()
    _DRAWINGS[name](path)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(box.topLeft())
    painter.scale(box.width() / 24, box.height() / 24)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    round_cap, round_join = Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
    painter.setPen(QPen(QColor(color), width, c=round_cap, j=round_join))
    painter.drawPath(path)
    painter.restore()


def _blank(width: int, height: int, scale: int = 2) -> QPixmap:
    pixmap = QPixmap(width * scale, height * scale)
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    return pixmap


def icon(name: str, color: str, checked: str | None = None, size: int = 22) -> QIcon:
    result = QIcon()
    for value, state in ((color, QIcon.State.Off), (checked or color, QIcon.State.On)):
        pixmap = _blank(size, size)
        painter = QPainter(pixmap)
        paint_icon(painter, name, QRectF(0, 0, size, size), value)
        painter.end()
        result.addPixmap(pixmap, QIcon.Mode.Normal, state)
    return result


def paint_mark(painter: QPainter, box: QRectF) -> None:
    """The logo: one shape turning into another. A square on the left, a circle on the
    right, cut by a slanted gap."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(box.topLeft())
    painter.scale(box.width() / 64, box.height() / 64)
    painter.setPen(Qt.PenStyle.NoPen)
    square, circle = QPainterPath(), QPainterPath()
    square.addRoundedRect(QRectF(5, 8, 48, 48), 11, 11)
    circle.addEllipse(QPointF(35, 32), 24, 24)
    left, right = QPainterPath(), QPainterPath()
    left.addPolygon([QPointF(0, 0), QPointF(37, 0), QPointF(23, 64), QPointF(0, 64)])
    left.closeSubpath()
    right.addPolygon([QPointF(43, 0), QPointF(64, 0), QPointF(64, 64), QPointF(29, 64)])
    right.closeSubpath()
    fill = QLinearGradient(QPointF(30, 8), QPointF(60, 56))
    fill.setColorAt(0, QColor(theme.RED_LIGHT))
    fill.setColorAt(1, QColor(theme.mix(theme.RED, theme.RED_DARK, 0.35)))
    painter.setBrush(QColor(theme.TEXT))
    painter.drawPath(square.intersected(left))
    painter.setBrush(fill)
    painter.drawPath(circle.intersected(right))
    painter.restore()


def wordmark_font(pixels: int) -> QFont:
    font = QFont()
    font.setFamilies(WORDMARK_FONTS)
    font.setPixelSize(pixels)
    font.setWeight(QFont.Weight.DemiBold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
    return font


def app_icon() -> QIcon:
    """The mark on a dark tile: visible on light and dark taskbars."""
    result = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 256):
        pixmap = _blank(size, size, 1)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tile = QLinearGradient(QPointF(0, 0), QPointF(0, size))
        tile.setColorAt(0, QColor("#26262c"))
        tile.setColorAt(1, QColor("#0e0e11"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tile)
        painter.drawRoundedRect(QRectF(0, 0, size, size), size * 0.23, size * 0.23)
        inset = size * (0.10 if size <= 24 else 0.15)
        text, theme.TEXT = theme.TEXT, "#f3f3f5"  # the tile is dark in every theme
        try:
            paint_mark(painter, QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
        finally:
            theme.TEXT = text
        painter.end()
        result.addPixmap(pixmap)
    return result
