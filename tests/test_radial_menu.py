import math
import os
import uuid
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDropEvent

from fileconverter.gui import background, i18n, icons, theme
from fileconverter.gui.background import BackgroundController, SingleInstance, common_targets
from fileconverter.gui.hotkey import parse_hotkey
from fileconverter.gui.main_window import MainWindow
from fileconverter.gui.radial_menu import INNER, OUTER, PAGE_SIZE, RadialMenu, segment_at
from fileconverter.infrastructure import explorer
from fileconverter.infrastructure.settings import SettingsStore
from fileconverter.services.jobs import JobState

RADIUS = (INNER + OUTER) / 2


@pytest.fixture
def png(tmp_path) -> Path:
    path = tmp_path / "photo.png"
    Image.new("RGB", (8, 8), "red").save(path)
    return path


@pytest.fixture
def window(qtbot, registry, tmp_path):
    window = MainWindow(registry, SettingsStore(tmp_path / "cfg" / "settings.json"))
    qtbot.addWidget(window)
    return window


@pytest.fixture
def menu(qtbot, registry):
    menu = RadialMenu()
    qtbot.addWidget(menu)
    return menu


@pytest.fixture
def controller(window, registry):
    controller = BackgroundController(window, registry)
    yield controller
    controller.close()


def point(menu, index, count):
    angle = math.radians(index * 360 / count)
    center = menu.rect().center()
    return QPoint(
        round(center.x() + math.sin(angle) * RADIUS), round(center.y() - math.cos(angle) * RADIUS)
    )


@pytest.mark.parametrize("count", range(1, PAGE_SIZE + 1))
def test_every_segment_is_found_at_its_middle(count):
    for index in range(count):
        angle = math.radians(index * 360 / count)
        assert segment_at(math.sin(angle) * RADIUS, -math.cos(angle) * RADIUS, count) == index


def test_no_segment_in_the_hole_outside_or_without_targets():
    assert segment_at(0, 0, 4) == -1
    assert segment_at(0, OUTER * 1.2, 4) == -1
    assert segment_at(0, RADIUS, 0) == -1


@pytest.mark.parametrize(
    "text", ["Ctrl+Alt+Space", "Ctrl+Alt+F", "Meta+F9", "Ctrl+1", "F8"] + ["Shift+F2"]
)
def test_usable_hotkeys(text):
    assert parse_hotkey(text) is not None


@pytest.mark.parametrize(
    "text", ["", "F", "Shift+A", "Ctrl", "Ctrl+A, Ctrl+B", "Ctrl+Ö", "F12"] + ["junk", "F13"]
)
def test_unusable_hotkeys(text):
    assert parse_hotkey(text) is None


def test_hotkey_virtual_key_codes():
    assert parse_hotkey("Ctrl+Alt+Space") == (0x3, 0x20)
    assert parse_hotkey("Ctrl+F5") == (0x2, 0x74)


def test_click_emits_target_and_hides(qtbot, registry, menu):
    targets = registry.targets_for("png")[:4]
    menu.open_at(QPoint(400, 400), targets, "1 file")
    with qtbot.waitSignal(menu.chosen) as signal:
        qtbot.mouseClick(menu, Qt.MouseButton.LeftButton, pos=point(menu, 2, 4))
    assert signal.args == [targets[2].id, []]
    assert not menu.isVisible()


def test_keyboard_choice_and_escape(qtbot, registry, menu):
    targets = registry.targets_for("png")[:3]
    menu.open_at(QPoint(400, 400), targets, "")
    qtbot.keyClick(menu, Qt.Key.Key_Right)
    with qtbot.waitSignal(menu.chosen) as signal:
        qtbot.keyClick(menu, Qt.Key.Key_Return)
    assert signal.args[0] == targets[0].id
    menu.open_at(QPoint(400, 400), targets, "")
    qtbot.keyClick(menu, Qt.Key.Key_Escape)
    assert not menu.isVisible()


