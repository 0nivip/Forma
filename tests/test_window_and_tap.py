"""One-key trigger, title bar, icons, where results go and what happens to originals."""

import os
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QMenu

from fileconverter.gui import icons, main_window, pages, tap, theme, titlebar
from fileconverter.gui.hotkey import DEFAULT_HOTKEY, initial_hotkey, is_usable
from fileconverter.gui.main_window import MainWindow
from fileconverter.gui.tap import TAP_KEYS, TapDetector
from fileconverter.gui.widgets import Segmented, Switch
from fileconverter.infrastructure import explorer
from fileconverter.infrastructure.settings import Settings, SettingsStore
from fileconverter.services.jobs import JobState
from fileconverter.services.originals import Snapshot

CTRL, SHIFT, C = 0x11, 0x10, 0x43


# --- one key ------------------------------------------------------------------------


class Keys:
    def __init__(self, key=CTRL):
        self.detector, self.now = TapDetector(key), 100.0
        self.dragging, self.was_clicked = False, False

    def clicked(self):
        result, self.was_clicked = self.was_clicked, False
        return result

    def feed(self, key, down, after=0.05):
        self.now += after
        return self.detector.feed(key, down, self.now, self.dragging, self.clicked)


@pytest.mark.parametrize("key", TAP_KEYS.values())
def test_tap(key):
    keys = Keys(key)
    assert not keys.feed(key, True)
    assert keys.feed(key, False)
    assert not keys.feed(key, True) and keys.feed(key, False)  # again


def test_combination_is_not_a_tap():
    keys = Keys()
    results = [keys.feed(CTRL, True), keys.feed(C, True), keys.feed(C, False)]
    assert [*results, keys.feed(CTRL, False)] == [False] * 4
    keys.feed(CTRL, True)
    assert keys.feed(CTRL, False)  # the next one works again


def test_combination_released_in_the_other_order():
    keys = Keys()
    sequence = [(CTRL, True), (C, True), (CTRL, False), (C, False)]
    assert not any([keys.feed(*step) for step in sequence])


def test_key_pressed_while_another_one_is_held():
    keys = Keys()
    sequence = [(SHIFT, True), (CTRL, True), (CTRL, False), (SHIFT, False)]  # language switch
    assert not any([keys.feed(*step) for step in sequence])


def test_long_press_auto_repeat_and_lone_release():
    keys = Keys()
    keys.feed(CTRL, True)
    for _ in range(20):
        assert not keys.feed(CTRL, True, 0.03)
    assert not keys.feed(CTRL, False)
    assert not keys.feed(CTRL, False)


def test_click_with_the_key_is_not_a_tap():
    keys = Keys()
    keys.was_clicked = True  # before the key: does not matter
    keys.feed(CTRL, True)
    assert keys.feed(CTRL, False)
    keys.feed(CTRL, True)
    keys.was_clicked = True  # Ctrl+click selects another file
    assert not keys.feed(CTRL, False)


def test_key_during_a_drag_opens_at_once_and_only_once():
    keys = Keys()
    keys.dragging = True
    assert keys.feed(CTRL, True)
    assert not keys.feed(CTRL, True)
    assert not keys.feed(CTRL, False)


def test_reset_forgets_keys_held_when_listening_stopped():
    keys = Keys()
    keys.feed(C, True)
    keys.detector.reset()
    keys.feed(CTRL, True)
    assert keys.feed(CTRL, False)


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
@pytest.mark.parametrize(
    ("name", "expected"),
    [("CabinetWClass", True), ("Progman", True), ("WorkerW", True)]
    + [("Notepad", False), ("Chrome_WidgetWin_1", False)],
)
def test_keys_are_only_watched_in_explorer(qapp, monkeypatch, name, expected):
    monkeypatch.setattr(explorer, "_class_name", lambda hwnd: name)
    monkeypatch.setattr(explorer, "foreground_window", lambda: 5)
    listening = []
    trigger = tap.TapTrigger(lambda: None)
    monkeypatch.setattr(trigger, "_listen", listening.append)
    trigger._listen_if_explorer()
    assert listening == [expected]


