"""Switching the language while the program runs, and completeness of the translations."""

import ast
import re
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QLabel, QPushButton

from fileconverter.gui import background, i18n, pages, theme
from fileconverter.gui.job_model import Column
from fileconverter.gui.languages import LANGUAGES
from fileconverter.gui.main_window import MainWindow
from fileconverter.infrastructure.settings import SettingsStore
from fileconverter.services.jobs import JobState


@pytest.fixture(autouse=True)
def english_afterwards():
    yield
    i18n.uninstall()


@pytest.fixture
def window(qtbot, registry, tmp_path):
    win = MainWindow(registry, SettingsStore(tmp_path / "cfg" / "settings.json"))
    qtbot.addWidget(win)
    return win


@pytest.fixture
def png(tmp_path):
    path = tmp_path / "photo.png"
    Image.new("RGB", (8, 8), "red").save(path)
    return path


def choose(qtbot, window, code):
    combo = window.general_page.language
    index = combo.findData(code)
    combo.setCurrentIndex(index)
    with qtbot.waitSignal(window.rebuilt, timeout=3000):
        combo.activated.emit(index)  # what a real selection emits
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def texts(window):
    widgets = window.findChildren(QLabel) + window.findChildren(QPushButton)
    return {widget.text() for widget in widgets}


def test_the_list_offers_every_language_by_its_own_name(window):
    combo = window.general_page.language
    entries = [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]
    assert entries[0][1] == ""
    assert entries[1:] == [(name, code) for code, (name, *_) in LANGUAGES.items()]


def test_language_changes_at_once_and_back(qtbot, window):
    window.show_engines(None, None, "")
    before = texts(window)
    window.show_page("general")
    choose(qtbot, window, "ru")
    assert window.convert_button.text() == "Конвертировать"
    assert window.nav["general"].text() == "Настройки" and window.nav["general"].isChecked()
    assert window.nav["wheel"].text() == "Орбита"
    assert window.general_page.language.currentData() == "ru"
    assert window._model.headerData(Column.FILE, Qt.Orientation.Horizontal) == "Файл"
    choose(qtbot, window, "en")
    assert texts(window) == before  # nothing is left over or duplicated
    assert window.settings.language == "en"


def test_every_visible_text_is_russian(qtbot, window):
    choose(qtbot, window, "ru")
    allowed = re.compile(r"(GitHub|Ctrl|Shift|Tab|Esc|FFmpeg|LibreOffice|Forma .*|PDF|\W*|\d.*)")
    english = {
        text
        for text in texts(window)
        if text and not re.search("[а-яА-Я]", text) and not allowed.fullmatch(text)
    }
    assert {text for text in english if not text.startswith(("Qt / PySide6", "← →"))} == set()


def test_jobs_survive_the_change(qtbot, window, png, monkeypatch):
    window.add_files([png])
    started = window._start_jobs
    monkeypatch.setattr(window, "_start_jobs", lambda: None)
    window.start_conversion()  # queued
    window.output_edit.setText("C:\\somewhere")
    choose(qtbot, window, "ru")
    assert window.model.rowCount() == 1 and window.output_edit.text() == "C:\\somewhere"
    assert window._stack.currentWidget() is window.table
    monkeypatch.undo()
    with qtbot.waitSignal(window.batch_finished, timeout=10_000) as signal:
        started()
    assert signal.args == [1, 0]
    assert window.model.job_at(0).state is JobState.SUCCEEDED
    assert window.clear_button.isEnabled()  # the new buttons are connected
    window.clear_button.click()
    assert window.model.rowCount() == 0


def test_buttons_are_updated_once_after_many_changes(qtbot, window, png, monkeypatch):
    for code in ("ru", "en", "ru", "en"):
        choose(qtbot, window, code)
    calls = []
    real = window._update_buttons
    monkeypatch.setattr(window, "_update_buttons", lambda: (calls.append(1), real()))
    window.add_files([png])
    calls.clear()
    window.model.update_job(window.model.job_at(0).id, note="x")
    assert len(calls) == 1


