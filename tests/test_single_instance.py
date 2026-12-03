"""One Forma per user: also when it is started several times at the same moment, and a
second start brings the window of the first to the front."""

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from fileconverter.gui import background
from fileconverter.gui.background import SingleInstance

SRC = Path(__file__).parents[1] / "src"
STARTER = r"""
import sys, time
sys.path.insert(0, sys.argv[3])
from PySide6.QtCore import QCoreApplication
from fileconverter.gui.background import SingleInstance

app = QCoreApplication([])
instance = SingleInstance(sys.argv[1])
woken = []
instance.activated.connect(lambda: woken.append(1))
start = float(sys.argv[2])
while time.time() < start:  # all of them start at the same moment
    pass
if instance.acquire():
    end = time.time() + 4
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    print("first", len(woken), flush=True)
else:
    print("second", flush=True)
instance.close()
"""


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_starts_at_the_same_moment_leave_one_program(tmp_path):
    script = tmp_path / "start.py"
    script.write_text(STARTER, encoding="utf-8")
    for _ in range(2):
        name = f"forma-test-{uuid.uuid4().hex}"
        start = time.time() + 2.5  # time for the interpreters to load
        processes = [
            subprocess.Popen(
                [sys.executable, str(script), name, str(start), str(SRC)],
                stdout=subprocess.PIPE,
                text=True,
            )
            for _ in range(3)
        ]
        answers = sorted(process.communicate(timeout=60)[0].strip() for process in processes)
        # Exactly one program stays, and both others reached it.
        assert answers == ["first 2", "second", "second"]


def test_a_second_start_waits_for_a_first_that_is_still_starting(qtbot, monkeypatch):
    """The first holds the mutex but does not listen yet: the second does not take over,
    it waits and then wakes the first."""
    name = f"forma-test-{uuid.uuid4().hex}"
    first, second = SingleInstance(name), SingleInstance(name)
    first._mutex, existed = background._create_mutex(name)
    assert not existed
    calls = []

    def sleep(seconds):
        calls.append(seconds)
        if len(calls) == 3:  # the first is ready now
            first._server.listen(name)

    monkeypatch.setattr(background.time, "sleep", sleep)
    with qtbot.waitSignal(first.activated):
        assert not second.acquire()
    assert len(calls) == 3
    first.close()


def test_a_second_start_passes_on_the_right_to_the_foreground(qtbot, monkeypatch):
    allowed = []
    monkeypatch.setattr(background, "allow_foreground", lambda: allowed.append(1))
    name = f"forma-test-{uuid.uuid4().hex}"
    first, second = SingleInstance(name), SingleInstance(name)
    assert first.acquire()
    assert allowed == []
    with qtbot.waitSignal(first.activated):
        assert not second.acquire()
    assert allowed == [1]
    first.close()


def test_no_answer_does_not_hang(monkeypatch):
    name = f"forma-test-{uuid.uuid4().hex}"
    holder = SingleInstance(name)
    holder._mutex, _ = background._create_mutex(name)  # never listens
    monkeypatch.setattr(background, "WAKE_TIMEOUT_S", 0.3)
    began = time.monotonic()
    assert not SingleInstance(name).acquire()
    assert time.monotonic() - began < 3
    holder.close()


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_showing_the_window_asks_windows_for_the_foreground(qtbot, monkeypatch, registry, tmp_path):
    from fileconverter.gui import hotkey
    from fileconverter.gui.main_window import MainWindow
    from fileconverter.infrastructure.settings import SettingsStore

    window = MainWindow(registry, SettingsStore(tmp_path / "settings.json"))
    qtbot.addWidget(window)
    monkeypatch.setattr(background, "autostart_enabled", lambda: False)
    monkeypatch.setattr(hotkey.GlobalHotkey, "register", lambda self, text: True)
    controller = background.BackgroundController(window, registry)
    asked = []

    class User32:
        def __getattr__(self, name):
            return getattr(real, name)

        def SetForegroundWindow(self, hwnd):  # noqa: N802
            asked.append(hwnd.value)
            return 1

    import ctypes

    real = ctypes.windll.user32
    monkeypatch.setattr(ctypes.windll, "user32", User32())
    try:
        controller.show_window()
        assert window.isVisible() and asked == [int(window.winId())]
    finally:
        monkeypatch.undo()
        controller.close()
