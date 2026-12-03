"""What the Microsoft Store version needs: the key can be switched off, the first start
explains it, and the packaged program starts with Windows through its startup task."""

import sys
import types

import pytest
from PySide6.QtWidgets import QMessageBox

from fileconverter.gui import background, hotkey
from fileconverter.gui.main_window import MainWindow
from fileconverter.infrastructure.settings import Settings, SettingsStore


@pytest.fixture
def store(tmp_path):
    return SettingsStore(tmp_path / "cfg" / "settings.json")


@pytest.fixture
def window(qtbot, registry, store):
    win = MainWindow(registry, store)
    qtbot.addWidget(win)
    return win


@pytest.fixture
def controller(monkeypatch, window, registry):
    monkeypatch.setattr(background, "autostart_enabled", lambda: False)
    monkeypatch.setattr(hotkey.GlobalHotkey, "register", lambda self, text: True)
    made = background.BackgroundController(window, registry)
    yield made
    made.close()


# --- the key can be switched off ------------------------------------------------------


def test_off_is_a_choice_that_listens_to_nothing(qtbot):
    assert hotkey.is_usable(hotkey.OFF)
    assert hotkey.initial_hotkey(hotkey.OFF, "") == hotkey.OFF
    started = []
    key = hotkey.GlobalHotkey(lambda: None)
    key._tap.start = lambda text: started.append(text) or True
    try:
        assert key.register(hotkey.OFF)
        assert started == [] and not key._registered
    finally:
        key.unregister()


def test_switching_the_key_off_and_on(controller, window, store):
    page = window.shortcuts_page
    page.mode.buttons[hotkey.OFF].click()
    assert controller.hotkey_text == hotkey.OFF and store.load().trigger == hotkey.OFF
    assert "does not listen" in page.status.text()
    assert not page.tap_hint.isVisibleTo(page) and not page.keys_row.isVisibleTo(page)
    assert controller.tray.toolTip() == "Forma – Orbit is off"
    assert window.drop_zone._hotkey == ""  # no "press Ctrl" on the empty list
    page.mode.buttons["Ctrl"].click()
    assert controller.hotkey_text == "Ctrl" and store.load().trigger == "Ctrl"
    assert page.status.text() == "Ctrl opens Orbit."


def test_off_is_kept_after_a_restart(monkeypatch, qtbot, registry, store):
    store.save(Settings(trigger=hotkey.OFF))
    window = MainWindow(registry, store)
    qtbot.addWidget(window)
    monkeypatch.setattr(background, "autostart_enabled", lambda: False)
    registered = []
    monkeypatch.setattr(
        hotkey.GlobalHotkey, "register", lambda self, text: registered.append(text) or True
    )
    made = background.BackgroundController(window, registry)
    try:
        assert registered == [hotkey.OFF]
        assert window.shortcuts_page.mode.value() == hotkey.OFF
    finally:
        made.close()


# --- the first start explains the key ------------------------------------------------


def test_the_first_start_explains_the_key_once(controller, window, store, qtbot):
    assert not window.settings.intro_seen
    box = controller.show_intro()
    assert isinstance(box, QMessageBox) and box.isVisible() and window.isVisible()
    assert "Ctrl" in box.text() and "does not record" in box.informativeText()
    assert store.load().intro_seen
    change = next(b for b in box.buttons() if b.text() == "Change or turn off")
    change.click()
    assert window.nav["shortcuts"].isChecked()


def test_got_it_only_closes(controller, window):
    box = controller.show_intro()
    window.show_page("general")
    next(b for b in box.buttons() if b.text() == "Got it").click()
    assert window.nav["general"].isChecked() and not box.isVisible()


def test_nothing_to_explain_when_the_key_is_off(controller, window, store):
    controller.set_hotkey(hotkey.OFF)
    assert controller.show_intro() is None
    assert store.load().intro_seen and not window.isVisible()


def test_the_intro_is_translated(qtbot, controller, window):
    from fileconverter.gui import i18n

    try:
        i18n.install("ru")
        box = controller.show_intro()
        assert box.text() == "Ctrl открывает Орбиту."
        assert "не записывает" in box.informativeText()
    finally:
        i18n.uninstall()


# --- autostart: Run key for the installed program, startup task in the package --------


