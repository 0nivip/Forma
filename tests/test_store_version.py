"""What the Microsoft Store version needs: the key can be switched off, the first start
explains it, and the packaged program starts with Windows through its startup task."""

import sys
import types

import pytest
from PySide6.QtWidgets import QLabel, QWidget

from fileconverter.gui import background, hotkey, i18n, theme
from fileconverter.gui.languages import LANGUAGES
from fileconverter.gui.main_window import MainWindow
from fileconverter.gui.welcome import OrbitPicture, Step, WelcomeDialog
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


def body_text(dialog):
    step = dialog.steps[dialog.pages.currentIndex()]
    return " ".join(label.text() for label in step.findChildren(QLabel))


def test_the_first_start_explains_the_key_once(controller, window, store, qtbot):
    assert not window.settings.intro_seen
    dialog = controller.show_intro()
    assert isinstance(dialog, WelcomeDialog) and dialog.isVisible() and window.isVisible()
    assert dialog.title.text() == "Ctrl opens Orbit."
    assert "does not record" in body_text(dialog)
    assert store.load().intro_seen
    assert dialog.next_button.text() == "Got it" and not dialog.back_button.isVisible()
    dialog.steps[0].change_button.click()
    assert window.nav["shortcuts"].isChecked() and not dialog.isVisible()


def test_got_it_only_closes(controller, window):
    dialog = controller.show_intro()
    window.show_page("general")
    dialog.next_button.click()
    assert window.nav["general"].isChecked() and not dialog.isVisible()


def test_nothing_to_explain_when_the_key_is_off(controller, window, store):
    controller.set_hotkey(hotkey.OFF)
    assert controller.show_intro() is None
    assert store.load().intro_seen and not window.isVisible()


@pytest.mark.parametrize("code", list(LANGUAGES))
def test_the_intro_is_in_the_language_of_the_user(qtbot, controller, window, code):
    try:
        i18n.install(code)
        texts = LANGUAGES[code][1]
        dialog = controller.show_intro()
        assert dialog.title.text() == texts.get("{0} opens Orbit.", "{0} opens Orbit.").format(
            "Ctrl"
        )
        intro = next(s for s in LANGUAGES["ru"][1] if s.startswith("Select files in File Ex"))
        assert body_text(dialog) == texts.get(intro, intro).format("Ctrl")
        assert dialog.next_button.text() == texts.get("Got it", "Got it")
        change = texts.get("Change or turn off", "Change or turn off")
        assert dialog.steps[0].change_button.text() == change
    finally:
        i18n.uninstall()


def brightness(widget) -> float:
    image = widget.grab().toImage()
    colors = [
        image.pixelColor(x, y)
        for x in range(0, image.width(), 7)
        for y in range(0, image.height(), 7)
    ]
    return sum(color.lightnessF() for color in colors) / len(colors)


def test_the_intro_follows_the_theme(qapp, controller):
    before = qapp.styleSheet(), qapp.palette(), qapp.style().name()
    try:
        theme.apply(qapp, "black", "red")
        dark = controller.show_intro()
        dark_value = brightness(dark.findChild(QWidget, "panel"))
        dark_picture = brightness(dark.findChild(OrbitPicture))
        theme.apply(qapp, "light", "red")
        light = controller.show_intro()
        assert brightness(light.findChild(QWidget, "panel")) > dark_value + 0.4
        # The picture reads the colours when it is painted: light hub in the light theme.
        assert brightness(light.findChild(OrbitPicture)) > dark_picture + 0.2
    finally:  # the other tests run without the style sheet
        theme.choose(theme.DEFAULT_BASE, theme.DEFAULT_ACCENT)
        qapp.setStyleSheet(before[0])
        qapp.setPalette(before[1])
        qapp.setStyle(before[2])


def test_a_later_step_gets_back_and_next(qtbot, window):
    first, second = Step("First"), Step("Second")
    dialog = WelcomeDialog(window, [first, second])
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.title.text() == "First" and dialog.next_button.text() == "Next"
    assert not dialog.back_button.isVisible()
    dialog.next_button.click()
    assert dialog.title.text() == "Second" and dialog.next_button.text() == "Got it"
    assert dialog.back_button.isVisible()
    dialog.back_button.click()
    assert dialog.title.text() == "First"
    dialog.next_button.click()
    dialog.next_button.click()
    assert dialog.result() == WelcomeDialog.DialogCode.Accepted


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


# --- no Office files in the Microsoft Store version -----------------------------------


def test_the_package_never_uses_libreoffice(monkeypatch):
    from fileconverter.infrastructure import libreoffice, paths

    installed = libreoffice.LibreOffice(paths.Path("C:/LibreOffice/program"), "26.8.3.1")
    monkeypatch.setattr(libreoffice, "installed_libreoffice", lambda: installed)
    assert libreoffice.find_libreoffice() is installed
    monkeypatch.setattr(paths, "package_family", lambda: "0nivip.Forma_abc")
    assert not libreoffice.office_possible()
    assert libreoffice.find_libreoffice() is None


def test_the_engines_page_of_the_package_points_to_github(monkeypatch, qtbot, registry, store):
    from fileconverter.gui import pages
    from fileconverter.infrastructure import paths

    monkeypatch.setattr(paths, "package_family", lambda: "0nivip.Forma_abc")
    window = MainWindow(registry, store)
    qtbot.addWidget(window)
    page = window.engines_page
    page.show_state("8.1", None, "26.8.3.1")  # LibreOffice is installed, but not used
    assert page.office_state.text() == "Not in the Microsoft Store version"
    texts = {button.text() for button in page.findChildren(pages.QPushButton)}
    assert "Version from GitHub" in texts and not {"Website", "Check again"} & texts
    assert "Microsoft Store app" in " ".join(label.text() for label in page.findChildren(QLabel))
    opened = []
    monkeypatch.setattr(
        pages.QDesktopServices, "openUrl", lambda url: opened.append(url.toString())
    )
    page.github_button.click()
    assert opened == ["https://github.com/0nivip/Forma/releases/latest"]


def test_the_engines_page_of_the_installed_program_is_unchanged(qtbot, registry, store):
    window = MainWindow(registry, store)
    qtbot.addWidget(window)
    page = window.engines_page
    page.show_state("8.1", "26.8.3.1", "26.8.3.1")
    assert page.office_state.text() == "Ready: 26.8.3.1"
    assert page.github_button.parent() is None or not page.github_button.isVisibleTo(page)


@pytest.mark.parametrize("base", ["black", "light"])
def test_the_shadow_of_the_intro_fades_out_inside_the_window(qapp, controller, base):
    """A shadow cut off by the window shows as a grey frame on light backgrounds."""
    before = qapp.styleSheet(), qapp.palette(), qapp.style().name()
    try:
        theme.apply(qapp, base, "red")
        image = controller.show_intro().grab().toImage()
        width, height = image.width(), image.height()
        edge = [(x, y) for x in range(width) for y in (0, height - 1)]
        edge += [(x, y) for y in range(height) for x in (0, width - 1)]
        assert max(image.pixelColor(x, y).alpha() for x, y in edge) == 0
    finally:
        theme.choose(theme.DEFAULT_BASE, theme.DEFAULT_ACCENT)
        qapp.setStyleSheet(before[0])
        qapp.setPalette(before[1])
        qapp.setStyle(before[2])
