"""Look of the whole application: a base (dark or light) and an accent colour.

The colours are module variables that apply() replaces, so everything that is painted reads
them at paint time (theme.RED is always "the accent", whatever colour the user chose).
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication

# name: background, surface, raised, border, text, muted, disabled
BASES = {
    "black": ("#0b0b0d", "#141417", "#1d1d22", "#2c2c33", "#f3f3f5", "#9a9aa5", "#5c5c66"),
    "graphite": ("#1b1d21", "#23262b", "#2c3036", "#3b4048", "#f1f2f4", "#a3a9b3", "#676d77"),
    "light": ("#f4f4f6", "#ffffff", "#ececf0", "#d3d3da", "#18181b", "#62626c", "#a5a5ae"),
}
# name: accent, lighter, darker
ACCENTS = {
    "red": ("#e11d2e", "#ff3b4b", "#8f101c"),
    "orange": ("#e2620d", "#ff7f2a", "#8a3a05"),
    "pink": ("#d81b78", "#f74c9f", "#860f4a"),
    "violet": ("#7c3aed", "#9d6bff", "#4a1d96"),
    "blue": ("#2563eb", "#4f8bff", "#17409b"),
    "green": ("#12874b", "#22ac66", "#0a5230"),
}
DEFAULT_BASE, DEFAULT_ACCENT = "black", "red"

BLACK, SURFACE, RAISED, BORDER, TEXT, MUTED, DISABLED = BASES[DEFAULT_BASE]
RED, RED_LIGHT, RED_DARK = ACCENTS[DEFAULT_ACCENT]
ON_ACCENT = "#ffffff"  # text on the accent colour


# Chinese, Japanese and Korean share characters that each of them draws differently, so the
# font of the chosen language comes first. Without it Windows falls back to a bitmap font.
_CJK_FONTS = {
    "zh_CN": "Microsoft YaHei UI",
    "ja": "Yu Gothic UI",
    "ko": "Malgun Gothic",
}
FAMILIES = ["Segoe UI", *_CJK_FONTS.values()]


def use_language(code: str) -> None:
    """Choose the fonts; apply() then brings them into the style sheet."""
    first = [_CJK_FONTS[code]] if code in _CJK_FONTS else []
    FAMILIES[1:] = first + [name for name in _CJK_FONTS.values() if name not in first]


def _css_families() -> str:
    return ", ".join(f'"{name}"' for name in FAMILIES)


def font(points: float) -> QFont:
    """For everything that is painted; the style sheet covers the rest."""
    result = QFont()
    result.setFamilies(FAMILIES)
    result.setPointSizeF(points)
    return result


def mix(first: str, second: str, amount: float) -> str:
    """`first` with `amount` (0..1) of `second`."""
    a, b = QColor(first), QColor(second)
    channels = (
        round(x + (y - x) * amount) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True)
    )
    return QColor(*channels).name()


def _style() -> str:
    selected = mix(SURFACE, RED, 0.22)
    soft = mix(SURFACE, RED, 0.12)
    return f"""
* {{ font-family: {_css_families()}; font-size: 10pt; }}
QMainWindow, QDialog, QMessageBox {{ background: {BLACK}; }}
QLabel {{ background: transparent; color: {TEXT}; }}
QLabel#title {{ font-family: "Segoe UI Variable Display", {_css_families()};
    font-size: 20pt;
    font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#good {{ color: {mix("#1fa95b", TEXT, 0.15)}; font-weight: 600; }}
QLabel#bad {{ color: {RED_LIGHT}; font-weight: 600; }}
QLabel#heading {{ font-size: 11pt; font-weight: 600; }}
QWidget#panel {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QWidget#sidebar {{ background: {SURFACE}; border-right: 1px solid {BORDER}; }}
QScrollArea, QWidget#page {{ background: transparent; border: none; }}
QPushButton {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {RED}; }}
QPushButton:pressed {{ background: {RED_DARK}; color: {ON_ACCENT}; }}
QPushButton:focus {{ border-color: {RED_LIGHT}; }}
QPushButton:disabled {{ color: {DISABLED}; background: {SURFACE}; border-color: {BORDER}; }}
QPushButton#primary {{ background: {RED}; color: {ON_ACCENT}; border: none; font-weight: 700;
    font-size: 11pt; padding: 10px 28px; }}
QPushButton#primary:hover, QPushButton#primary:focus {{ background: {RED_LIGHT}; }}
QPushButton#primary:pressed {{ background: {RED_DARK}; }}
QPushButton#primary:disabled {{ background: {selected}; color: {MUTED}; }}
QPushButton#flat {{ background: transparent; border: none; color: {MUTED}; padding: 7px 10px; }}
QPushButton#flat:hover {{ color: {RED_LIGHT}; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: 9px; color: {MUTED};
    text-align: left; padding: 9px 12px; margin: 0 12px; font-size: 10.5pt; }}