class FakeTask:
    def __init__(self, state, after_request=None):
        self.state = state
        self._after_request = after_request
        self.disabled = False

    def disable(self):
        self.disabled = True

    def request_enable_async(self):
        async def answer():
            return self._after_request

        return answer()


@pytest.fixture
def winrt_states(monkeypatch):
    """The real enumeration of Windows, without a package identity."""
    from winrt.windows.applicationmodel import StartupTaskState

    return StartupTaskState


def test_unpackaged_program_is_not_packaged():
    assert background.is_packaged() is False  # the tests run from a plain Python


def test_packaged_autostart_uses_the_startup_task(monkeypatch, winrt_states):
    task = FakeTask(winrt_states.DISABLED, after_request=winrt_states.ENABLED)
    monkeypatch.setattr(background, "is_packaged", lambda: True)
    monkeypatch.setattr(background, "_startup_task", lambda: task)
    import winreg

    monkeypatch.setattr(winreg, "CreateKey", lambda *a: pytest.fail("Run key used"))
    assert background.autostart_enabled() is False
    background.set_autostart(True)
    task.state = winrt_states.ENABLED
    assert background.autostart_enabled() is True
    background.set_autostart(False)
    assert task.disabled


def test_startup_task_switched_off_by_the_user(monkeypatch, winrt_states):
    task = FakeTask(winrt_states.DISABLED_BY_USER, after_request=winrt_states.DISABLED_BY_USER)
    monkeypatch.setattr(background, "is_packaged", lambda: True)
    monkeypatch.setattr(background, "_startup_task", lambda: task)
    with pytest.raises(background.AutostartBlocked):
        background.set_autostart(True)


def test_the_user_is_told_where_to_switch_it_on(monkeypatch, controller, window):
    def blocked(enabled):
        raise background.AutostartBlocked("startup task: DISABLED_BY_USER")

    notes = []
    monkeypatch.setattr(background, "set_autostart", blocked)
    monkeypatch.setattr(controller, "_notify", notes.append)
    window.general_page.autostart_box.setChecked(True)
    controller._set_autostart(True)
    assert "Startup" in notes[0]
    assert not window.general_page.autostart_box.isChecked()


def test_unreadable_startup_task_means_off(monkeypatch):
    def broken():
        raise OSError("Element not found.")

    monkeypatch.setattr(background, "is_packaged", lambda: True)
    monkeypatch.setattr(background, "_startup_task", broken)
    assert background.autostart_enabled() is False


@pytest.mark.parametrize(
    ("packaged", "argv", "kind", "expected"),
    [
        (False, ["Forma.exe", "--background"], None, True),
        (False, ["Forma.exe"], None, False),
        (True, ["Forma.exe"], 1020, True),  # ActivationKind.StartupTask
        (True, ["Forma.exe"], 0, False),  # ActivationKind.Launch: from the Start menu
    ],
)
def test_started_by_windows(monkeypatch, packaged, argv, kind, expected):
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(background, "is_packaged", lambda: packaged)
    fake = types.SimpleNamespace(get_activated_event_args=lambda: types.SimpleNamespace(kind=kind))
    import winrt.windows.applicationmodel as model

    monkeypatch.setattr(model, "AppInstance", fake)
    assert background.started_by_windows() is expected


def test_the_package_keeps_its_data_in_its_own_folder(monkeypatch, tmp_path):
    from fileconverter.infrastructure import paths

    environ = {"LOCALAPPDATA": str(tmp_path / "Local"), "APPDATA": str(tmp_path / "Roaming")}
    assert paths.package_family() is None  # the tests do not run from a package
    assert paths.data_dir("win32", environ) == tmp_path / "Local" / "FileConverter"
    monkeypatch.setattr(paths, "package_family", lambda: "0nivip.Forma_abc")
    cache = tmp_path / "Local" / "Packages" / "0nivip.Forma_abc" / "LocalCache"
    assert paths.settings_dir("win32", environ) == cache / "Roaming" / "FileConverter"
    assert paths.log_dir("win32", environ) == cache / "Local" / "FileConverter" / "logs"
    assert paths.data_dir("win32", environ) == cache / "Local" / "FileConverter"
    assert background.is_packaged()


def test_the_startup_task_id_matches_the_manifest():
    from pathlib import Path

    manifest = Path(__file__).parents[1] / "packaging" / "msix" / "AppxManifest.xml"
    assert f'TaskId="{background.STARTUP_TASK}"' in manifest.read_text(encoding="utf-8")