def test_settings_survive_the_change(qtbot, window):
    window.general_page.originals.buttons["recycle"].click()
    window.preserve_metadata_box.setChecked(True)
    choose(qtbot, window, "ru")
    assert window.general_page.originals.value() == "recycle"
    assert window.preserve_metadata_box.isChecked()
    window.general_page.originals.buttons[""].click()  # the new page is connected
    assert window.settings.originals == ""


def test_engine_state_is_shown_again(qtbot, window):
    window.show_engines("8.1", None, "25.2")
    choose(qtbot, window, "ru")
    assert "8.1" in window.engines_page.ffmpeg_state.text()
    assert "25.2" in window.engines_page.office_state.text()


def test_change_waits_for_a_running_download(qtbot, window, monkeypatch):
    go_on = []

    def install(progress, cancelled):
        while not go_on and not cancelled():
            QCoreApplication.instance().thread().msleep(5)

    monkeypatch.setattr(pages.engines, "install", install)
    window.engines_page.install()
    window.update_settings(language="ru")
    window.change_language()
    assert window.convert_button.text() == "Convert"
    with qtbot.waitSignal(window.rebuilt, timeout=5000):
        go_on.append(1)
    assert window.convert_button.text() == "Конвертировать"


def test_tray_and_shortcuts_follow(qtbot, window, registry, monkeypatch):
    monkeypatch.setattr(background, "autostart_enabled", lambda: False)
    controller = background.BackgroundController(window, registry)
    try:
        monkeypatch.setattr(controller.hotkey, "register", lambda text: True)
        choose(qtbot, window, "ru")
        actions = [action.text() for action in controller._tray_menu.actions() if action.text()]
        assert actions == ["Открыть Forma", "Настройки…", "Выход"]
        assert "Орбиту" in window.shortcuts_page.status.text()
        window.shortcuts_page.mode.buttons["Shift"].click()
        assert controller.hotkey_text == "Shift"  # the new page is connected, once
        assert window.general_page.autostart_box.isEnabled()
    finally:
        controller.close()


@pytest.mark.parametrize(
    ("setting", "system", "expected"),
    [("ru", "en_US", "ru"), ("en", "ru_RU", "en"), ("", "ru_RU", "ru"), ("", "en_US", "en")]
    + [("", "fi_FI", "en"), ("xx", "ru_RU", "en"), ("nonsense", "en_US", "en")]
    + [("", "ja_JP", "ja"), ("", "pt_PT", "pt_BR"), ("", "pt_BR", "pt_BR"), ("", "zh_TW", "zh_CN")]
    + [("de", "ja_JP", "de"), ("", "es_MX", "es"), ("pt_BR", "de_DE", "pt_BR"), ("", "C", "en")],
)
def test_which_language_is_used(monkeypatch, setting, system, expected):
    class Locale:
        @staticmethod
        def system():
            return Locale()

        def name(self):
            return system

    monkeypatch.setattr(i18n, "QLocale", Locale)
    assert i18n.effective(setting) == expected


def test_dialog_buttons_of_qt_are_translated(qapp):
    i18n.install("ru")
    assert QCoreApplication.translate("QPlatformTheme", "Cancel") == "Отмена"
    i18n.install("en")
    assert QCoreApplication.translate("QPlatformTheme", "Cancel") == "Cancel"


# --- completeness -------------------------------------------------------------------

OTHER_LANGUAGES = [code for code in LANGUAGES if code != i18n.DEFAULT]
INTERNAL = {"ValueError", "RuntimeError", "WinApiError", "TypeError", "ImportError", "OSError"}
INTERNAL |= {"AclPolicyError", "ProfileError", "ProfileInUseError", "SandboxError"}
INTERNAL |= {"InvalidTransitionError", "AssertionError", "InstallError"}


