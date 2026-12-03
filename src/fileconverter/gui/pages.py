"""The pages of the main window besides Home. They change settings; they never convert."""

import threading
from functools import partial
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPointF, QRunnable, QSize, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from fileconverter import __version__
from fileconverter.core.models import ChoiceOption, IntOption, Option, OptionValue
from fileconverter.core.registry import FormatRegistry
from fileconverter.gui import profiles, theme
from fileconverter.gui.hotkey import DEFAULT_HOTKEY, OFF
from fileconverter.gui.languages import LANGUAGES
from fileconverter.gui.profiles import MAX_ITEMS, MAX_NAME, MAX_PRESETS, PRESET, Preset, WheelConfig
from fileconverter.gui.tap import TAP_KEYS
from fileconverter.gui.wheel_paint import MARGIN, OUTER, PAGE_SIZE, paint_wheel, segment_at
from fileconverter.gui.widgets import ComboBox, Segmented, Switch, heading, set_icon
from fileconverter.infrastructure import engines, paths
from fileconverter.infrastructure.libreoffice import SUPPORTED_VERSION, office_possible
from fileconverter.infrastructure.settings import Settings

GITHUB_URL = "https://github.com/0nivip/Forma"
RELEASES = f"{GITHUB_URL}/releases/latest"
# Pages to support the project, e.g. ("Boosty", "https://..."). While there are none, the
# button is hidden; with several, it opens a menu.
SUPPORT_LINKS: tuple[tuple[str, str], ...] = (  # the same pages as in .github/FUNDING.yml
    ("GitHub Sponsors", "https://github.com/sponsors/0nivip"),
    ("Ko-fi", "https://ko-fi.com/0nivip"),
    ("Patreon", "https://www.patreon.com/cw/0nivip"),
)


def support_button(text: str) -> QPushButton:
    button = QPushButton(text)
    set_icon(button, "heart", theme.RED_LIGHT)
    if not SUPPORT_LINKS:
        button.hide()
    if len(SUPPORT_LINKS) == 1:
        button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(SUPPORT_LINKS[0][1])))
    elif SUPPORT_LINKS:
        menu = QMenu(button)
        for name, url in SUPPORT_LINKS:
            menu.addAction(name, partial(QDesktopServices.openUrl, QUrl(url)))
        # Not setMenu(): the style sheet would then place icon and text differently. Windows
        # keeps the menu on the screen, so below the button is fine everywhere.
        button.clicked.connect(lambda: menu.popup(button.mapToGlobal(button.rect().bottomLeft())))
    return button


def line() -> QFrame:
    frame = QFrame()
    frame.setObjectName("line")
    return frame


def setting(title: str, hint: str, *widgets: QWidget) -> QHBoxLayout:
    """One row of a settings card: text on the left, the control on the right."""
    text = QVBoxLayout()
    text.setSpacing(2)
    text.addWidget(QLabel(title))
    if hint:
        text.addWidget(muted(hint))
    row = QHBoxLayout()
    row.setSpacing(16)
    row.addLayout(text, stretch=1)
    for widget in widgets:
        row.addWidget(widget, alignment=Qt.AlignmentFlag.AlignVCenter)
    return row


def muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    return label


def card(*children) -> QWidget:
    panel = QWidget()
    panel.setObjectName("panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    for child in children:
        if isinstance(child, QWidget):
            layout.addWidget(child)
        else:
            layout.addLayout(child)
    return panel


class Page(QWidget):
    """A title and a scrollable column of cards."""

    def __init__(self, title: str, hint: str = "", scroll: bool = True) -> None:
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 20, 26, 14)
        outer.setSpacing(12)
        label = QLabel(title)
        label.setObjectName("title")
        outer.addWidget(label)
        if hint:
            outer.addWidget(muted(hint))
        if not scroll:
            self.body = outer
            return
        inside = QWidget()
        inside.setObjectName("page")
        self.body = QVBoxLayout(inside)
        self.body.setContentsMargins(0, 0, 8, 0)
        self.body.setSpacing(12)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.viewport().setAutoFillBackground(False)
        area.setWidget(inside)
        outer.addWidget(area, stretch=1)


def option_widget(option: Option, value: OptionValue | None, translate) -> QWidget:
    if isinstance(option, IntOption):
        widget = QSpinBox()
        widget.setRange(option.minimum, option.maximum)
        widget.setValue(value if isinstance(value, int) else option.default)
    elif isinstance(option, ChoiceOption):
        widget = ComboBox()
        for key, label in option.choices:
            widget.addItem(translate(label), key)
        index = widget.findData(option.default if value is None else value)
        widget.setCurrentIndex(max(0, index))
    else:
        widget = QLineEdit(str(option.default if value is None else value))
        widget.setPlaceholderText(translate(option.placeholder))
        widget.setMaxLength(option.max_length)
    return widget