def test_pages_show_every_target_once(qtbot, registry, menu):
    targets = list(registry.formats())
    menu.open_at(QPoint(400, 400), targets, "")
    seen = []
    for _ in range(menu.page_count()):
        seen += menu.visible_targets()
        qtbot.keyClick(menu, Qt.Key.Key_Tab)
    assert seen == targets
    assert len(targets) > PAGE_SIZE  # otherwise this test proves nothing


def test_menu_stays_on_screen(menu, registry):
    menu.open_at(QPoint(-5000, -5000), registry.targets_for("png"), "")
    assert menu.screen().availableGeometry().contains(menu.geometry())


def test_drop_is_always_a_copy(menu, registry, png):
    targets = registry.targets_for("png")[:4]
    menu.open_at(QPoint(400, 400), targets, "")
    received = []
    menu.chosen.connect(lambda *args: received.append(args))
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(png))])
    event = QDropEvent(
        QPointF(point(menu, 1, 4)),
        Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    event.setDropAction(Qt.DropAction.MoveAction)
    menu.dropEvent(event)
    assert event.dropAction() is Qt.DropAction.CopyAction
    assert received == [(targets[1].id, [png])]


def test_usual_targets_come_before_rare_ones(registry, png):
    ids = [fmt.id for fmt in common_targets(registry, [png])[1]]
    assert ids[:8] == ["jpeg", "webp", "avif", "gif", "bmp", "tiff", "ico", "pdf"]


def test_common_targets_skips_unsupported_files(registry, png, tmp_path):
    junk = tmp_path / "x.bin"
    junk.write_bytes(b"\0" * 10)
    files, targets = common_targets(registry, [png, junk, tmp_path / "missing.png"])
    assert files == [png]
    assert "jpeg" in {fmt.id for fmt in targets}
    assert common_targets(registry, [junk]) == ([], [])


def test_convert_now_leaves_waiting_files_alone(qtbot, window, png, tmp_path):
    other = tmp_path / "other.png"
    Image.new("RGB", (4, 4)).save(other)
    window.add_files([other])
    with qtbot.waitSignal(window.batch_finished, timeout=10_000) as signal:
        assert window.convert_now([png, png], "jpeg") == (1, 0)
    assert signal.args == [1, 0]
    assert (tmp_path / "photo.jpg").is_file()
    assert png.is_file()
    assert window.model.job_at(0).state is JobState.READY


def test_convert_now_rejects_an_impossible_target(window, tmp_path):
    junk = tmp_path / "x.bin"
    junk.write_bytes(b"\0" * 10)
    assert window.convert_now([junk], "jpeg") == (0, 1)
    assert window.model.rowCount() == 0


def test_hotkey_to_converted_file(qtbot, monkeypatch, window, controller, png):
    monkeypatch.setattr(explorer, "selected_files", lambda hwnd: [png])
    controller.open_menu()
    qtbot.waitUntil(controller.menu.isVisible)
    target = next(t for t in controller.menu.visible_targets() if t.id != "png")
    with qtbot.waitSignal(window.batch_finished, timeout=10_000) as signal:
        controller.menu.chosen.emit(target.id, [])
    assert signal.args == [1, 0]


@pytest.mark.parametrize("key", ["Ctrl", "Shift"])
def test_tapping_a_key_without_a_selection_opens_nothing(qtbot, monkeypatch, controller, key):
    controller.hotkey_text = key
    monkeypatch.setattr(explorer, "selected_files", lambda hwnd: [])
    controller.open_menu()
    qtbot.waitUntil(lambda: controller._task is None)
    assert not controller.menu.isVisible()


def test_failing_explorer_still_opens_an_empty_menu(qtbot, monkeypatch, controller):
    controller.hotkey_text = "Ctrl+Alt+Space"

    def fail(hwnd):
        raise RuntimeError("explorer crashed")

    monkeypatch.setattr(explorer, "selected_files", fail)
    controller.open_menu()
    qtbot.waitUntil(controller.menu.isVisible)
    assert controller.menu.visible_targets() == []


def test_close_hides_and_quit_closes(qtbot, window):
    window.keep_in_background = True
    window.show()
    event = QCloseEvent()
    window.closeEvent(event)
    assert not event.isAccepted() and not window.isVisible()
    window.show()
    with qtbot.waitSignal(window.closed):
        window.quit_application()


def test_failed_hotkey_change_restores_the_old_one(monkeypatch, window, controller):
    asked = []
    monkeypatch.setattr(
        controller.hotkey, "register", lambda text: asked.append(text) or text == "Ctrl+F1"
    )
    assert controller.set_hotkey("Ctrl+F1")
    assert not controller.set_hotkey("Ctrl+F2")
    assert asked == ["Ctrl+F1", "Ctrl+F2", "Ctrl+F1"]
    assert controller.hotkey_ok and window.settings.hotkey == "Ctrl+F1"


def test_saving_the_window_keeps_the_hotkey(window, tmp_path):
    window.update_settings(hotkey="Ctrl+F1")
    window.preserve_metadata_box.setChecked(True)  # saves
    saved = SettingsStore(tmp_path / "cfg" / "settings.json").load()
    assert saved.hotkey == "Ctrl+F1" and saved.preserve_metadata


def test_second_instance_activates_the_first(qtbot):
    name = f"forma-test-{uuid.uuid4().hex}"
    first, second = SingleInstance(name), SingleInstance(name)
    assert first.acquire()
    with qtbot.waitSignal(first.activated):
        assert not second.acquire()
    first.close()


def test_autostart_command_is_quoted():
    assert background.autostart_command().startswith('"')
    assert background.autostart_command().endswith(background.BACKGROUND_FLAG)


def test_hotkey_during_a_drag_asks_the_dropped_files_not_explorer(
    qtbot, monkeypatch, controller, png
):
    monkeypatch.setattr(background, "left_button_down", lambda: True)
    monkeypatch.setattr(explorer, "selected_files", lambda hwnd: pytest.fail("Explorer asked"))
    controller.open_menu()
    assert controller.menu.isVisible() and controller.menu.visible_targets() == []
    controller.menu.files_dragged.emit([png])
    qtbot.waitUntil(lambda: bool(controller.menu.visible_targets()))
    assert "jpeg" in {fmt.id for fmt in controller.menu.visible_targets()}


def test_outdated_explorer_answer_is_ignored_during_a_drag(controller, registry, png):
    controller._request = 5
    controller.menu.open_at(QPoint(400, 400), [], "drag", dragging=True)
    controller._on_selection(4, [png], registry.targets_for("png"), 0)
    assert controller.menu.visible_targets() == []


def test_files_dropped_on_the_window_are_never_moved(window, png):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(png))])
    event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    event.setDropAction(Qt.DropAction.MoveAction)
    window.dropEvent(event)
    assert event.dropAction() is Qt.DropAction.CopyAction
    assert window.model.rowCount() == 1


