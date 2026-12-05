"""One key (Ctrl or Shift) as the trigger of the wheel, only while Explorer is in front.

Uses Raw Input, not a keyboard hook: Windows sends a copy of the key events afterwards, so
nothing can be delayed, changed or swallowed. It is switched on only while an Explorer window
or the desktop is the foreground window, and off again everywhere else. Of each event only
"is it our key?" is looked at; nothing is stored.
"""

import ctypes
import logging
import os
import time
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QTimer
from PySide6.QtGui import QWindow

from fileconverter.infrastructure import explorer

logger = logging.getLogger(__name__)

TAP_KEYS = {"Ctrl": 0x11, "Shift": 0x10}
MAX_TAP_S = 0.35
SETTLE_MS = (150, 450, 900)  # a new Explorer window needs a while to come in front
# While a window of Forma itself is in front, what is in front is also looked at this
# often: Windows does not always report the switch away from it (seen after a restart,
# when the new main window had just been activated), and the key would stay deaf.
OWN_WINDOW_CHECK_MS = 500
_WM_INPUT, _RID_INPUT, _RIM_TYPEKEYBOARD = 0x00FF, 0x10000003, 1
_RIDEV_REMOVE, _RIDEV_INPUTSINK = 0x1, 0x100
_EVENT_SYSTEM_FOREGROUND = 0x0003
_BUTTONS = (0x01, 0x02, 0x04)  # left, right, middle


class TapDetector:
    """A tap: our key alone, pressed and released quickly, without a mouse click meanwhile.
    Pressing it while the mouse drags something counts at once."""

    def __init__(self, key: int) -> None:
        self._key = key
        self._held: set[int] = set()
        self._since: float | None = None

    def reset(self) -> None:
        self._held.clear()
        self._since = None

    def feed(
        self, key: int, down: bool, now: float, dragging: bool, clicked: Callable[[], bool]
    ) -> bool:
        """True if the wheel should open. `clicked()`: was a mouse button pressed since the
        last call?"""
        if not down:
            was_held = key in self._held
            self._held.discard(key)
            if key != self._key:
                return False
            since, self._since = self._since, None
            return was_held and since is not None and now - since <= MAX_TAP_S and not clicked()
        if key in self._held:
            return False  # auto-repeat
        self._held.add(key)
        if key != self._key or len(self._held) > 1:
            self._since = None  # part of a combination such as Ctrl+C
            return False
        clicked()  # forget earlier clicks
        self._since = None if dragging else now
        return dragging


class _Device(ctypes.Structure):
    _fields_ = [
        ("page", wintypes.USHORT),
        ("usage", wintypes.USHORT),
        ("flags", wintypes.DWORD),
        ("window", wintypes.HWND),
    ]


class _RawKeyboard(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("size", wintypes.DWORD),
        ("device", wintypes.HANDLE),
        ("wparam", wintypes.WPARAM),
        ("make_code", wintypes.USHORT),
        ("flags", wintypes.USHORT),
        ("reserved", wintypes.USHORT),
        ("key", wintypes.USHORT),
        ("message", wintypes.UINT),
        ("extra", wintypes.ULONG),
        ("_rest", ctypes.c_byte * 32),
    ]


