"""Wheel arrangement, presets, themes and the pages of the main window."""

import json
import math

import pytest
from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from fileconverter.core.formats import FormatFamily
from fileconverter.gui import background, pages, theme, wheel_paint
from fileconverter.gui.background import common_targets
from fileconverter.gui.main_window import MainWindow
from fileconverter.gui.profiles import (
    PRESET,
    Preset,
    WheelConfig,
    default_items,
    profile_of,
    request_options,
    wheel_items,
)
from fileconverter.gui.radial_menu import RadialMenu
from fileconverter.infrastructure.settings import SettingsStore


@pytest.fixture
def store(tmp_path):
    return SettingsStore(tmp_path / "cfg" / "settings.json")


@pytest.fixture
def window(qtbot, registry, store):
    win = MainWindow(registry, store)
    qtbot.addWidget(win)
    return win


@pytest.fixture
def png(tmp_path):
    path = tmp_path / "photo.png"
    Image.effect_noise((200, 200), 90).convert("RGB").save(path)
    return path


SMALL = Preset("1", "Small", "image", "jpeg", {"preset": "custom", "quality": 20})


def items_for(registry, config, files):
    usable, targets = common_targets(registry, files)
    return [item.id for item in wheel_items(registry, config, usable, targets)]


# --- configuration -----------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["", "{", "[]", "5", '{"wheels": 5, "presets": 7}', '{"wheels": {"image": 3, "x": ["a"]}}']
    + ['{"presets": [1, {}, {"id": "1"}, {"id": 1, "name": 2, "profile": 3, "target": 4}]}']
    + ['{"presets": [{"id":"1","name":"a","profile":"nope","target":"jpeg"}]}', "[" * 100_000],
)
def test_damaged_configuration_is_ignored(text):
    config = WheelConfig.parse(text)
    assert config.wheels == {} and config.presets == []


def test_configuration_round_trip():
    config = WheelConfig({"image": ["png", PRESET + "1"]}, [SMALL])
    again = WheelConfig.parse(config.dump())
    assert again == config
    assert again.new_id() == "2"
    again.remove_preset("1")
    assert again.wheels == {"image": ["png"]} and again.presets == []


def test_every_format_belongs_to_a_profile(registry):
    from fileconverter.gui.profiles import PROFILES

    assert {profile_of(fmt) for fmt in registry.formats()} == set(PROFILES)


def test_default_wheel_starts_with_the_usual_formats(registry, png):
    ids = items_for(registry, WheelConfig(), [png])
    assert ids[:7] == ["jpeg", "webp", "pdf", "avif", "gif", "ico", "bmp"]


def test_arranged_wheel_shows_exactly_what_was_chosen(registry, png):
    config = WheelConfig({"image": ["pdf", PRESET + "1", "png", "jpeg"]}, [SMALL])
    assert items_for(registry, config, [png]) == ["pdf", PRESET + "1", "jpeg"]  # no PNG -> PNG


def test_unusable_arrangement_does_not_leave_an_empty_wheel(registry, png):
    config = WheelConfig({"image": ["nonsense", PRESET + "9", "mp3"]})
    assert "jpeg" in items_for(registry, config, [png])


def test_arrangement_is_not_used_for_mixed_files(registry, png, tmp_path):
    pdf = tmp_path / "a.pdf"
    Image.new("RGB", (5, 5)).save(pdf)
    ids = items_for(registry, WheelConfig({"image": ["bmp"]}), [png, pdf])
    assert {"jpeg", "webp"} <= set(ids)


def test_preset_options_are_checked(registry):
    route, _ = registry.find_route("png", "jpeg")
    assert request_options(SMALL, route) == {"preset": "custom", "quality": 20}
    bad = Preset("2", "x", "image", "jpeg", {"quality": 9000, "unknown": 1})
    assert request_options(bad, route) == {}
    contradiction = Preset("3", "x", "image", "jpeg", {"preset": "small", "quality": 94})
    assert request_options(contradiction, route) == {}


def test_preset_is_used_for_the_conversion(qtbot, window, png):
    sizes = []
    for quality in (95, 5):
        preset = Preset("1", "x", "image", "jpeg", {"quality": quality})
        with qtbot.waitSignal(window.batch_finished, timeout=10_000) as signal:
            assert window.convert_now([png], "jpeg", preset) == (1, 0)
        assert signal.args == [1, 0]
        sizes.append(window.model.jobs()[-1].result.output_paths[0].stat().st_size)
    assert sizes[1] * 3 < sizes[0]


# --- pages --------------------------------------------------------------------------


def test_every_page_opens(window):
    window.show()
    for index, (name, button) in enumerate(window.nav.items()):
        button.click()
        assert window.pages.currentIndex() == index and button.isChecked()
        assert not window.grab().isNull(), name


