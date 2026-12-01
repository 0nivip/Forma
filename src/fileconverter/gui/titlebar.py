"""Forma's own title bar on a normal Windows frame.

The window keeps the native frame styles, so resizing, snapping, the snap layouts of
Windows 11, shadow, rounded corners and animations work as in every other program. Only the
area of the native caption is given to the client (WM_NCCALCSIZE).
"""

import ctypes
import os
from ctypes import wintypes

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QMainWindow, QWidget

from fileconverter.gui import icons, theme

HEIGHT, BUTTON_WIDTH, RESIZE_BORDER = 44, 46, 6
_WM_NCCALCSIZE, _WM_NCHITTEST = 0x0083, 0x0084
_WM_NCMOUSEMOVE, _WM_NCLBUTTONDOWN, _WM_NCLBUTTONUP, _WM_NCMOUSELEAVE = 0xA0, 0xA1, 0xA2, 0x2A2
_HTCLIENT, _HTCAPTION, _HTMAXBUTTON = 1, 2, 9
_EDGES = {  # (left, right, top, bottom) -> hit test code
    (1, 0, 0, 0): 10,
    (0, 1, 0, 0): 11,
    (0, 0, 1, 0): 12,
    (1, 0, 1, 0): 13,
    (0, 1, 1, 0): 14,
    (0, 0, 0, 1): 15,
    (1, 0, 0, 1): 16,
    (0, 1, 0, 1): 17,
}
_STYLES = 0x00C00000 | 0x00040000 | 0x00020000 | 0x00010000 | 0x00080000
_SWP = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # only: the frame changed


class _Button(QAbstractButton):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.glyph = name
        self.native_hover = False  # the maximize button gets no normal mouse events
        self.setFixedSize(BUTTON_WIDTH, HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def enterEvent(self, event) -> None:
        self.update()

    def leaveEvent(self, event) -> None:
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        hover = self.underMouse() or self.native_hover
        color = theme.TEXT if self.window().isActiveWindow() else theme.MUTED
        if hover:
            closing = self.glyph == "close"
            back = "#c42b1c" if closing else theme.mix(theme.SURFACE, theme.TEXT, 0.10)
            painter.fillRect(self.rect(), QColor(back))
            color = "#ffffff" if closing else theme.TEXT
        box = QRectF((self.width() - 22) / 2, (self.height() - 22) / 2, 22, 22)
        icons.paint_icon(painter, self.glyph, box, color, 1.3)


class _Brand(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(HEIGHT)

    def sizeHint(self) -> QSize:
        return QSize(190, HEIGHT)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        icons.paint_mark(painter, QRectF(16, (HEIGHT - 26) / 2, 26, 26))
        painter.setFont(icons.wordmark_font(21))
        painter.setPen(QColor(theme.TEXT))
        box = QRectF(51, 0, self.width() - 51, HEIGHT - 1)
        painter.drawText(box, Qt.AlignmentFlag.AlignVCenter, "forma")


class TitleBar(QWidget):
    def __init__(self, window: QMainWindow) -> None:
        super().__init__(window)
        self.setObjectName("titlebar")
        self.setFixedHeight(HEIGHT)
        self.brand = _Brand()
        self.minimize_button = _Button("minimize")
        self.maximize_button = _Button("maximize")
        self.close_button = _Button("close")
        self.retranslate()
        self.minimize_button.clicked.connect(window.showMinimized)
        self.maximize_button.clicked.connect(self.toggle_maximized)
        self.close_button.clicked.connect(window.close)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.brand)
        row.addStretch()
        for button in self.buttons():
            row.addWidget(button)

    def buttons(self) -> tuple[_Button, ...]:
        return self.minimize_button, self.maximize_button, self.close_button

    def retranslate(self) -> None:
        self.minimize_button.setAccessibleName(self.tr("Minimize"))
        self.maximize_button.setAccessibleName(self.tr("Maximize"))
        self.close_button.setAccessibleName(self.tr("Close"))

    def toggle_maximized(self) -> None:
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()

    def sync(self) -> None:
        self.maximize_button.glyph = "restore" if self.window().isMaximized() else "maximize"
        self.update()
        for button in self.buttons():
            button.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme.SURFACE))
        painter.fillRect(0, self.height() - 1, self.width(), 1, QColor(theme.BORDER))

    # Only where Windows does not move the window itself (other platforms).
    def mousePressEvent(self, event) -> None:
        if event.button() is Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() is Qt.MouseButton.LeftButton:
            self.toggle_maximized()


class FramelessMainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._native = os.name == "nt" and QGuiApplication.platformName() == "windows"
        self.titlebar = TitleBar(self)
        self.setMenuWidget(self.titlebar)
        if self._native:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        else:
            self.titlebar.hide()

    def event(self, event: QEvent) -> bool:
        kind = event.type()
        if kind == QEvent.Type.WinIdChange and self._native:
            self._restore_native_frame()
        result = super().event(event)
        if kind in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            self.titlebar.sync()
        return result

    def _restore_native_frame(self) -> None:
        user32 = ctypes.windll.user32
        handle = wintypes.HWND(int(self.winId()))
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        style = user32.GetWindowLongW(handle, -16)
        user32.SetWindowLongW(handle, -16, ctypes.c_long(style | _STYLES).value)
        user32.SetWindowPos(handle, None, 0, 0, 0, 0, _SWP)

    def nativeEvent(self, event_type, message):
        if not self._native or event_type != b"windows_generic_MSG":
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == _WM_NCCALCSIZE and msg.wParam:
            if ctypes.windll.user32.IsZoomed(wintypes.HWND(msg.hWnd)):
                _limit_to_work_area(msg.hWnd, wintypes.RECT.from_address(msg.lParam))
            return True, 0
        if msg.message == _WM_NCHITTEST:
            code = self._hit_test(msg)
            self._hover_maximize(code == _HTMAXBUTTON)
            return True, code
        if msg.message == _WM_NCMOUSELEAVE:
            self._hover_maximize(False)
        elif msg.wParam == _HTMAXBUTTON and msg.message in (_WM_NCLBUTTONDOWN, _WM_NCLBUTTONUP):
            if msg.message == _WM_NCLBUTTONUP:
                self.titlebar.toggle_maximized()
            return True, 0
        return False, 0

    def _hover_maximize(self, on: bool) -> None:
        button = self.titlebar.maximize_button
        if button.native_hover != on:
            button.native_hover = on
            button.update()

    def _hit_test(self, msg) -> int:
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(wintypes.HWND(msg.hWnd), ctypes.byref(rect))
        # Signed 16-bit: monitors left of or above the main one have negative coordinates.
        x = ctypes.c_short(msg.lParam & 0xFFFF).value - rect.left
        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value - rect.top
        ratio = self.devicePixelRatioF()
        size = (rect.right - rect.left, rect.bottom - rect.top)
        if self.isMaximized():
            corner = wintypes.POINT(0, 0)
            ctypes.windll.user32.ClientToScreen(wintypes.HWND(msg.hWnd), ctypes.byref(corner))
            x, y = x - (corner.x - rect.left), y - (corner.y - rect.top)
        return self.hit_code(x / ratio, y / ratio, size[0] / ratio, size[1] / ratio)

    def hit_code(self, x: float, y: float, width: float, height: float) -> int:
        """What is at this point of the window (logical pixels)."""
        if not self.isMaximized():
            edge = RESIZE_BORDER
            edges = (x < edge, x >= width - edge, y < edge, y >= height - edge)
            if any(edges):
                return _EDGES.get(tuple(map(int, edges)), _HTCLIENT)
        if not 0 <= y < HEIGHT:
            return _HTCLIENT
        point = self.titlebar.mapFrom(self, QPoint(int(x), int(y)))
        child = self.titlebar.childAt(point)
        if child is self.titlebar.maximize_button:
            return _HTMAXBUTTON
        return _HTCLIENT if isinstance(child, _Button) else _HTCAPTION


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("monitor", wintypes.RECT),
        ("work", wintypes.RECT),
        ("flags", wintypes.DWORD),
    ]


def _limit_to_work_area(hwnd: int, rect: wintypes.RECT) -> None:
    """A maximized window with a frame would reach beyond the screen on every side."""
    user32 = ctypes.windll.user32
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    info = _MonitorInfo()
    info.size = ctypes.sizeof(info)
    monitor = wintypes.HANDLE(user32.MonitorFromWindow(wintypes.HWND(hwnd), 2))
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return
    rect.left, rect.top = info.work.left, info.work.top
    rect.right, rect.bottom = info.work.right, info.work.bottom
    if rect.bottom == info.monitor.bottom:
        rect.bottom -= 1  # otherwise an automatically hidden taskbar could not come back