QPushButton#nav:hover {{ color: {TEXT}; background: {RAISED}; }}
QPushButton#nav:focus {{ color: {TEXT}; }}
QPushButton#nav:checked {{ color: {TEXT}; background: {soft}; font-weight: 600; }}
QWidget#segmented {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 10px; }}
QPushButton#segment {{ background: transparent; border: none; border-radius: 7px;
    color: {MUTED}; padding: 6px 14px; }}
QPushButton#segment:hover, QPushButton#segment:focus {{ color: {TEXT}; }}
QPushButton#segment:checked {{ background: {RED}; color: {ON_ACCENT}; }}
QFrame#line {{ background: {BORDER}; border: none; max-height: 1px; min-height: 1px; }}
QPushButton#choice {{ padding: 10px 14px; text-align: left; }}
QPushButton#choice:checked {{ background: {selected}; border: 2px solid {RED}; }}
QLineEdit, QSpinBox, QKeySequenceEdit QLineEdit {{ background: {RAISED};
    color: {TEXT}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 10px;
    selection-background-color: {RED}; selection-color: {ON_ACCENT}; }}
QLineEdit:focus, QSpinBox:focus {{ border-color: {RED}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QComboBox {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 8px; padding: 6px 30px 6px 10px; }}
QComboBox:hover, QComboBox:focus, QComboBox:on {{ border-color: {RED}; }}
QComboBox:disabled {{ color: {DISABLED}; background: {SURFACE}; }}
QComboBox::drop-down {{ border: none; width: 0; }}
QComboBox::down-arrow {{ image: none; width: 0; }}
QComboBox QAbstractItemView {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER};
    selection-background-color: {RED}; selection-color: {ON_ACCENT}; outline: none;
    padding: 4px; }}
QListWidget {{ background: {SURFACE}; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 14px; padding: 8px; outline: none; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 7px; }}
QListWidget::item:hover {{ background: {RAISED}; }}
QListWidget::item:selected {{ background: {selected}; color: {TEXT}; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 5px; height: 10px; }}
QProgressBar::chunk {{ background: {RED}; border-radius: 5px; }}
QTableView {{ background: {SURFACE}; alternate-background-color: {mix(SURFACE, RAISED, 0.4)};
    color: {TEXT}; border: 1px solid {BORDER}; border-radius: 14px; gridline-color: transparent;
    selection-background-color: {selected}; selection-color: {TEXT}; outline: none; }}
QTableView::item {{ padding: 6px 10px; border: none; }}
QHeaderView, QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView::section {{ background: {SURFACE}; color: {MUTED}; border: none;
    border-bottom: 1px solid {BORDER}; padding: 8px 10px; font-weight: 600; }}
QHeaderView::section:first {{ border-top-left-radius: 14px; }}
QHeaderView::section:last {{ border-top-right-radius: 14px; }}
QStatusBar {{ background: {BLACK}; color: {MUTED}; }}
QStatusBar::item {{ border: none; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 26px 6px 26px; border-radius: 6px; }}
QMenu::item:selected {{ background: {RED}; color: {ON_ACCENT}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {RED}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BORDER}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def choose(base: str, accent: str) -> None:
    """Set the colours; unknown names give the default look."""
    global BLACK, SURFACE, RAISED, BORDER, TEXT, MUTED, DISABLED, RED, RED_LIGHT, RED_DARK
    colors = BASES.get(base, BASES[DEFAULT_BASE])
    BLACK, SURFACE, RAISED, BORDER, TEXT, MUTED, DISABLED = colors
    RED, RED_LIGHT, RED_DARK = ACCENTS.get(accent, ACCENTS[DEFAULT_ACCENT])


def apply(app: QApplication, base: str = DEFAULT_BASE, accent: str = DEFAULT_ACCENT) -> None:
    choose(base, accent)
    light = base == "light"
    app.styleHints().setColorScheme(Qt.ColorScheme.Light if light else Qt.ColorScheme.Dark)
    app.setStyle("Fusion")  # identical on every Windows version and theme
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in (
        (roles.Window, BLACK),
        (roles.Base, SURFACE),
        (roles.AlternateBase, RAISED),
        (roles.Button, RAISED),
        (roles.WindowText, TEXT),
        (roles.Text, TEXT),
        (roles.ButtonText, TEXT),
        (roles.ToolTipBase, RAISED),
        (roles.ToolTipText, TEXT),
        (roles.PlaceholderText, MUTED),
        (roles.Highlight, RED),
        (roles.HighlightedText, ON_ACCENT),
        (roles.Accent, RED),
        (roles.Link, RED_LIGHT),
    ):
        palette.setColor(role, QColor(color))
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(DISABLED))
    app.setPalette(palette)
    app.setStyleSheet(_style())


def swatch(color: str) -> QIcon:
    """A filled circle with a rim, visible on every background."""
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#8a8a94"), 2))
    painter.setBrush(QColor(color))
    painter.drawEllipse(QRectF(5, 5, 30, 30))
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)