class TapTrigger(QAbstractNativeEventFilter):
    def __init__(self, callback: Callable[[], None]) -> None:
        super().__init__()
        self._callback = callback
        self._detector: TapDetector | None = None
        self._window: QWindow | None = None
        self._listening = False
        self._hook = None
        self._on_foreground = None
        self._settle = QTimer()
        self._settle.setSingleShot(True)
        self._settle.timeout.connect(self._check_again)
        self._checks = 0
        self._watch = QTimer()  # only while a window of Forma is in front
        self._watch.setInterval(OWN_WINDOW_CHECK_MS)
        self._watch.timeout.connect(self._listen_if_explorer)

    def start(self, name: str) -> bool:
        self.stop()
        if os.name != "nt" or name not in TAP_KEYS:
            return False
        self._detector = TapDetector(TAP_KEYS[name])
        if QCoreApplication.instance().platformName() != "windows":
            return True  # tests
        self._window = QWindow()  # never shown; only receives the messages
        self._window.create()
        QCoreApplication.instance().installNativeEventFilter(self)
        user32 = ctypes.windll.user32
        proto = ctypes.WINFUNCTYPE(
            None,
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.HWND,
            wintypes.LONG,
            wintypes.LONG,
            wintypes.DWORD,
            wintypes.DWORD,
        )
        self._on_foreground = proto(lambda hook, event, hwnd, *rest: self._on_event(hwnd))
        user32.SetWinEventHook.restype = wintypes.HANDLE
        event = _EVENT_SYSTEM_FOREGROUND
        self._hook = user32.SetWinEventHook(event, event, None, self._on_foreground, 0, 0, 0)
        if not self._hook:
            logger.warning("Cannot watch the foreground window")
            self.stop()
            return False
        self._listen_if_explorer()
        return True

    def stop(self) -> None:
        if self._hook:
            user32 = ctypes.windll.user32
            user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
            user32.UnhookWinEvent(self._hook)
        self._hook = None
        self._settle.stop()
        self._watch.stop()
        self._listen(False)
        if self._window is not None:
            QCoreApplication.instance().removeNativeEventFilter(self)
            self._window.destroy()
        self._window = None
        self._detector = None

    def _on_event(self, hwnd: int | None) -> None:
        # Called by Windows through ctypes, which would print an error and drop it.
        try:
            self._foreground_changed(hwnd)
        except Exception:
            logger.exception("Handling a change of the foreground window failed")

    def _foreground_changed(self, hwnd: int | None) -> None:
        # The event comes before the window really is in front, so its own handle counts now,
        # and what is in front is looked at once more when everything has settled.
        self._listen(explorer.is_explorer(hwnd or 0))
        self._checks = 0
        self._settle.start(SETTLE_MS[0])

    def _check_again(self) -> None:
        self._listen_if_explorer()
        self._checks += 1
        if self._checks < len(SETTLE_MS):
            self._settle.start(SETTLE_MS[self._checks])

    def _listen_if_explorer(self) -> None:
        hwnd = explorer.foreground_window()
        self._listen(explorer.is_explorer(hwnd))
        if self._window is not None and _is_own(hwnd):
            if not self._watch.isActive():
                self._watch.start()
        else:
            self._watch.stop()

    def _listen(self, on: bool) -> None:
        if on == self._listening or self._window is None:
            return
        flags = _RIDEV_INPUTSINK if on else _RIDEV_REMOVE
        window = int(self._window.winId()) if on else None
        device = _Device(1, 6, flags, window)  # generic desktop page, keyboard
        if ctypes.windll.user32.RegisterRawInputDevices(
            ctypes.byref(device), 1, ctypes.sizeof(device)
        ):
            self._listening = on
        else:
            logger.warning("Cannot switch keyboard input %s", "on" if on else "off")
        if self._detector is not None:
            self._detector.reset()

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == _WM_INPUT and self._listening:
                self._read(msg.lParam)
        return False, 0

    def _read(self, handle: int) -> None:
        user32 = ctypes.windll.user32
        data, size = _RawKeyboard(), wintypes.UINT(ctypes.sizeof(_RawKeyboard))
        header = _RawKeyboard.make_code.offset
        user32.GetRawInputData.argtypes = [
            wintypes.LPARAM,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.UINT,
        ]
        read = user32.GetRawInputData(
            handle, _RID_INPUT, ctypes.byref(data), ctypes.byref(size), header
        )
        if read in (0, 0xFFFFFFFF) or data.type != _RIM_TYPEKEYBOARD or data.key >= 0xFF:
            return
        if self._detector is not None and self._detector.feed(
            data.key, not data.flags & 1, time.monotonic(), _left_down(), _clicked
        ):
            self._callback()


def _is_own(hwnd: int) -> bool:
    """Whether the window belongs to this program."""
    if not hwnd:
        return False
    user32 = ctypes.WinDLL("user32")
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return pid.value == os.getpid()


def _left_down() -> bool:
    user32 = ctypes.windll.user32
    button = 0x02 if user32.GetSystemMetrics(23) else 0x01  # swapped mouse buttons
    return bool(user32.GetAsyncKeyState(button) & 0x8000)


def _clicked() -> bool:
    """Whether a mouse button is down or was pressed since the previous call."""
    states = [ctypes.windll.user32.GetAsyncKeyState(button) for button in _BUTTONS]
    return any(state & 0x8001 for state in states)