def _literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "7" for v in node.values)
    return None


def engine_messages():
    root = Path(i18n.__file__).parents[1]
    for path in root.rglob("*.py"):
        if "gui" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            kind = name == "warn" or re.search("(Error|Timeout)$", name)
            if kind and name not in INTERNAL and (text := _literal(node.args[0])):
                yield text


@pytest.mark.parametrize("code", OTHER_LANGUAGES)
def test_every_message_of_the_engines_is_translated(qapp, code):
    i18n.install(code)
    found = sorted(set(engine_messages()))
    assert len(found) > 80
    assert [text for text in found if i18n.translate_message(text) == text] == []


@pytest.mark.parametrize("code", OTHER_LANGUAGES)
def test_every_text_of_the_interface_is_translated(code):
    from test_radial_menu import _gui_texts

    wanted = {text for text in _gui_texts() if isinstance(text, str)}
    assert sorted(wanted - set(LANGUAGES[code][1])) == []


@pytest.mark.parametrize("code", OTHER_LANGUAGES)
def test_every_language_is_complete_and_has_nothing_obsolete(code):
    _, reference, reference_messages = LANGUAGES["ru"]
    _, translated, messages = LANGUAGES[code]
    assert set(translated) == set(reference)
    assert [pattern for pattern, _ in messages] == [pattern for pattern, _ in reference_messages]
    for source, text in translated.items():
        assert text.strip(), source
        assert sorted(re.findall(r"{\d}", source)) == sorted(re.findall(r"{\d}", text)), source
    for pattern, text in messages:
        groups = re.compile(pattern).groups
        assert all(int(number) < groups for number in re.findall(r"{(\d)}", text)), pattern


@pytest.mark.parametrize("code", OTHER_LANGUAGES)
def test_every_option_and_note_is_translated(registry, code):
    texts_of_routes = set()
    for fmt in registry.formats():
        for target in registry.targets_for(fmt.id):
            route, _ = registry.find_route(fmt.id, target.id)
            texts_of_routes.update(route.notes)
            for option in route.options:
                texts_of_routes.update({option.label, getattr(option, "help", "")} - {""})
    assert sorted(texts_of_routes - set(LANGUAGES[code][1])) == []


@pytest.mark.parametrize("code", list(LANGUAGES))
def test_no_text_is_cut_off(qtbot, window, code):
    """Buttons are at least as wide as their text, also in languages with long words."""
    choose(qtbot, window, code)
    window.resize(1180, 720)
    window.show()
    for name in window.nav:
        window.show_page(name)
        QCoreApplication.processEvents()
        for button in window.pages.currentWidget().findChildren(QPushButton):
            if button.isVisible() and button.text():
                needed = button.fontMetrics().horizontalAdvance(button.text())
                assert button.width() >= needed, (name, button.text())
        assert window.pages.currentWidget().minimumSizeHint().width() <= 968, name


def test_changing_through_all_languages(qtbot, window):
    for code, (_, translated, _) in LANGUAGES.items():
        choose(qtbot, window, code)
        assert window.convert_button.text() == translated.get("Convert", "Convert")
        assert i18n.translate_message("'a' is empty.") != "'a' is empty." or code == "en"


@pytest.mark.parametrize(
    ("code", "first"),
    [("zh_CN", "Microsoft YaHei UI"), ("ja", "Yu Gothic UI"), ("ko", "Malgun Gothic")],
)
def test_the_font_of_the_language_comes_first(qtbot, window, code, first):
    applied = []
    window.theme_chosen.connect(lambda *args: applied.append(theme._style()))
    choose(qtbot, window, code)
    assert theme.FAMILIES[:2] == ["Segoe UI", first] and len(set(theme.FAMILIES)) == 4
    assert f'"Segoe UI", "{first}"' in applied[-1]
    assert theme.font(10).families() == theme.FAMILIES