def option_value(widget: QWidget) -> OptionValue:
    if isinstance(widget, QSpinBox):
        return widget.value()
    if isinstance(widget, QComboBox):
        return widget.currentData()
    return widget.text()


def profile_names(tr) -> dict[str, str]:
    return {
        "image": tr("Images"),
        "pdf": tr("PDF files"),
        "document": tr("Documents"),
        "sheet": tr("Tables"),
        "slides": tr("Presentations"),
        "video": tr("Video"),
        "audio": tr("Audio"),
        "archive": tr("Archives"),
    }


# --- wheel ------------------------------------------------------------------------


class WheelEditor(QWidget):
    """The wheel as it will look. Drag a segment onto another one to swap them."""

    selection_changed = Signal()
    order_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        size = 2 * (OUTER + MARGIN)
        self.setFixedSize(size, size)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.items: list = []
        self.caption = ""
        self.page = 0
        self.selected = -1  # index in items
        self._hover = -1
        self._pressed = -1

    def set_items(self, items: list, caption: str) -> None:
        self.items, self.caption = items, caption
        self.page = min(self.page, self.page_count() - 1)
        if self.selected >= len(items):
            self.selected = len(items) - 1
        self.update()
        self.selection_changed.emit()

    def page_count(self) -> int:
        return max(1, -(-len(self.items) // PAGE_SIZE))

    def visible_items(self) -> list:
        return self.items[self.page * PAGE_SIZE : (self.page + 1) * PAGE_SIZE]

    def turn(self, step: int) -> None:
        self.page = (self.page + step) % self.page_count()
        self._hover = -1
        self.update()

    def select(self, index: int) -> None:
        self.selected = index if 0 <= index < len(self.items) else -1
        if self.selected >= 0:
            self.page = self.selected // PAGE_SIZE
        self.update()
        self.selection_changed.emit()

    def move_selected(self, step: int) -> None:
        self.swap(self.selected, self.selected + step)

    def swap(self, first: int, second: int) -> None:
        count = len(self.items)
        if first == second or not (0 <= first < count and 0 <= second < count):
            return
        items = self.items
        items[first], items[second] = items[second], items[first]
        self.select(second)
        self.order_changed.emit()

    def _segment(self, position: QPointF) -> int:
        center = self.rect().center()
        dx, dy = position.x() - center.x(), position.y() - center.y()
        return segment_at(dx, dy, len(self.visible_items()))

    def mousePressEvent(self, event) -> None:
        segment = self._segment(event.position())
        self._pressed = self.page * PAGE_SIZE + segment if segment >= 0 else -1
        self.select(self._pressed)

    def mouseMoveEvent(self, event) -> None:
        self._hover = self._segment(event.position())
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        segment = self._segment(event.position())
        if segment >= 0 and self._pressed >= 0:
            self.swap(self._pressed, self.page * PAGE_SIZE + segment)
        self._pressed = -1

    def leaveEvent(self, event) -> None:
        self._hover = -1
        self.update()

    def wheelEvent(self, event) -> None:
        self.turn(-1 if event.angleDelta().y() > 0 else 1)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.move_selected(-1 if key == Qt.Key.Key_Left else 1)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        paint_wheel(
            QPainter(self),
            QPointF(self.rect().center()),
            self.visible_items(),
            hover=self._hover,
            caption=self.caption,
            page=self.page,
            pages=self.page_count(),
            selected=self.selected - self.page * PAGE_SIZE,
        )


class WheelPage(Page):
    changed = Signal()

    def __init__(self, registry: FormatRegistry, config: WheelConfig) -> None:
        super().__init__(
            QObject().tr("Orbit"),
            QObject().tr(
                "Arrange what Orbit shows for every kind of file. Drag a segment "
                "onto another one to swap them; the wheel of the mouse turns the page."
            ),
            scroll=False,
        )
        self._registry, self.config = registry, config
        names = profile_names(self.tr)
        self.profile_list = QListWidget()
        self.profile_list.setFixedWidth(170)
        for profile in profiles.PROFILES:
            entry = QListWidgetItem(names[profile])
            entry.setData(Qt.ItemDataRole.UserRole, profile)
            self.profile_list.addItem(entry)
        self.editor = WheelEditor()
        self.left_button = QPushButton()
        self.right_button = QPushButton()
        set_icon(self.left_button, "left", theme.RED_LIGHT)
        set_icon(self.right_button, "right", theme.RED_LIGHT)
        self.remove_button = QPushButton(self.tr("Remove"))
        self.reset_button = QPushButton(self.tr("Reset"))
        self.left_button.clicked.connect(lambda: self.editor.move_selected(-1))
        self.right_button.clicked.connect(lambda: self.editor.move_selected(1))
        self.remove_button.clicked.connect(self.remove_selected)
        self.reset_button.clicked.connect(self.reset)
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.tr("Search"))
        self.search.setClearButtonEnabled(True)
        self.available = QListWidget()
        self.available.setMinimumWidth(150)
        self.add_button = QPushButton(self.tr("Add to Orbit"))
        self.add_button.clicked.connect(self.add_selected)

        buttons = QHBoxLayout()
        buttons.addStretch()
        for button in (self.left_button, self.remove_button, self.reset_button):
            buttons.addWidget(button)
        buttons.addWidget(self.right_button)
        buttons.addStretch()
        middle = QVBoxLayout()
        middle.addWidget(self.editor, alignment=Qt.AlignmentFlag.AlignHCenter)
        middle.addLayout(buttons)
        middle.addStretch()
        right = QVBoxLayout()
        right.addWidget(heading(self.tr("Not in Orbit")))
        right.addWidget(self.search)
        right.addWidget(self.available, stretch=1)
        right.addWidget(self.add_button)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(self.profile_list)
        row.addLayout(middle, stretch=1)
        row.addLayout(right)
        self.body.addLayout(row, stretch=1)

        self.profile_list.currentRowChanged.connect(lambda row: self.refresh(reset=True))
        self.search.textChanged.connect(self._fill_available)
        self.available.itemDoubleClicked.connect(lambda item: self.add_selected())
        self.available.itemSelectionChanged.connect(self._update_buttons)
        self.editor.selection_changed.connect(self._update_buttons)
        self.editor.order_changed.connect(self._store)
        self.profile_list.setCurrentRow(0)

    @property
    def profile(self) -> str:
        entry = self.profile_list.currentItem()
        return entry.data(Qt.ItemDataRole.UserRole) if entry else profiles.PROFILES[0]

    def keys(self) -> list[str]:
        stored = self.config.wheels.get(self.profile)
        default = profiles.default_items(self._registry, self.profile)
        keys = default if stored is None else stored
        return [key for key in keys if profiles.item_of(key, self._registry, self.config)]

    def refresh(self, reset: bool = False) -> None:
        if reset:
            self.editor.page, self.editor.selected = 0, -1
        items = [profiles.item_of(key, self._registry, self.config) for key in self.keys()]
        self.editor.set_items(items, profile_names(self.tr)[self.profile])
        self._fill_available()

    def _fill_available(self) -> None:
        used = set(self.keys())
        wanted = self.search.text().strip().lower()
        keys = [PRESET + p.id for p in self.config.presets if p.profile == self.profile]
        keys += profiles.default_items(self._registry, self.profile)
        self.available.clear()
        for key in keys:
            item = profiles.item_of(key, self._registry, self.config)
            if item is None or key in used:
                continue
            text = item.display_name + (f"  ·  {item.detail}" if item.detail else "")
            if wanted in text.lower():
                entry = QListWidgetItem(text)
                entry.setData(Qt.ItemDataRole.UserRole, key)
                self.available.addItem(entry)
        self._update_buttons()

    def _update_buttons(self) -> None:
        selected, count = self.editor.selected, len(self.editor.items)
        self.left_button.setEnabled(selected > 0)
        self.right_button.setEnabled(0 <= selected < count - 1)
        # An empty wheel would be useless, so the last segment stays.
        self.remove_button.setEnabled(selected >= 0 and count > 1)
        self.reset_button.setEnabled(self.profile in self.config.wheels)
        self.add_button.setEnabled(bool(self.available.selectedItems()) and count < MAX_ITEMS)

    def _store(self) -> None:
        # Segments of a currently missing engine are kept for when it is back.
        visible = [item.id for item in self.editor.items]
        stored = self.config.wheels.get(self.profile, [])
        hidden = [key for key in stored if not profiles.item_of(key, self._registry, self.config)]
        self.config.wheels[self.profile] = (visible + hidden)[:MAX_ITEMS]
        self._fill_available()
        self.changed.emit()

    def add_selected(self) -> None:
        entry = self.available.currentItem()
        if entry is None or len(self.editor.items) >= MAX_ITEMS:
            return
        key = entry.data(Qt.ItemDataRole.UserRole)
        # Next to the selected segment; otherwise in front, where it is seen.
        index = self.editor.selected + 1
        item = profiles.item_of(key, self._registry, self.config)
        self.editor.items.insert(index, item)
        self._store()
        self.editor.select(index)

    def remove_selected(self) -> None:
        if self.editor.selected < 0 or len(self.editor.items) < 2:
            return
        del self.editor.items[self.editor.selected]
        self._store()
        self.editor.set_items(self.editor.items, self.editor.caption)

    def reset(self) -> None:
        self.config.wheels.pop(self.profile, None)
        self.refresh(reset=True)
        self.changed.emit()


# --- presets ------------------------------------------------------------------------


class PresetsPage(Page):
    changed = Signal()

    def __init__(self, registry: FormatRegistry, config: WheelConfig) -> None:
        super().__init__(
            QObject().tr("Presets"),
            QObject().tr(
                "A preset is a format with your own settings, such as a small JPEG. It is put "
                "into Orbit like any other format."
            ),
            scroll=False,
        )
        self._registry, self.config = registry, config
        self._widgets: dict[str, QWidget] = {}
        self._loading = False
        self.list = QListWidget()
        self.list.setFixedWidth(240)
        self.new_button = QPushButton(self.tr("New preset"))
        self.delete_button = QPushButton(self.tr("Delete"))
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(MAX_NAME)
        self.profile_combo, self.target_combo = ComboBox(), ComboBox()
        for profile, name in profile_names(self.tr).items():
            self.profile_combo.addItem(name, profile)
        self.in_wheel = Switch(self.tr("Show in Orbit"))
        self.save_button = QPushButton(self.tr("Save"))
        self.save_button.setObjectName("primary")
        self._form = QFormLayout()
        self._form.setVerticalSpacing(10)
        self._form.addRow(self.tr("Name"), self.name_edit)
        self._form.addRow(self.tr("For files"), self.profile_combo)
        self._form.addRow(self.tr("Format"), self.target_combo)
        self._fixed_rows = self._form.rowCount()
        save_row = QHBoxLayout()
        save_row.addWidget(self.in_wheel)
        save_row.addStretch()
        save_row.addWidget(self.save_button)
        left = QVBoxLayout()
        left.addWidget(self.list, stretch=1)
        left.addWidget(self.new_button)
        left.addWidget(self.delete_button)
        right = QVBoxLayout()
        right.addWidget(card(self._form, save_row))
        right.addStretch()
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addLayout(left)
        row.addLayout(right, stretch=1)
        self.body.addLayout(row, stretch=1)

        self.list.currentRowChanged.connect(lambda index: self._load())
        self.new_button.clicked.connect(self.start_new)
        self.delete_button.clicked.connect(self.delete_current)
        self.save_button.clicked.connect(self.save)
        self.name_edit.textChanged.connect(self._update_buttons)
        self.profile_combo.currentIndexChanged.connect(lambda index: self._fill_targets(""))
        self.target_combo.currentIndexChanged.connect(lambda index: self._fill_options({}))
        self.refresh()

    def current(self) -> Preset | None:
        entry = self.list.currentItem()
        return self.config.preset(entry.data(Qt.ItemDataRole.UserRole)) if entry else None

    def refresh(self, select: str = "") -> None:
        self._loading = True
        self.list.clear()
        for preset in self.config.presets:
            entry = QListWidgetItem(preset.name)
            entry.setData(Qt.ItemDataRole.UserRole, preset.id)
            self.list.addItem(entry)
            if preset.id == select:
                self.list.setCurrentItem(entry)
        self._loading = False
        self._load()

    def start_new(self) -> None:
        self.list.setCurrentRow(-1)
        self._load()
        self.name_edit.setFocus()

    def _load(self) -> None:
        if self._loading:
            return
        preset = self.current()
        self._loading = True
        self.name_edit.setText(preset.name if preset else "")
        profile = preset.profile if preset else self.profile_combo.currentData()
        self.profile_combo.setCurrentIndex(max(0, self.profile_combo.findData(profile)))
        key = PRESET + preset.id if preset else ""
        self.in_wheel.setChecked(not preset or key in self.config.wheels.get(profile, []))
        self._loading = False
        self._fill_targets(preset.target if preset else "", preset.options if preset else {})

    def _fill_targets(self, target: str, options: dict | None = None) -> None:
        if self._loading:
            return
        self._loading = True
        self.target_combo.clear()
        for fmt in profiles.targets_of_profile(self._registry, self.profile_combo.currentData()):
            self.target_combo.addItem(fmt.display_name, fmt.id)
        self.target_combo.setCurrentIndex(max(0, self.target_combo.findData(target)))
        self._loading = False
        self._fill_options(options or {})

    def _fill_options(self, values: dict) -> None:
        if self._loading:
            return
        while self._form.rowCount() > self._fixed_rows:
            self._form.removeRow(self._fixed_rows)
        self._widgets = {}
        target = self.target_combo.currentData() or ""
        routes = profiles.routes_of_profile(
            self._registry, self.profile_combo.currentData(), target
        )
        for route in routes:
            for option in route.options:
                # "preset" only fills in the quality, which is set here directly.
                if option.name in self._widgets or option.name == "preset":
                    continue
                widget = option_widget(option, values.get(option.name), self.tr)
                self._widgets[option.name] = widget
                self._form.addRow(self.tr(option.label), widget)
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.delete_button.setEnabled(self.current() is not None)
        room = self.current() is not None or len(self.config.presets) < MAX_PRESETS
        self.save_button.setEnabled(
            bool(self.name_edit.text().strip()) and self.target_combo.count() > 0 and room
        )

    def save(self) -> None:
        old = self.current()
        preset = Preset(
            old.id if old else self.config.new_id(),
            self.name_edit.text().strip(),
            self.profile_combo.currentData(),
            self.target_combo.currentData(),
            {name: option_value(widget) for name, widget in self._widgets.items()},
        )
        if old:
            self.config.presets[self.config.presets.index(old)] = preset
        else:
            self.config.presets.append(preset)
        key = PRESET + preset.id
        for profile, items in self.config.wheels.items():
            if key in items and (profile != preset.profile or not self.in_wheel.isChecked()):
                items.remove(key)
        if self.in_wheel.isChecked():
            default = profiles.default_items(self._registry, preset.profile)
            items = self.config.wheels.setdefault(preset.profile, default)
            if key not in items:
                items.insert(0, key)
                del items[MAX_ITEMS:]
        self.refresh(preset.id)
        self.changed.emit()

    def delete_current(self) -> None:
        if preset := self.current():
            self.config.remove_preset(preset.id)
            self.refresh()
            self.changed.emit()


# --- keys, theme, general -------------------------------------------------------------


class HotkeyEdit(QKeySequenceEdit):
    """Windows would deliver the registered combination to us, never to the key field, so
    the owner switches it off while the field has the focus."""

    recording = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setMaximumSequenceLength(1)
        self.installEventFilter(self)
        for child in self.findChildren(QLineEdit):
            child.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.recording.emit(event.type() == QEvent.Type.FocusIn)
        return super().eventFilter(watched, event)

    def text(self) -> str:
        return self.keySequence().toString(QKeySequence.SequenceFormat.PortableText)


class ShortcutsPage(Page):
    submitted = Signal(str)

    def __init__(self) -> None:
        super().__init__(QObject().tr("Shortcuts"))
        choices = [("Ctrl", "Ctrl"), ("Shift", "Shift"), ("keys", self.tr("Own keys"))]
        choices.append((OFF, self.tr("Off")))
        self.mode = Segmented(choices, DEFAULT_HOTKEY)
        self.mode.chosen.connect(self._choose_mode)
        self.edit = HotkeyEdit()
        self.save_button = QPushButton(self.tr("Save"))
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(lambda: self.submitted.emit(self.edit.text()))
        self.status = muted("")
        self.keys_row = QWidget()
        row = QHBoxLayout(self.keys_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.edit, stretch=1)
        row.addWidget(self.save_button)
        self.tap_hint = muted(
            self.tr(
                "Select files in Explorer and tap the key, or hold files with the mouse and press "
                "it. It works only while Explorer or the desktop is in front, and not together "
                "with other keys, so Ctrl+C and clicks with Shift stay as they are."
            )
        )
        self.keys_hint = muted(
            self.tr(
                "Click the field and press the new keys. Ctrl, Alt or Win plus a key, or "
                "a single key F1–F11 (handy while dragging files)."
            )
        )
        self.body.addWidget(
            card(
                setting(self.tr("Key that opens Orbit"), "", self.mode),
                self.keys_row,
                self.tap_hint,
                self.keys_hint,
                self.status,
            )
        )
        self._show_mode()
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        for line, (keys, text) in enumerate(
            (
                ("1 – 8", self.tr("Choose a segment")),
                ("← →  Enter", self.tr("Walk around Orbit and choose")),
                ("Tab", self.tr("Next page (or the mouse wheel)")),
                ("Esc", self.tr("Close Orbit")),
            )
        ):
            key = QLabel(keys)
            key.setObjectName("heading")
            grid.addWidget(key, line, 0)
            grid.addWidget(QLabel(text), line, 1)
        grid.setColumnStretch(1, 1)
        self.body.addWidget(card(heading(self.tr("While Orbit is open")), grid))
        self.body.addStretch()

    def _show_mode(self) -> None:
        mode = self.mode.value()
        self.keys_row.setVisible(mode == "keys")
        self.keys_hint.setVisible(mode == "keys")
        self.tap_hint.setVisible(mode in TAP_KEYS)

    def _choose_mode(self, mode: str) -> None:
        self._show_mode()
        if mode != "keys":
            self.submitted.emit(mode)

    def show_state(self, hotkey: str, working: bool) -> None:
        if hotkey in TAP_KEYS or hotkey == OFF:
            self.mode.set_value(hotkey)
        else:
            self.mode.set_value("keys")
            self.edit.setKeySequence(QKeySequence(hotkey))
        self._show_mode()
        if hotkey == OFF:
            text = self.tr(
                "No key opens Orbit, and Forma does not listen to the keyboard. Files can still "
                "be converted in this window."
            )
        elif working:
            text = self.tr("{0} opens Orbit.").format(hotkey)
        else:
            text = self.tr("{0} is not available.").format(hotkey)
        self.status.setText(text)


class ThemePage(Page):
    chosen = Signal(str, str)

    def __init__(self, base: str, accent: str) -> None:
        super().__init__(QObject().tr("Theme"))
        self.base = base if base in theme.BASES else theme.DEFAULT_BASE
        self.accent = accent if accent in theme.ACCENTS else theme.DEFAULT_ACCENT
        bases = {
            "black": self.tr("Black"),
            "graphite": self.tr("Graphite"),
            "light": self.tr("Light"),
        }
        accents = {
            "red": self.tr("Red"),
            "orange": self.tr("Orange"),
            "pink": self.tr("Pink"),
            "violet": self.tr("Violet"),
            "blue": self.tr("Blue"),
            "green": self.tr("Green"),
        }
        self.base_buttons = self._choices(
            self.tr("Background"), bases, {k: v[0] for k, v in theme.BASES.items()}, self.base
        )
        self.accent_buttons = self._choices(
            self.tr("Colour"), accents, {k: v[0] for k, v in theme.ACCENTS.items()}, self.accent
        )
        self.body.addStretch()

    def _choices(self, title: str, names: dict, colors: dict, current: str) -> QButtonGroup:
        group = QButtonGroup(self)
        grid = QGridLayout()
        for index, (key, name) in enumerate(names.items()):
            button = QPushButton(name)
            button.setObjectName("choice")
            button.setCheckable(True)
            button.setChecked(key == current)
            button.setIcon(theme.swatch(colors[key]))
            button.setIconSize(QSize(20, 20))
            button.setProperty("key", key)
            group.addButton(button)
            grid.addWidget(button, index // 3, index % 3)
        group.buttonClicked.connect(self._choose)
        self.body.addWidget(card(heading(title), grid))
        return group

    def _choose(self) -> None:
        self.base = self.base_buttons.checkedButton().property("key")
        self.accent = self.accent_buttons.checkedButton().property("key")
        self.chosen.emit(self.base, self.accent)


class GeneralPage(Page):
    changed = Signal(str, object)  # name of the setting, new value
    autostart_chosen = Signal(bool)

    def __init__(self, settings: Settings) -> None:
        super().__init__(QObject().tr("Settings"))
        self._build_window(settings)  # first: the language must be easy to find
        self._build_files(settings)
        self._build_work(settings)
        self.body.addWidget(
            card(
                heading(self.tr("Privacy")),
                muted(
                    self.tr(
                        "Files never leave this computer: no upload, no account, no statistics. "
                        "Forma goes online only if you install an engine or open a link."
                    )
                ),
            )
        )
        self.body.addStretch()

    def _build_files(self, settings: Settings) -> None:
        self.originals = Segmented(
            [("", self.tr("Keep them")), ("recycle", self.tr("Move to Recycle Bin"))],
            settings.originals,
        )
        self.originals.chosen.connect(partial(self.changed.emit, "originals"))
        self.destination = Segmented(
            [
                ("", self.tr("Next to the original")),
                ("subfolder", self.tr("Subfolder")),
                ("folder", self.tr("One folder")),
            ],
            settings.destination,
        )
        self.destination.chosen.connect(self._choose_destination)
        self.folder_edit = QLineEdit(settings.folder)
        self.folder_edit.setReadOnly(True)
        browse = QPushButton(self.tr("Browse…"))
        browse.clicked.connect(self._browse)
        self.folder_row = QWidget()
        row = QHBoxLayout(self.folder_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.folder_edit, stretch=1)
        row.addWidget(browse)
        self.folder_row.setVisible(settings.destination == "folder")
        self.suffix_edit = QLineEdit(settings.suffix)
        self.suffix_edit.setMaxLength(30)
        self.suffix_edit.setFixedWidth(220)
        self.suffix_edit.setPlaceholderText(self.tr("For example: _new"))
        self.suffix_edit.editingFinished.connect(
            lambda: self.changed.emit("suffix", self.suffix_edit.text())
        )
        self.body.addWidget(
            card(
                heading(self.tr("Files")),
                setting(
                    self.tr("Originals after conversion"),
                    self.tr(
                        "The Recycle Bin is used only if one new file of the same kind replaces "
                        "the original without losses that Forma knows of. Otherwise the original "
                        "stays."
                    ),
                    self.originals,
                ),
                line(),
                setting(self.tr("Where to save"), "", self.destination),
                self.folder_row,
                line(),
                setting(
                    self.tr("Add to the name"),
                    self.tr("Existing files are never overwritten, whatever is set here."),
                    self.suffix_edit,
                ),
            )
        )

    def _build_work(self, settings: Settings) -> None:
        self.parallel = Segmented(
            [("", self.tr("Auto")), *((n, n) for n in ("1", "2", "4", "8"))], settings.parallel
        )
        self.parallel.chosen.connect(partial(self.changed.emit, "parallel"))
        self.notify_box = Switch()
        self.notify_box.setAccessibleName(self.tr("Notifications"))
        self.notify_box.setChecked(settings.notify)
        self.notify_box.toggled.connect(partial(self.changed.emit, "notify"))
        self.body.addWidget(
            card(
                heading(self.tr("Work")),
                setting(
                    self.tr("Conversions at the same time"),
                    self.tr("More is faster, but loads the computer more."),
                    self.parallel,
                ),
                line(),
                setting(
                    self.tr("Notifications"),
                    self.tr("Show a message when files were converted in the background."),
                    self.notify_box,
                ),
            )
        )

    def _build_window(self, settings: Settings) -> None:
        self.close_action = Segmented(
            [("", self.tr("Keep running")), ("quit", self.tr("Quit Forma"))],
            settings.close_action,
        )
        self.close_action.chosen.connect(partial(self.changed.emit, "close_action"))
        self.autostart_box = Switch()
        self.autostart_box.setAccessibleName(self.tr("Start with Windows"))
        self.autostart_box.setEnabled(False)  # until the background controller knows the state
        self.autostart_box.clicked.connect(self.autostart_chosen)
        self.language = ComboBox()
        self.language.setMinimumWidth(200)
        self.language.addItem(self.tr("Like Windows"), "")
        for code, (name, *_) in LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(max(0, self.language.findData(settings.language)))
        self.language.activated.connect(
            lambda index: self.changed.emit("language", self.language.itemData(index))
        )
        self.body.addWidget(
            card(
                heading(self.tr("Program")),
                setting(
                    self.tr("Language"),
                    "",
                    self.language,
                ),
                line(),
                setting(
                    self.tr("Close button"),
                    self.tr("Running in the background, Forma opens Orbit at any time."),
                    self.close_action,
                ),
                line(),
                setting(self.tr("Start with Windows"), "", self.autostart_box),
            )
        )

    def _choose_destination(self, value: str) -> None:
        if value == "folder" and not self.folder_edit.text() and not self._browse():
            self.destination.set_value("")
            value = ""
        self.folder_row.setVisible(value == "folder")
        self.changed.emit("destination", value)

    def _browse(self) -> bool:
        title = self.tr("Choose Output Folder")
        folder = QFileDialog.getExistingDirectory(self, title, self.folder_edit.text())
        if folder:
            self.folder_edit.setText(str(Path(folder)))
            self.changed.emit("folder", str(Path(folder)))
        return bool(folder)


# --- engines --------------------------------------------------------------------------


class _InstallSignals(QObject):
    progress = Signal(float)
    finished = Signal(str)  # "" or the error


class _InstallTask(QRunnable):
    def __init__(self) -> None:
        super().__init__()
        self.signals = _InstallSignals()
        self.stop = threading.Event()
        self.setAutoDelete(False)

    def run(self) -> None:
        shown = [-1]

        def report(fraction: float) -> None:
            if (percent := int(fraction * 100)) != shown[0]:
                shown[0] = percent
                self.signals.progress.emit(fraction)

        error = ""
        try:
            engines.install(progress=report, cancelled=self.stop.is_set)
        except engines.InstallCancelled:
            error = "cancelled"
        except engines.InstallError as exc:
            error = str(exc)
        except Exception:
            engines.logger.exception("Installing the engine failed")
            error = "The download or installation failed. Check the connection and disk."
        self.signals.finished.emit(error)


class EnginesPage(Page):
    changed = Signal()  # look for the engines again

    def __init__(self) -> None:
        super().__init__(
            QObject().tr("Engines"),
            QObject().tr("Images, PDF, text, tables and archives work without any extra program."),
        )
        self._task: _InstallTask | None = None
        self._pool = QThreadPool(self)
        self.ffmpeg_state, self.office_state = QLabel(), QLabel()
        self.install_button = QPushButton(self.tr("Install (78 MB)"))
        self.cancel_button = QPushButton(self.tr("Cancel"))
        self.remove_button = QPushButton(self.tr("Delete"))
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.message = muted("")
        ffmpeg_row = QHBoxLayout()
        ffmpeg_row.addWidget(heading("FFmpeg"))
        ffmpeg_row.addStretch()
        for widget in (self.install_button, self.cancel_button, self.remove_button):
            ffmpeg_row.addWidget(widget)
        self.body.addWidget(
            card(
                ffmpeg_row,
                self.ffmpeg_state,
                muted(
                    self.tr(
                        "Video and audio, including sound taken from a video. Downloaded from "
                        "GitHub into Forma's own folder; the file is checked before it is used."
                    )
                ),
                self.progress,
                self.message,
            )
        )
        self.office_possible = office_possible()
        site = QPushButton(self.tr("Website"))
        site.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://www.libreoffice.org/download/"))
        )
        again = QPushButton(self.tr("Check again"))
        again.clicked.connect(self.changed)
        self.github_button = QPushButton(self.tr("Version from GitHub"))
        self.github_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES)))
        office_row = QHBoxLayout()
        office_row.addWidget(heading("LibreOffice"))
        office_row.addStretch()
        if self.office_possible:
            office_row.addWidget(site)
            office_row.addWidget(again)
            about_office = self.tr(
                "Word, Excel and PowerPoint files with their original layout. It runs in "
                "a sandbox without network and without access to your files."
            )
        else:  # the Microsoft Store version, see libreoffice.office_possible()
            office_row.addWidget(self.github_button)
            about_office = self.tr(
                "Word, Excel and PowerPoint files need a protected environment that does not "
                "work inside a Microsoft Store app yet. The version of Forma from GitHub "
                "converts them."
            )
        self.body.addWidget(card(office_row, self.office_state, muted(about_office)))
        self.body.addStretch()
        self.install_button.clicked.connect(self.install)
        self.cancel_button.clicked.connect(self.cancel)
        self.remove_button.clicked.connect(self.remove)
        self._show_running(False)

    def show_state(self, ffmpeg: str | None, office: str | None, office_found: str) -> None:
        self._set(self.ffmpeg_state, ffmpeg, self.tr("Not installed"))
        missing = self.tr("Not installed")
        if office_found:
            missing = self.tr("Version {0} is not supported, {1}x is needed.").format(
                office_found, SUPPORTED_VERSION
            )
        if not self.office_possible:
            missing = self.tr("Not in the Microsoft Store version")
        self._set(self.office_state, office, missing)
        own = engines.ffmpeg_dir().exists()
        self.install_button.setVisible(not ffmpeg and self._task is None)
        self.remove_button.setVisible(own and self._task is None)

    def _set(self, label: QLabel, version: str | None, missing: str) -> None:
        label.setText(self.tr("Ready: {0}").format(version) if version else missing)
        label.setObjectName("good" if version else "bad")
        label.style().unpolish(label)
        label.style().polish(label)

    def _show_running(self, running: bool) -> None:
        self.progress.setVisible(running)
        self.cancel_button.setVisible(running)
        self.install_button.setVisible(not running)
        self.message.setVisible(bool(self.message.text()))

    def install(self) -> None:
        if self._task is not None:
            return
        self._task = _InstallTask()
        self._task.signals.progress.connect(lambda value: self.progress.setValue(int(value * 100)))
        self._task.signals.finished.connect(self._finished)
        self.progress.setValue(0)
        self.message.setText("")
        self._show_running(True)
        self._pool.start(self._task)

    def cancel(self) -> None:
        if self._task is not None:
            self._task.stop.set()

    def is_installing(self) -> bool:
        return self._task is not None

    def stop(self, timeout_ms: int = 5000) -> None:
        self.cancel()
        self._pool.waitForDone(timeout_ms)

    def _finished(self, error: str) -> None:
        self._task = None
        self.message.setText("" if error in ("", "cancelled") else self.tr(error))
        self._show_running(False)
        self.changed.emit()

    def remove(self) -> None:
        try:
            engines.uninstall_ffmpeg()
            self.message.setText("")
        except OSError:
            self.message.setText(self.tr("FFmpeg is in use. Try again after the conversions."))
        self.message.setVisible(bool(self.message.text()))
        self.changed.emit()