def test_wheel_page_add_move_remove_reset(window, store, registry):
    page = window.wheel_page
    start = page.keys()
    page.editor.select(0)
    page.remove_selected()
    assert page.keys() == start[1:]
    page.search.setText("jpeg")
    texts = [page.available.item(i).text() for i in range(page.available.count())]
    assert texts == ["JPEG"]
    page.available.setCurrentRow(0)
    page.editor.select(1)
    page.add_selected()
    assert page.keys()[2] == "jpeg"
    page.editor.move_selected(-1)
    assert page.keys()[1] == "jpeg"
    saved = WheelConfig.parse(store.load().wheel)
    assert saved.wheels["image"] == page.keys()
    page.reset()
    assert page.keys() == start == default_items(registry, "image")
    assert WheelConfig.parse(store.load().wheel).wheels == {}


def test_last_segment_cannot_be_removed(window):
    page = window.wheel_page
    page.config.wheels["image"] = ["jpeg"]
    page.refresh()
    page.editor.select(0)
    page.remove_selected()
    assert page.keys() == ["jpeg"]


def test_segments_are_swapped_by_dragging(qtbot, window):
    page = window.wheel_page
    window.show_page("wheel")
    window.show()
    before = page.keys()
    center, radius = page.editor.rect().center(), 120

    def at(index):
        angle = math.radians(index * 45)
        return center + QPoint(round(math.sin(angle) * radius), round(-math.cos(angle) * radius))

    qtbot.mousePress(page.editor, Qt.MouseButton.LeftButton, pos=at(0))
    qtbot.mouseRelease(page.editor, Qt.MouseButton.LeftButton, pos=at(2))
    assert page.keys()[0] == before[2] and page.keys()[2] == before[0]


def test_segments_of_a_missing_engine_survive_editing(window):
    page = window.wheel_page
    page.config.wheels["image"] = ["jpeg", "from-a-future-engine", "png"]
    page.refresh()
    page.editor.select(0)
    page.editor.move_selected(1)
    assert page.config.wheels["image"] == ["png", "jpeg", "from-a-future-engine"]


def test_preset_page_create_edit_delete(window, store):
    page = window.presets_page
    assert not page.save_button.isEnabled()
    page.start_new()
    page.name_edit.setText("Small photo")
    page.target_combo.setCurrentIndex(page.target_combo.findData("jpeg"))
    page._widgets["quality"].setValue(33)
    page.save()
    config = WheelConfig.parse(store.load().wheel)
    assert [(p.name, p.target, p.options["quality"]) for p in config.presets] == [
        ("Small photo", "jpeg", 33)
    ]
    assert config.wheels["image"][0] == PRESET + "1"
    assert window.wheel_page.editor.items[0].display_name == "Small photo"
    page.name_edit.setText("Tiny")
    page.in_wheel.setChecked(False)
    page.save()
    config = WheelConfig.parse(store.load().wheel)
    assert config.presets[0].name == "Tiny" and len(config.presets) == 1
    assert PRESET + "1" not in config.wheels["image"]
    page.delete_current()
    assert WheelConfig.parse(store.load().wheel).presets == []


def test_saved_preset_is_accepted_by_its_conversion(window, registry):
    """What the page stores must never be thrown away as contradictory."""
    page = window.presets_page
    for target in ("jpeg", "webp", "avif"):
        page.start_new()
        page.name_edit.setText(target)
        page.target_combo.setCurrentIndex(page.target_combo.findData(target))
        page._widgets["quality"].setValue(41)
        page.save()
        route, _ = registry.find_route("bmp", target)
        assert request_options(page.current(), route)["quality"] == 41


def test_theme_is_applied_and_remembered(qtbot, qapp, window, store):
    before = qapp.styleSheet(), qapp.palette(), qapp.style().name()
    try:
        window.theme_chosen.connect(lambda base, accent: theme.apply(qapp, base, accent))
        for base in theme.BASES:
            for accent in theme.ACCENTS:
                window._choose_theme(base, accent)
                assert theme.BASES[base][0] == theme.BLACK
                assert theme.ACCENTS[accent][0] == theme.RED
        assert (store.load().theme, store.load().accent) == ("light", "green")
        theme.choose("nonsense", "nonsense")
        assert theme.BASES["black"][0] == theme.BLACK
    finally:
        theme.choose("", "")
        qapp.setStyle(before[2])
        qapp.setPalette(before[1])
        qapp.setStyleSheet(before[0])