@pytest.mark.parametrize(
    ("trigger", "old", "expected"),
    [("", "", "Ctrl"), ("", "Ctrl+Alt+Space", "Ctrl"), ("", "F8", "F8"), ("Shift", "F8", "Shift")]
    + [("Ctrl+Alt+Space", "Ctrl+Alt+Space", "Ctrl+Alt+Space"), ("nonsense", "nonsense", "Ctrl")],
)
def test_first_start_after_the_update(trigger, old, expected):
    assert initial_hotkey(trigger, old) == expected
    assert is_usable(expected)
    assert DEFAULT_HOTKEY == "Ctrl"


# --- title bar ------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    return SettingsStore(tmp_path / "cfg" / "settings.json")


@pytest.fixture
def window(qtbot, registry, store):
    win = MainWindow(registry, store)
    qtbot.addWidget(win)
    return win


@pytest.mark.parametrize(
    ("x", "y", "code"),
    [(2, 300, 10), (798, 300, 11), (400, 2, 12), (2, 2, 13), (798, 2, 14)]
    + [(400, 598, 15), (2, 598, 16), (798, 598, 17), (400, 300, 1), (400, 20, 2), (30, 20, 2)],
)
def test_hit_test(window, x, y, code):
    window.titlebar.show()
    window.resize(800, 600)
    window.show()
    assert window.hit_code(x, y, 800, 600) == code


def test_hit_test_of_the_buttons(window):
    window.titlebar.show()
    window.show()
    codes = []
    for button in window.titlebar.buttons():
        spot = button.mapTo(window, button.rect().center())
        codes.append(window.hit_code(spot.x(), spot.y(), window.width(), window.height()))
    assert codes == [1, titlebar._HTMAXBUTTON, 1]  # 1: Qt handles the click


def test_title_bar_buttons(qtbot, window):
    window.titlebar.show()
    window.show()
    window.titlebar.maximize_button.click()
    assert window.isMaximized() and window.titlebar.maximize_button.glyph == "restore"
    assert window.hit_code(300, 1, window.width(), window.height()) == 2  # no edge now
    window.titlebar.maximize_button.click()
    assert not window.isMaximized()
    window.titlebar.close_button.click()
    assert not window.isVisible()


def test_every_icon_is_drawn(qapp):
    seen = set()
    for name in icons.NAMES:
        pixmap = QPixmap(48, 48)
        pixmap.fill(Qt.GlobalColor.black)
        painter = QPainter(pixmap)
        icons.paint_icon(painter, name, QRectF(0, 0, 48, 48), "#ffffff")
        painter.end()
        image = pixmap.toImage()
        points = [(x, y) for x in range(48) for y in range(48)]
        assert sum(image.pixelColor(*point).lightness() > 80 for point in points) > 20, name
        seen.add(image.constBits().tobytes())
    assert len(seen) == len(icons.NAMES)  # all different


