"""What opens the wheel: one key (see tap.py) or a system-wide hotkey via RegisterHotKey.

Windows wakes the program only for this one combination: there is no keyboard hook, no
polling, and no other key press is ever seen.
"""

import ctypes
import logging
import os
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, Qt
from PySide6.QtGui import QKeySequence

from fileconverter.gui.tap import TAP_KEYS, TapTrigger

logger = logging.getLogger(__name__)

# One key while Explorer is in front (see tap.py). Ctrl rather than Shift: in Explorer,
# dragging with Shift moves files, and five taps of Shift open the Sticky Keys dialog.
DEFAULT_HOTKEY = "Ctrl"
OLD_DEFAULT = "Ctrl+Alt+Space"
OFF = "off"  # no key opens Orbit; the window and the tray still work
_WM_HOTKEY = 0x0312
_HOTKEY_ID = 0x464D
_MOD_NOREPEAT = 0x4000
_MODIFIERS = {
    Qt.KeyboardModifier.AltModifier: 0x1,
    Qt.KeyboardModifier.ControlModifier: 0x2,
    Qt.KeyboardModifier.ShiftModifier: 0x4,
    Qt.KeyboardModifier.MetaModifier: 0x8,
}


def parse_hotkey(text: str) -> tuple[int, int] | None:
    """(Windows modifiers, virtual key), or None if the text is not a usable hotkey.

    A modifier other than Shift is required, because a plain letter would be taken away
    from every other program. Only F1-F11 may be used alone (F12 is reserved by Windows).
    """
    sequence = QKeySequence(text, QKeySequence.SequenceFormat.PortableText)
    if sequence.count() != 1:
        return None
    combination = sequence[0]
    key = combination.key().value
    modifiers = sum(
        bit for flag, bit in _MODIFIERS.items() if combination.keyboardModifiers() & flag
    )
    f_number = key - Qt.Key.Key_F1.value + 1
    if not modifiers & ~0x4 and not 1 <= f_number <= 11:
        return None
    if f_number == 12:
        return None
    if key == Qt.Key.Key_Space.value or ord("0") <= key <= ord("9") or ord("A") <= key <= ord("Z"):
        return modifiers, key
    if Qt.Key.Key_F1.value <= key <= Qt.Key.Key_F24.value:
        return modifiers, 0x70 + key - Qt.Key.Key_F1.value
    return None


def is_usable(text: str) -> bool:
    return text == OFF or text in TAP_KEYS or parse_hotkey(text) is not None


def initial_hotkey(trigger: str, old: str) -> str:
    """The stored choice. The former default was not chosen by anyone."""
    if is_usable(trigger):
        return trigger
    return old if old != OLD_DEFAULT and is_usable(old) else DEFAULT_HOTKEY


class GlobalHotkey(QAbstractNativeEventFilter):
    def __init__(self, callback: Callable[[], None]) -> None:
        super().__init__()
        self._callback = callback
        self._registered = False
        self._tap = TapTrigger(callback)
        QCoreApplication.instance().installNativeEventFilter(self)

    def register(self, text: str) -> bool:
        """Replace the current hotkey; False if it is invalid or used by another program."""
        self.unregister()
        if text == OFF:
            return True  # nothing is listened to
        if text in TAP_KEYS:
            return self._tap.start(text)
        parsed = parse_hotkey(text)
        if parsed is None or os.name != "nt":
            return False
        modifiers, key = parsed
        self._registered = bool(
            ctypes.windll.user32.RegisterHotKey(None, _HOTKEY_ID, modifiers | _MOD_NOREPEAT, key)
        )
        if not self._registered:
            logger.warning("Hotkey %s is already used by another program", text)
        return self._registered

    def unregister(self) -> None:
        self._tap.stop()
        if self._registered:
            ctypes.windll.user32.UnregisterHotKey(None, _HOTKEY_ID)
            self._registered = False

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == _WM_HOTKEY and msg.wParam == _HOTKEY_ID:
                self._callback()
                return True, 0
        return False, 0
