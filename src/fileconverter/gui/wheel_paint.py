"""Geometry and painting of the wheel, shared by the radial menu and its editor."""

import functools
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QRadialGradient,
)

from fileconverter.core.formats import FormatFamily
from fileconverter.gui import theme

OUTER, INNER, MARGIN = 182, 72, 26
GROW = 10  # how far the segment under the pointer reaches out
PAGE_SIZE = 8
GAP = 7.0  # pixels between segments, the same width from the centre to the rim
ROUNDING = 9.0


def segment_at(dx: float, dy: float, count: int) -> int:
    """Segment under a point relative to the centre (0 = top, clockwise); -1 for none."""
    if count < 1 or not INNER <= math.hypot(dx, dy) <= OUTER + GROW:
        return -1
    angle = math.degrees(math.atan2(dx, -dy)) % 360
    return int((angle + 180 / count) % 360 // (360 / count))


@functools.lru_cache(maxsize=256)
def ring_segment(index: int, count: int, outer: float) -> QPainterPath:
    """One segment around (0, 0) with rounded corners and parallel gaps."""
    path = QPainterPath()
    if count == 1:
        path.addEllipse(QPointF(0, 0), outer, outer)
        path.addEllipse(QPointF(0, 0), INNER, INNER)  # odd-even fill leaves the hole
        return path
    inset = ROUNDING
    big, small = outer - inset, INNER + inset
    middle, half = math.radians(index * 360 / count - 90), math.pi / count
    edge = GAP / 2 + inset

    def point(radius: float, side: int) -> tuple[QPointF, float]:
        angle = middle + side * (half - math.asin(min(0.95, edge / radius)))
        return QPointF(math.cos(angle) * radius, math.sin(angle) * radius), angle

    (a, a_angle), (_, b_angle) = point(big, -1), point(big, 1)
    (c, c_angle), (d, d_angle) = point(small, 1), point(small, -1)
    outer_box = QRectF(-big, -big, 2 * big, 2 * big)
    inner_box = QRectF(-small, -small, 2 * small, 2 * small)
    path.moveTo(a)
    path.arcTo(outer_box, -math.degrees(a_angle), -math.degrees(b_angle - a_angle))
    path.lineTo(c)
    path.arcTo(inner_box, -math.degrees(c_angle), math.degrees(c_angle - d_angle))
    path.lineTo(d)
    path.closeSubpath()
    stroker = QPainterPathStroker()
    stroker.setWidth(2 * inset)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return path.united(stroker.createStroke(path)).simplified()


def paint_wheel(
    painter: QPainter,
    center: QPointF,
    items: list,
    hover: int = -1,
    grow: float = 1.0,
    caption: str = "",
    page: int = 0,
    pages: int = 1,
    selected: int = -1,
) -> None:
    """`grow` (0..1) is how far the hover animation of the active segment has come."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.save()
    painter.translate(center)
    _paint_shadow(painter)
    shown = items or [None] * PAGE_SIZE
    # The active segment last, so that its glow lies over its neighbours.
    for index in sorted(range(len(shown)), key=lambda i: i == hover):
        _paint_segment(
            painter, shown[index], index, len(shown), index == hover, grow, index == selected
        )
    active = items[hover] if 0 <= hover < len(items) else None
    _paint_center(painter, active, caption, page, pages)
    if active is not None:
        _paint_pointer(painter, hover, len(items), grow)
    painter.restore()


def _paint_shadow(painter: QPainter) -> None:
    radius = OUTER + MARGIN - 2
    shade = QRadialGradient(QPointF(0, 4), radius)
    strength = 40 if QColor(theme.BLACK).lightness() > 128 else 115
    shade.setColorAt(0, QColor(0, 0, 0, strength))
    shade.setColorAt(OUTER / radius, QColor(0, 0, 0, strength))
    shade.setColorAt(1, QColor(0, 0, 0, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(shade)
    painter.drawEllipse(QPointF(0, 0), radius, radius)


def _with_alpha(color: str, alpha: int) -> QColor:
    result = QColor(color)
    result.setAlpha(alpha)
    return result


def _paint_segment(painter, item, index, count, hovered, grow, selected) -> None:
    active = hovered and item is not None
    outer = OUTER + (GROW * grow if active else 0)
    path = ring_segment(index, count, round(outer, 1))
    fill = QRadialGradient(QPointF(0, 0), outer)
    if active:
        painter.setPen(QPen(_with_alpha(theme.RED, round(70 * grow)), 9))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        fill.setColorAt(INNER / outer, QColor(theme.mix(theme.RED_DARK, theme.RED, 0.15)))
        fill.setColorAt(1, QColor(theme.mix(theme.RED, theme.RED_LIGHT, 0.5)))
        border = QColor(theme.RED_LIGHT)
    else:
        alpha = 248 if item else 170
        fill.setColorAt(INNER / outer, _with_alpha(theme.SURFACE, alpha))
        fill.setColorAt(0.82, _with_alpha(theme.RAISED, alpha))
        fill.setColorAt(1, _with_alpha(theme.mix(theme.RAISED, theme.TEXT, 0.07), alpha))
        border = QColor(theme.RED_LIGHT if selected else theme.BORDER)
    painter.setBrush(fill)
    painter.setPen(QPen(border, 2.5 if selected else 1))
    painter.drawPath(path)
    if item is None:
        return
    angle = math.radians(index * 360 / count)
    direction = QPointF(math.sin(angle), -math.cos(angle))
    point = direction * ((OUTER + INNER) / 2 + 2 + (GROW * grow / 2 if active else 0))
    detail = getattr(item, "detail", "")
    paint_family(painter, point + QPointF(0, -17), item.family, active)
    width = 96.0
    painter.setPen(QColor(theme.ON_ACCENT if active else theme.TEXT))
    _text(painter, point + QPointF(0, 8), width, item.display_name, 10.5, True)
    if detail:
        painter.setPen(QColor(theme.ON_ACCENT if active else theme.MUTED))
        _text(painter, point + QPointF(0, 25), width, detail, 8, False)
    if count > 1:
        painter.setPen(QColor(theme.ON_ACCENT if active else theme.MUTED))
        _text(painter, direction * (INNER + 15), 20, str(index + 1), 7.5, False)


def _text(painter, center: QPointF, width: float, text: str, size: float, bold: bool) -> None:
    font = theme.font(size)
    font.setBold(bold)
    while size > 7 and QFontMetricsF(font).horizontalAdvance(text) > width:
        size -= 0.5
        font.setPointSizeF(size)
    text = QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, width)
    painter.setFont(font)
    box = QRectF(center.x() - width / 2, center.y() - 12, width, 24)
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


def _paint_pointer(painter, index: int, count: int, grow: float) -> None:
    """A short arc on the hub that points at the active segment."""
    span = min(70.0, 360 / count) * (0.5 + 0.5 * grow)
    middle = 90 - index * 360 / count
    box = QRectF(-INNER + 8, -INNER + 8, 2 * INNER - 16, 2 * INNER - 16)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(theme.RED_LIGHT), 4, c=Qt.PenCapStyle.RoundCap))
    painter.drawArc(box, round((middle - span / 2) * 16), round(span * 16))


def _paint_center(painter, active, caption: str, page: int, pages: int) -> None:
    hub = QRadialGradient(QPointF(0, -20), INNER)
    hub.setColorAt(0, QColor(theme.RAISED))
    hub.setColorAt(1, QColor(theme.BLACK))
    painter.setBrush(hub)
    painter.setPen(QPen(QColor(theme.mix(theme.BORDER, theme.RED, 0.35)), 1.5))
    painter.drawEllipse(QPointF(0, 0), INNER - 8, INNER - 8)
    lift = 8 if pages > 1 else 0
    if active is not None:
        painter.setPen(QColor(theme.RED_LIGHT))
        name = getattr(active, "detail", "") or active.display_name
        _text(painter, QPointF(0, -10 - lift), 100, name, 14, True)
        painter.setPen(QColor(theme.MUTED))
        _text(painter, QPointF(0, 14 - lift), 100, caption.partition("\n")[0], 8.5, False)
    else:
        font = theme.font(10)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT))
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        painter.drawText(QRectF(-50, -36 - lift, 100, 72), flags, caption)
    if pages > 1:
        painter.setPen(Qt.PenStyle.NoPen)
        width = min(12.0, 84 / pages)
        start = -width * (pages - 1) / 2
        for number in range(pages):
            painter.setBrush(QColor(theme.RED if number == page else theme.BORDER))
            painter.drawEllipse(QPointF(start + width * number, 40), 3.4, 3.4)


def paint_family(painter, center: QPointF, family: FormatFamily, active: bool) -> None:
    """A small line drawing per kind of file."""
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(
        QPen(
            QColor(theme.ON_ACCENT if active else theme.RED_LIGHT),
            1.7,
            c=Qt.PenCapStyle.RoundCap,
            j=Qt.PenJoinStyle.RoundJoin,
        )
    )
    x, y = center.x(), center.y()
    if family is FormatFamily.IMAGE:
        painter.drawRoundedRect(QRectF(x - 11, y - 9, 22, 18), 4, 4)
        painter.drawEllipse(QPointF(x - 4.5, y - 3.5), 1.6, 1.6)
        painter.drawPolyline(
            [QPointF(x - 8, y + 6), QPointF(x - 2, y + 0.5), QPointF(x + 1.5, y + 3.5)]
            + [QPointF(x + 5, y - 1), QPointF(x + 9, y + 4)]
        )
    elif family is FormatFamily.VIDEO:
        painter.drawRoundedRect(QRectF(x - 11, y - 9, 22, 18), 4, 4)
        painter.drawPolygon([QPointF(x - 3, y - 4.5), QPointF(x + 5, y), QPointF(x - 3, y + 4.5)])
    elif family is FormatFamily.AUDIO:
        for offset, height in ((-9, 3), (-4.5, 7), (0, 4.5), (4.5, 9), (9, 3)):
            painter.drawLine(QPointF(x + offset, y - height), QPointF(x + offset, y + height))
    elif family is FormatFamily.ARCHIVE:
        painter.drawRoundedRect(QRectF(x - 10, y - 5, 20, 14), 2, 2)
        painter.drawRoundedRect(QRectF(x - 12, y - 10, 24, 5), 2, 2)
        painter.drawLine(QPointF(x - 3, y), QPointF(x + 3, y))
    else:
        fold = [QPointF(x - 8, y - 10), QPointF(x + 3, y - 10), QPointF(x + 8, y - 5)]
        painter.drawPolygon([*fold, QPointF(x + 8, y + 10), QPointF(x - 8, y + 10)])
        for offset in (-2, 2, 6):
            painter.drawLine(QPointF(x - 4, y + offset), QPointF(x + 4, y + offset))