def test_logo_does_not_change_the_theme_and_is_visible_at_every_size(qapp):
    before = theme.TEXT
    for size in (16, 32, 256):
        image = icons.app_icon().pixmap(size, size).toImage()
        middle = image.pixelColor(round(size * 0.35), size // 2)
        assert middle.lightness() > 200  # the light half
    assert before == theme.TEXT


# --- widgets --------------------------------------------------------------------------


def test_switch_and_segmented(qtbot):
    switch = Switch("text")
    qtbot.addWidget(switch)
    switch.resize(200, 30)
    qtbot.mouseClick(switch, Qt.MouseButton.LeftButton, pos=QPoint(150, 15))
    assert switch.isChecked()
    segmented = Segmented([("", "A"), ("x", "B")], "unknown")
    qtbot.addWidget(segmented)
    assert segmented.value() == ""
    with qtbot.waitSignal(segmented.chosen) as signal:
        segmented.buttons["x"].click()
    assert signal.args == ["x"] and segmented.value() == "x"


def test_support_button_appears_with_links(qtbot, monkeypatch):
    for links, visible, menu in (
        ((), False, False),
        ((("A", "https://a.example"),), True, False),
        ((("A", "https://a.example"), ("B", "https://b.example")), True, True),
    ):
        monkeypatch.setattr(pages, "SUPPORT_LINKS", links)
        button = pages.support_button("x")
        qtbot.addWidget(button)
        assert (button.findChild(QMenu) is not None) == menu
        explicitly = button.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
        assert explicitly != visible  # hidden on purpose, or shown with its parent


# --- settings ---------------------------------------------------------------------------


def choose(segmented, value):
    segmented.buttons[value].click()


def convert(qtbot, window, files, target="jpeg"):
    with qtbot.waitSignal(window.batch_finished, timeout=20_000):
        assert window.convert_now(files, target)[0] == len(files)


@pytest.fixture
def png(tmp_path):
    folder = tmp_path / "pictures"
    folder.mkdir()
    path = folder / "photo.png"
    Image.new("RGB", (8, 8), "red").save(path)
    return path


def test_results_go_to_a_subfolder(qtbot, window, store, png):
    choose(window.general_page.destination, "subfolder")
    convert(qtbot, window, [png])
    assert (png.parent / "Converted" / "photo.jpg").is_file()
    assert store.load().destination == "subfolder"


def test_results_go_to_one_folder(qtbot, window, png, tmp_path, monkeypatch):
    target = tmp_path / "out"
    target.mkdir()
    monkeypatch.setattr(pages.QFileDialog, "getExistingDirectory", lambda *args: str(target))
    choose(window.general_page.destination, "folder")
    convert(qtbot, window, [png])
    assert [p.name for p in target.iterdir()] == ["photo.jpg"]


def test_cancelled_folder_choice_changes_nothing(window, store, monkeypatch):
    monkeypatch.setattr(pages.QFileDialog, "getExistingDirectory", lambda *args: "")
    choose(window.general_page.destination, "folder")
    assert window.general_page.destination.value() == ""
    assert store.load().destination == ""


def test_folder_that_cannot_be_created_fails_cleanly(qtbot, window, png):
    (png.parent / "Converted").write_text("a file is in the way")
    choose(window.general_page.destination, "subfolder")
    convert(qtbot, window, [png])
    assert window.model.job_at(0).state is JobState.FAILED
    assert png.is_file()


@pytest.mark.parametrize(
    ("suffix", "name"),
    [("_new", "photo_new.jpg"), ('/..\\x:"', "photo..x.jpg"), (" . ", "photo.jpg")],
)
def test_suffix(qtbot, window, png, suffix, name):
    window.general_page.suffix_edit.setText(suffix)
    window.general_page.suffix_edit.editingFinished.emit()
    convert(qtbot, window, [png])
    assert sorted(p.name for p in png.parent.iterdir()) == sorted(["photo.png", name])


def test_parallel_setting(window):
    automatic = window._queue.max_running
    choose(window.general_page.parallel, "2")
    assert window._queue.max_running == 2 == window._pool.maxThreadCount()
    choose(window.general_page.parallel, "")
    assert window._queue.max_running == automatic
    window._change_setting("parallel", "nonsense")
    assert window._queue.max_running == automatic


def test_close_button_can_quit(qtbot, window):
    window.keep_in_background = True
    choose(window.general_page.close_action, "quit")
    with qtbot.waitSignal(window.closed):
        window.close()


def test_new_settings_round_trip(store):
    settings = Settings(
        trigger="Shift", originals="recycle", destination="folder", folder="C:\\x", notify=False
    )
    store.save(settings)
    assert store.load() == settings


# --- originals ----------------------------------------------------------------------------


@pytest.fixture
def bin_(monkeypatch):
    """Never the real Recycle Bin: this one only records and removes the test's file."""
    moved = []

    def move(path):
        moved.append(path)
        path.unlink()
        return True

    monkeypatch.setattr(main_window, "_move_to_recycle_bin", move)
    return moved


@pytest.fixture
def recycling(window, bin_):
    choose(window.general_page.originals, "recycle")
    return window


def test_originals_are_kept_by_default(qtbot, window, bin_, png):
    convert(qtbot, window, [png])
    assert bin_ == [] and png.is_file()
    assert window.model.job_at(0).note == ""


def test_replaced_original_goes_to_the_bin(qtbot, recycling, bin_, png):
    convert(qtbot, recycling, [png])
    assert bin_ == [png] and (png.parent / "photo.jpg").is_file()
    assert "Recycle Bin" in recycling.model.details_text(recycling.model.job_at(0))


def kept(qtbot, window, bin_, path, target):
    convert(qtbot, window, [path], target)
    assert bin_ == [] and path.is_file()


def test_failed_conversion_keeps_the_original(qtbot, recycling, bin_, png):
    png.write_bytes(png.read_bytes()[:40])
    kept(qtbot, recycling, bin_, png, "jpeg")
    assert recycling.model.job_at(0).state is JobState.FAILED


def test_warning_keeps_the_original(qtbot, recycling, bin_, png):
    frames = [Image.new("RGB", (8, 8), color) for color in ("red", "blue")]
    path = png.parent / "anim.gif"
    frames[0].save(path, save_all=True, append_images=frames[1:])
    kept(qtbot, recycling, bin_, path, "jpeg")  # the animation is lost


def test_transparent_picture_is_kept_if_the_target_has_no_transparency(qtbot, recycling, bin_, png):
    path = png.parent / "transparent.png"
    Image.new("RGBA", (8, 8), (255, 0, 0, 100)).save(path)
    kept(qtbot, recycling, bin_, path, "jpeg")


def test_deep_colour_picture_is_kept_if_the_target_has_less(qtbot, recycling, bin_, png):
    path = png.parent / "deep.png"
    Image.new("I;16", (8, 8), 12345).save(path)
    kept(qtbot, recycling, bin_, path, "jpeg")


def test_another_kind_of_file_keeps_the_original(qtbot, recycling, bin_, png):
    kept(qtbot, recycling, bin_, png, "pdf")


@pytest.mark.parametrize("target", ["txt", "html", "md"])
def test_reduced_targets_keep_the_original(qtbot, recycling, bin_, png, target):
    path = png.parent / ("a.txt" if target != "txt" else "a.md")
    path.write_text("hello")
    kept(qtbot, recycling, bin_, path, target)


def test_several_results_keep_the_original(qtbot, recycling, bin_, png):
    path = png.parent / "a.pdf"
    Image.new("RGB", (20, 20)).save(path, save_all=True, append_images=[Image.new("RGB", (9, 9))])
    kept(qtbot, recycling, bin_, path, "png")


def test_file_waiting_for_another_conversion_is_kept(qtbot, recycling, bin_, png):
    recycling.add_files([png])
    kept(qtbot, recycling, bin_, png, "jpeg")


def test_original_changed_during_the_conversion_is_kept(qtbot, recycling, bin_, png, monkeypatch):
    real = main_window.ConversionWorker.run

    def change_then_run(self):
        os.utime(png, (1, 1))
        real(self)

    monkeypatch.setattr(main_window.ConversionWorker, "run", change_then_run)
    kept(qtbot, recycling, bin_, png, "jpeg")


def test_setting_is_taken_when_the_job_is_queued(qtbot, window, bin_, png, monkeypatch):
    started = window._start_jobs
    monkeypatch.setattr(window, "_start_jobs", lambda: None)
    window.convert_now([png], "jpeg")
    choose(window.general_page.originals, "recycle")  # too late for this job
    with qtbot.waitSignal(window.batch_finished, timeout=20_000):
        started()
    assert bin_ == [] and png.is_file()


def test_combined_files_are_kept(qtbot, recycling, bin_, png):
    other = png.parent / "b.png"
    Image.new("RGB", (8, 8)).save(other)
    recycling.add_files([png, other])
    recycling.table.selectAll()
    recycling.combine_selected_into_pdf()
    with qtbot.waitSignal(recycling.batch_finished, timeout=20_000):
        recycling.start_conversion()
    assert bin_ == [] and png.is_file() and other.is_file()


def test_unavailable_bin_keeps_the_original(qtbot, recycling, png, monkeypatch):
    monkeypatch.setattr(main_window, "_move_to_recycle_bin", lambda path: False)
    convert(qtbot, recycling, [png])
    assert png.is_file() and "kept" in recycling.model.job_at(0).note


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_drives_without_a_recycle_bin_are_refused(monkeypatch, png):
    called = []

    class FakeFile:  # used like the real one, see the next test
        def __init__(self, path):
            self.path = path

        def moveToTrash(self):
            called.append(self.path)
            return True

    monkeypatch.setattr(main_window, "QFile", FakeFile)
    for kind in (1, 2, 4, 5, 6):  # unknown, removable, network, CD, RAM disk
        monkeypatch.setattr(main_window, "_drive_type", lambda root, kind=kind: kind)
        assert not main_window._move_to_recycle_bin(png)
    assert called == []
    monkeypatch.setattr(main_window, "_drive_type", lambda root: 3)
    assert main_window._move_to_recycle_bin(png)
    assert called == [str(png)]


def test_moving_a_missing_file_uses_the_real_function_and_fails(tmp_path):
    """Not mocked: the call must have the form that Qt really offers (it returns a bool)."""
    assert main_window._move_to_recycle_bin(tmp_path / "missing.png") is False


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_foreground_event_comes_before_the_window_is_in_front(qtbot, monkeypatch):
    front = ["Chrome_WidgetWin_1"]  # what GetForegroundWindow still says
    monkeypatch.setattr(explorer, "foreground_window", lambda: 1)
    monkeypatch.setattr(
        explorer, "_class_name", lambda hwnd: front[0] if hwnd == 1 else "CabinetWClass"
    )
    states = []
    trigger = tap.TapTrigger(lambda: None)
    monkeypatch.setattr(trigger, "_listen", states.append)
    trigger._foreground_changed(2)  # the new Explorer window
    assert states == [True]
    front[0] = "CabinetWClass"
    qtbot.waitUntil(lambda: len(states) == 4, timeout=4000)
    assert states == [True] * 4
    qtbot.wait(1000)
    assert len(states) == 4  # three checks, then nothing runs any more
    front[0] = "Notepad"  # something else came in front without an event
    trigger._foreground_changed(2)
    qtbot.waitUntil(lambda: len(states) == 6, timeout=2000)
    assert states[-1] is False
    trigger.stop()


def test_snapshot_notices_every_change(png):
    before = Snapshot.of(png)
    assert Snapshot.of(png) == before
    png.write_bytes(png.read_bytes() + b"x")
    assert Snapshot.of(png) != before
    assert Snapshot.of(png.with_name("missing")) is None
    copy = png.with_name("copy.png")
    stat = png.stat()
    copy.write_bytes(png.read_bytes())
    os.utime(copy, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    current = Snapshot.of(png)
    os.replace(copy, png)  # same size and time, but another file
    assert Snapshot.of(png) != current


def test_support_links_of_the_program_and_of_github_agree():
    root = Path(__file__).parents[1]
    lines = (root / ".github" / "FUNDING.yml").read_text(encoding="utf-8").splitlines()
    entries = dict(line.split(": ") for line in lines if line and not line.startswith("#"))
    expected = {
        "github": ("GitHub Sponsors", "https://github.com/sponsors/{}"),
        "ko_fi": ("Ko-fi", "https://ko-fi.com/{}"),
        "patreon": ("Patreon", "https://www.patreon.com/cw/{}"),
    }
    links = tuple((expected[key][0], expected[key][1].format(n)) for key, n in entries.items())
    assert links == pages.SUPPORT_LINKS
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert all(url in readme for _, url in links)


def test_support_menu_opens_the_right_page(qtbot, window, monkeypatch):
    opened = []

    class Services:
        @staticmethod
        def openUrl(url):
            opened.append(url.toString())

    monkeypatch.setattr(pages, "QDesktopServices", Services)
    for button in (pages.support_button("x"), pages.support_button("y")):
        qtbot.addWidget(button)
        for action in button.findChild(QMenu).actions():
            action.trigger()
    assert opened == [url for _, url in pages.SUPPORT_LINKS] * 2
    window.show()
    assert window.support_button.isVisible()
    window.support_button.click()
    menu = window.support_button.findChild(QMenu)
    assert menu.isVisible()
    menu.close()
    assert [a.text() for a in window.support_button.findChild(QMenu).actions()] == [
        name for name, _ in pages.SUPPORT_LINKS
    ]