def test_text_is_readable_in_every_theme():
    def luminance(color):
        values = [v / 255 for v in QColor(color).getRgb()[:3]]
        r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def contrast(a, b):
        high, low = sorted((luminance(a), luminance(b)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    for black, surface, raised, _, text, muted, _ in theme.BASES.values():
        for back in (black, surface, raised):
            assert contrast(text, back) >= 7
            assert contrast(muted, back) >= 4.5
    for name, (accent, _, _) in theme.ACCENTS.items():
        assert contrast("#ffffff", accent) >= 3.4, name  # large bold text


def test_recording_a_hotkey_switches_the_old_one_off(monkeypatch, qtbot, window, registry):
    monkeypatch.setattr(background, "autostart_enabled", lambda: False)
    controller = background.BackgroundController(window, registry)
    try:
        calls = []
        monkeypatch.setattr(controller.hotkey, "register", lambda t: calls.append(t) or True)
        monkeypatch.setattr(controller.hotkey, "unregister", lambda: calls.append("off"))
        edit = window.shortcuts_page.edit
        edit.recording.emit(True)
        edit.recording.emit(False)
        assert calls == ["off", controller.hotkey_text]
        edit.setKeySequence("F8")
        window.shortcuts_page.save_button.click()
        assert controller.hotkey_text == "F8" and window.settings.hotkey == "F8"
        assert "F8" in window.shortcuts_page.status.text()
        controller.open_settings()
        assert window.nav["general"].isChecked()
    finally:
        controller.close()


def test_deleted_preset_in_an_open_menu_is_harmless(monkeypatch, window, registry, png):
    monkeypatch.setattr(background, "autostart_enabled", lambda: False)
    controller = background.BackgroundController(window, registry)
    try:
        controller._on_chosen(PRESET + "404", [png])
        assert window.model.rowCount() == 0
    finally:
        controller.close()


def test_engines_page_install_and_failure(qtbot, window, monkeypatch):
    page = window.engines_page
    page.show_state(None, None, "25.2.0.0")
    assert "25.2.0.0" in page.office_state.text()
    for outcome, text in (
        (None, ""),
        (pages.engines.InstallError("The downloaded file is damaged."), "damaged"),
    ):

        def install(progress, cancelled, outcome=outcome):
            progress(0.5)
            if outcome:
                raise outcome

        monkeypatch.setattr(pages.engines, "install", install)
        with qtbot.waitSignal(page.changed, timeout=5000):
            page.install()
        assert not page.is_installing() and text in page.message.text()


def test_closing_stops_a_running_download(qtbot, window, monkeypatch):
    stopped = []

    def install(progress, cancelled):
        while not cancelled():
            QApplication.instance().thread().msleep(5)
        stopped.append(1)
        raise pages.engines.InstallCancelled()

    monkeypatch.setattr(pages.engines, "install", install)
    window.engines_page.install()
    window.close()
    assert stopped == [1]


def test_refresh_after_an_engine_was_installed(window, tmp_path):
    from fileconverter.app import reload_engines
    from fileconverter.services.jobs import JobState
    from test_media import fake_tools, media_file

    window.add_files([media_file(tmp_path, "v.mp4", "mp4")])
    assert window.model.job_at(0).state is JobState.UNSUPPORTED
    reload_engines(window._registry, fake_tools(), None)
    window.refresh_formats()
    assert window.model.job_at(0).state is JobState.READY
    window.wheel_page.profile_list.setCurrentRow(5)
    assert window.wheel_page.keys()[:2] == ["mp4", "mp3"]


# --- wheel ----------------------------------------------------------------------------


@pytest.mark.parametrize("count", range(1, 9))
def test_segments_do_not_overlap_and_match_the_hit_test(count):
    paths = [wheel_paint.ring_segment(i, count, float(wheel_paint.OUTER)) for i in range(count)]
    for degrees in range(0, 360, 3):
        angle = math.radians(degrees)
        for radius in (wheel_paint.INNER + 12, 130, wheel_paint.OUTER - 12):
            x, y = math.sin(angle) * radius, -math.cos(angle) * radius
            inside = [
                i for i, path in enumerate(paths) if path.contains(QPoint(round(x), round(y)))
            ]
            assert len(inside) <= 1
            if inside:
                assert inside[0] == wheel_paint.segment_at(x, y, count)


def test_digits_choose_a_segment(qtbot, registry):
    menu = RadialMenu()
    qtbot.addWidget(menu)
    targets = registry.targets_for("png")
    menu.open_at(QPoint(400, 400), targets, "x")
    chosen = []
    menu.chosen.connect(lambda *args: chosen.append(args))
    qtbot.keyClick(menu, Qt.Key.Key_3)
    assert chosen == [(targets[2].id, [])] and not menu.isVisible()
    menu.open_at(QPoint(400, 400), targets[:2], "x")
    qtbot.keyClick(menu, Qt.Key.Key_8)
    assert len(chosen) == 1 and menu.isVisible()


def test_nothing_is_animated_while_the_menu_is_hidden(qtbot, registry):
    menu = RadialMenu()
    qtbot.addWidget(menu)
    menu.open_at(QPoint(400, 400), registry.targets_for("png"), "x")
    menu._set_hover(1)
    menu.hide()
    for animation in (menu._fade, menu._hover_animation):
        assert animation.state() is animation.State.Stopped


def test_settings_file_with_a_large_wheel_is_kept(store):
    settings = store.load()
    config = WheelConfig(presets=[Preset(str(i), "п" * 24, "image", "jpeg") for i in range(50)])
    settings.wheel = config.dump()
    assert len(json.dumps(settings.wheel)) > 8000
    store.save(settings)
    assert WheelConfig.parse(store.load().wheel) == config


def test_archive_icon_is_painted(qtbot):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter, QPixmap

    pixmap = QPixmap(60, 60)
    for family in FormatFamily:
        pixmap.fill(Qt.GlobalColor.black)
        empty = pixmap.toImage()
        painter = QPainter(pixmap)
        wheel_paint.paint_family(painter, QPointF(30, 30), family, False)
        painter.end()
        assert pixmap.toImage() != empty