# --- about ----------------------------------------------------------------------------


class AboutPage(Page):
    def __init__(self) -> None:
        super().__init__(QObject().tr("About"))
        github = QPushButton("GitHub")
        github.clicked.connect(partial(self._open, GITHUB_URL))
        self.sponsor_button = support_button(self.tr("Support the project"))
        log = QPushButton(self.tr("Log folder"))
        log.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(paths.log_dir()))))
        )
        row = QHBoxLayout()
        for button in (github, self.sponsor_button, log):
            row.addWidget(button)
        row.addStretch()
        self.body.addWidget(
            card(
                heading(f"Forma {__version__}"),
                muted(self.tr("Converts files on this computer, quickly and privately.")),
                row,
            )
        )
        self.body.addWidget(
            card(
                heading(self.tr("License")),
                muted(
                    self.tr(
                        "PolyForm Noncommercial 1.0.0: free for personal and other noncommercial "
                        "use. Selling it or using it in a business needs the author's permission."
                    )
                ),
            )
        )
        self.body.addWidget(
            card(
                heading(self.tr("Made with")),
                muted(
                    "Qt / PySide6 (LGPL) · Pillow (MIT-CMU) · PDFium / pypdfium2 (BSD, Apache) · "
                    "mammoth (BSD) · openpyxl (MIT) · FFmpeg (LGPL) · LibreOffice (MPL)"
                ),
            )
        )
        self.body.addStretch()

    @staticmethod
    def _open(url: str) -> None:
        if url:
            QDesktopServices.openUrl(QUrl(url))