def test_drop_zone_is_replaced_by_the_list_and_back(window, png):
    assert window._stack.currentWidget() is window.drop_zone
    window.add_files([png])
    assert window._stack.currentWidget() is window.table
    window.table.selectAll()
    window._remove_selected()
    assert window._stack.currentWidget() is window.drop_zone


def test_clear_finished_keeps_waiting_jobs_and_files(qtbot, window, png, tmp_path):
    with qtbot.waitSignal(window.batch_finished, timeout=10_000):
        window.convert_now([png], "jpeg")
    window.add_files([png])
    window.clear_finished()
    assert [job.state for job in window.model.jobs()] == [JobState.READY]
    assert png.is_file() and (tmp_path / "photo.jpg").is_file()


def test_old_finished_jobs_are_forgotten(qtbot, monkeypatch, window, png):
    from fileconverter.gui import main_window

    monkeypatch.setattr(main_window, "MAX_FINISHED_JOBS", 2)
    for _ in range(5):
        with qtbot.waitSignal(window.batch_finished, timeout=10_000):
            window.convert_now([png], "jpeg")
    assert window.model.rowCount() == 3


def _gui_texts():
    import ast

    folder = Path(background.__file__).parent
    for path in folder.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "tr"
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                yield node.args[0].value


def test_every_gui_text_has_a_russian_translation():
    assert sorted({text for text in _gui_texts() if text not in i18n.RU}) == []


