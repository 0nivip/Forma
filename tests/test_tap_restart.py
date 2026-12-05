"""The key keeps working when Windows does not report a switch away from Forma's own window
(seen after a quick restart: the new main window was in front, then File Explorer, and the
key stayed deaf)."""

import logging
import os

import pytest
from PySide6.QtGui import QWindow

from fileconverter.gui import tap

OWN, EXPLORER, OTHER = 1, 2, 3


@pytest.fixture
def trigger(qapp, monkeypatch):
    made = tap.TapTrigger(lambda: None)
    made._detector = tap.TapDetector(tap.TAP_KEYS["Ctrl"])
    made._window = QWindow()  # what start() makes on Windows
    made._window.create()
    made._watch.setInterval(20)
    if os.name == "nt":  # the tests have no real windows: Raw Input itself is not used
        import ctypes

        monkeypatch.setattr(
            ctypes.windll.user32, "RegisterRawInputDevices", lambda *args: 1, raising=False
        )
    front = {"hwnd": OWN}
    monkeypatch.setattr(tap.explorer, "foreground_window", lambda: front["hwnd"])
    monkeypatch.setattr(tap.explorer, "is_explorer", lambda hwnd: hwnd == EXPLORER)
    monkeypatch.setattr(tap, "_is_own", lambda hwnd: hwnd == OWN)
    made.front = front
    yield made
    made.stop()


@pytest.mark.skipif(os.name != "nt", reason="Raw Input is Windows only")
def test_a_missed_switch_from_forma_to_explorer_is_noticed(qtbot, trigger):
    trigger._listen_if_explorer()
    assert not trigger._listening and trigger._watch.isActive()
    trigger.front["hwnd"] = EXPLORER  # Windows sends no event
    qtbot.waitUntil(lambda: trigger._listening, timeout=2000)
    assert not trigger._watch.isActive()  # nothing is looked at while Explorer is in front


@pytest.mark.skipif(os.name != "nt", reason="Raw Input is Windows only")
def test_nothing_is_watched_while_another_program_is_in_front(trigger):
    trigger.front["hwnd"] = OTHER
    trigger._listen_if_explorer()
    assert not trigger._listening and not trigger._watch.isActive()


@pytest.mark.skipif(os.name != "nt", reason="Raw Input is Windows only")
def test_stopping_ends_the_watch(trigger):
    trigger._listen_if_explorer()
    assert trigger._watch.isActive()
    trigger.stop()
    assert not trigger._watch.isActive() and not trigger._listening


def test_an_error_in_the_event_is_logged_not_lost(trigger, monkeypatch, caplog):
    def broken(hwnd):
        raise RuntimeError("boom")

    monkeypatch.setattr(trigger, "_foreground_changed", broken)
    with caplog.at_level(logging.ERROR, logger=tap.__name__):
        trigger._on_event(EXPLORER)  # must not raise into ctypes
    assert "foreground window failed" in caplog.text


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_own_windows_are_recognised():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.CreateWindowExW.argtypes += [wintypes.DWORD] + [ctypes.c_int] * 4
    user32.CreateWindowExW.argtypes += [wintypes.HWND, wintypes.HMENU]
    user32.CreateWindowExW.argtypes += [wintypes.HINSTANCE, wintypes.LPVOID]
    hwnd = user32.CreateWindowExW(0, "STATIC", "test", 0, 0, 0, 10, 10, None, None, None, None)
    try:
        assert hwnd and tap._is_own(hwnd)
    finally:
        user32.DestroyWindow(wintypes.HWND(hwnd))
    assert not tap._is_own(0)
    user32.GetShellWindow.restype = wintypes.HWND
    assert not tap._is_own(user32.GetShellWindow())  # the desktop belongs to Explorer