def test_translations_keep_the_placeholders():
    import re

    for source, text in i18n.RU.items():
        assert set(re.findall(r"{\d}", source)) == set(re.findall(r"{\d}", text)), source


def test_russian_is_used_and_can_be_switched_off(qtbot, registry):
    try:
        assert i18n.install("ru")
        window = MainWindow(registry)
        qtbot.addWidget(window)
        assert window.convert_button.text() == "Конвертировать"
        assert i18n.translate_message("'a.bin' is empty.") == "«a.bin» пуст."
        assert i18n.translate_message("something new") == "something new"
    finally:
        i18n.uninstall()
    assert i18n.translate_message("'a.bin' is empty.") == "'a.bin' is empty."


def test_theme_paints_everything(qtbot, qapp, window, menu, registry, png):
    before = qapp.styleSheet(), qapp.palette(), qapp.style().name()
    try:
        theme.apply(qapp)
        assert not icons.app_icon().isNull()
        window.show()
        assert not window.grab().isNull()
        window.add_files([png])
        assert not window.grab().isNull()
        for targets in ([], registry.targets_for("png")[:1], list(registry.formats())):
            menu.open_at(QPoint(400, 400), targets, "x")
            assert not menu.grab().isNull()
    finally:
        qapp.setStyle(before[2])
        qapp.setPalette(before[1])
        qapp.setStyleSheet(before[0])


def test_late_answer_after_a_drag_does_not_reopen_the_menu(qtbot, monkeypatch, controller, png):
    monkeypatch.setattr(background, "left_button_down", lambda: True)
    controller.open_menu()
    controller.menu.files_dragged.emit([png])
    controller.menu.hide()  # the files were released before they had been read
    qtbot.waitUntil(lambda: controller._task is None)
    assert not controller.menu.isVisible()


def test_installer_can_ask_the_program_to_close(qtbot):
    name = f"forma-test-{uuid.uuid4().hex}"
    running, installer = SingleInstance(name), SingleInstance(name)
    assert not installer.request_quit()  # nothing is running
    assert running.acquire()
    shown = []
    running.activated.connect(lambda: shown.append(1))
    with qtbot.waitSignal(running.quit_requested):
        socket = background.QLocalSocket()
        socket.connectToServer(f"{name}.quit")
        assert socket.waitForConnected(500)
    assert shown == []
    running.close()
    assert not installer.request_quit()


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_mutex_exists_while_the_program_runs(qtbot):
    import ctypes

    def exists(name):
        handle = ctypes.windll.kernel32.OpenMutexW(0x100000, False, name)
        if handle:
            ctypes.windll.kernel32.CloseHandle(ctypes.wintypes.HANDLE(handle))
        return bool(handle)

    name = f"forma-test-{uuid.uuid4().hex}"
    instance = SingleInstance(name)
    assert not exists(name)
    assert instance.acquire() and exists(name)
    instance.close()
    assert not exists(name)


def test_installer_and_program_use_the_same_names():
    import fileconverter

    root = Path(__file__).parents[1]
    script = (root / "packaging" / "forma.iss").read_text(encoding="utf-8")
    assert f'#define Mutex "{background.INSTANCE_NAME}"' in script
    assert f'#define RunValue "{background.INSTANCE_NAME}"' in script
    assert f'#define RunKey "{background.RUN_KEY}"' in script
    assert f'Forma.exe"" {background.BACKGROUND_FLAG}"' in script
    assert f"'{background.QUIT_FLAG}'" in script
    version = fileconverter.__version__
    assert f'version = "{version}"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    for message in ("Autostart", "StillRunning", "RemoveData"):
        assert script.count(f".{message}=") == script.count("MessagesFile:") == 9


def test_links_in_the_documents_exist():
    import re

    root = Path(__file__).parents[1]
    for path in (*root.glob("*.md"), *(root / "docs").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)  # planned pictures
        links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'src="([^"]+)"', text)
        for link in links:
            if not link.startswith(("http", "#", "mailto:")):
                assert (path.parent / link.partition("#")[0]).exists(), (path.name, link)
