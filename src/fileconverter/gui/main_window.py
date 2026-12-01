"""The application's main window: file list, target format, output folder, Convert."""

import contextlib
import ctypes
import dataclasses
import itertools
import logging
import os
import re
from collections.abc import Iterable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QByteArray, QFile, QSignalBlocker, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from fileconverter.core.errors import ConversionError
from fileconverter.core.formats import Format, FormatFamily
from fileconverter.core.models import (
    ChoiceOption,
    ConversionRequest,
    ConversionResult,
    IntOption,
    JobStatus,
    OptionValue,
    Route,
)
from fileconverter.core.output_paths import PlannedOutput, plan_output_stems
from fileconverter.core.registry import FormatRegistry
from fileconverter.gui import i18n, theme
from fileconverter.gui.job_model import Column, JobTableModel
from fileconverter.gui.pages import (
    GITHUB_URL,
    AboutPage,
    EnginesPage,
    GeneralPage,
    PresetsPage,
    ShortcutsPage,
    ThemePage,
    WheelPage,
    line,
    support_button,
)
from fileconverter.gui.profiles import Preset, WheelConfig, profile_of, request_options
from fileconverter.gui.titlebar import FramelessMainWindow
from fileconverter.gui.widgets import ComboBox, DropZone, Switch, set_icon
from fileconverter.gui.worker import ConversionWorker
from fileconverter.infrastructure.settings import Settings, SettingsStore
from fileconverter.services import originals
from fileconverter.services.jobs import ACTIVE_STATES, CancelOutcome, Job, JobQueue, JobState

logger = logging.getLogger(__name__)

# Image conversions are CPU- and memory-bound; a few in parallel is plenty.
DEFAULT_MAX_PARALLEL_JOBS = max(1, min(4, os.cpu_count() or 1))
# How long closing the window waits for running jobs to reach a cancellation point.
DEFAULT_SHUTDOWN_TIMEOUT_MS = 10_000
# The list must not grow forever while the program runs in the background for weeks.
MAX_FINISHED_JOBS = 200

RESULT_STATES = {
    JobStatus.SUCCEEDED: JobState.SUCCEEDED,
    JobStatus.FAILED: JobState.FAILED,
    JobStatus.CANCELLED: JobState.CANCELLED,
}


class MainWindow(FramelessMainWindow):
    batch_finished = Signal(int, int)  # converted, failed (since the queue was last idle)
    engines_changed = Signal()
    rebuilt = Signal()  # all pages were created again in another language
    theme_chosen = Signal(str, str)
    closed = Signal()  # really closed, not just hidden in the tray

    def __init__(
        self,
        registry: FormatRegistry,
        settings_store: SettingsStore | None = None,
        max_parallel_jobs: int = DEFAULT_MAX_PARALLEL_JOBS,
        shutdown_timeout_ms: int = DEFAULT_SHUTDOWN_TIMEOUT_MS,
    ) -> None:
        super().__init__()
        self._registry = registry
        self._settings_store = settings_store
        self._model = JobTableModel(self)
        self._queue = JobQueue(max_parallel_jobs)
        self._default_parallel = max_parallel_jobs
        # Originals that may go to the Recycle Bin, as they were when the job was queued.
        self._recycle: dict[int, originals.Snapshot | None] = {}
        # The queue decides when a job starts, so the pool never needs to queue work itself.
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(max_parallel_jobs)
        # Keeps each worker (and its signals object) alive until its job has finished.
        self._workers: dict[int, ConversionWorker] = {}
        self._job_ids = itertools.count(1)
        self._preferred_target: str | None = None  # last target the user picked
        self._applying_preset = False  # see _apply_preset

        # Set by the application when a tray icon exists: closing then only hides the window.
        self.keep_in_background = False
        self._batch = [0, 0]  # converted, failed
        self.settings = settings_store.load() if settings_store else Settings()
        self.wheel = WheelConfig.parse(self.settings.wheel)

        self._shutting_down = False
        self._close_allowed = False
        self._shutdown_timer = QTimer(self)
        self._shutdown_timer.setSingleShot(True)
        self._shutdown_timer.setInterval(shutdown_timeout_ms)
        self._shutdown_timer.timeout.connect(self._finish_shutdown)

        self.setWindowTitle("Forma")
        self.setAcceptDrops(True)
        self.resize(1180, 720)
        self._engines_state: tuple = (None, None, "")
        # A row's state change (e.g. Running -> Done) can change which buttons apply.
        self._model.dataChanged.connect(lambda: self._update_buttons())
        status = self.statusBar()
        status.setSizeGripEnabled(False)
        status.hide()  # shown only while it has something to say
        status.messageChanged.connect(lambda text: status.setVisible(bool(text)))
        self._build_ui()
        self._restore_settings()
        self._refresh_target_choice()
        self._update_buttons()

    # --- layout -------------------------------------------------------------

    def _build_ui(self) -> None:
        self.add_button = QPushButton(self.tr("Add Files…"))
        self.remove_button = QPushButton(self.tr("Remove Selected"))
        self.cancel_button = QPushButton(self.tr("Cancel Selected"))
        self.combine_button = QPushButton(self.tr("Combine into One PDF"))
        self.combine_button.setToolTip(
            self.tr("Merge the selected images and PDFs, in list order, into a single PDF file.")
        )
        self.add_button.clicked.connect(self._choose_files)
        self.remove_button.clicked.connect(self._remove_selected)
        self.cancel_button.clicked.connect(self.cancel_selected)
        self.combine_button.clicked.connect(self.combine_selected_into_pdf)
        self.retry_button = QPushButton(self.tr("Retry Failed"))
        self.retry_button.setToolTip(
            self.tr(
                "Run the selected failed jobs again (all failed jobs if none is selected), "
                "with the same settings and output folder. Successful and cancelled jobs "
                "are not rerun."
            )
        )
        self.retry_button.clicked.connect(self.retry_failed)

        self.clear_button = QPushButton(self.tr("Clear Finished"))
        self.clear_button.clicked.connect(self.clear_finished)
        for button in (
            self.remove_button,
            self.cancel_button,
            self.retry_button,
            self.combine_button,
            self.clear_button,
        ):
            button.setObjectName("flat")

        title = QLabel(self.tr("Convert files"))
        title.setObjectName("title")
        top_row = QHBoxLayout()
        top_row.addWidget(title)
        top_row.addStretch()
        top_row.addWidget(self.add_button)
        # Only the actions that apply to the list or the selection are shown.
        action_row = QHBoxLayout()
        action_row.setSpacing(2)
        for button in (
            self.remove_button,
            self.cancel_button,
            self.retry_button,
            self.combine_button,
            self.clear_button,
        ):
            action_row.addWidget(button)
        action_row.addStretch()

        self.table = QTableView()
        self.table.setModel(self._model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.drop_zone = DropZone()
        self.drop_zone.clicked.connect(self._choose_files)
        self._stack = QStackedWidget()
        self._stack.addWidget(self.drop_zone)
        self._stack.addWidget(self.table)
        header = self.table.horizontalHeader()
        for column in (Column.FILE, Column.TARGET, Column.STATUS):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setHighlightSections(False)
        self.table.selectionModel().selectionChanged.connect(self._on_selection_changed)

        self.target_combo = ComboBox()
        self.target_combo.setPlaceholderText(self.tr("Choose…"))
        self.target_combo.setMinimumContentsLength(8)
        self.target_combo.activated.connect(self._apply_target)

        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText(self.tr("Same folder as each file"))
        self.output_edit.setClearButtonEnabled(True)
        self.browse_button = QPushButton(self.tr("Browse…"))
        self.browse_button.clicked.connect(self._choose_output_dir)

        options_row = QHBoxLayout()
        options_row.addWidget(QLabel(self.tr("Convert to:")))
        options_row.addWidget(self.target_combo)
        options_row.addSpacing(16)
        options_row.addWidget(QLabel(self.tr("Output folder:")))
        options_row.addWidget(self.output_edit, stretch=1)
        options_row.addWidget(self.browse_button)

        # Options of the chosen conversion (pages, resolution, worksheet, quality, ...),
        # rebuilt from Route.options whenever the selection or target changes.
        self.route_options = QWidget()
        self._route_options_layout = QHBoxLayout(self.route_options)
        self._route_options_layout.setContentsMargins(0, 0, 0, 0)
        self.option_widgets: dict[str, QSpinBox | QLineEdit | QComboBox] = {}
        self.route_note = QLabel()
        self.route_note.setWordWrap(True)
        self.route_note.setObjectName("muted")

        # The one application-wide privacy setting; read at Convert time, so changing it
        # applies to the next conversions without a restart.
        self.preserve_metadata_box = Switch(
            self.tr("Preserve metadata (may include personal information)")
        )
        metadata_help = self.tr(
            "When disabled, Forma attempts to remove transferable metadata during "
            "conversion. Some format-specific information may remain."
        )
        self.preserve_metadata_box.setToolTip(metadata_help)
        self.preserve_metadata_box.toggled.connect(self._save_settings)
        self.metadata_help = QLabel(metadata_help, self.preserve_metadata_box)
        self.metadata_help.hide()  # shown as the tooltip of the checkbox

        self.convert_button = QPushButton(self.tr("Convert"))
        self.convert_button.setObjectName("primary")
        self.convert_button.setDefault(True)
        self.convert_button.clicked.connect(self.start_conversion)
        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self.preserve_metadata_box)
        bottom_row.addStretch()
        bottom_row.addWidget(self.convert_button)

        panel = QWidget()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 14, 16, 14)
        panel_layout.setSpacing(10)
        panel_layout.addLayout(options_row)
        panel_layout.addWidget(self.route_options)
        panel_layout.addWidget(self.route_note)
        panel_layout.addLayout(bottom_row)

        home = QWidget()
        home.setObjectName("page")
        layout = QVBoxLayout(home)
        layout.setContentsMargins(26, 20, 26, 8)
        layout.setSpacing(10)
        layout.addLayout(top_row)
        layout.addWidget(self._stack, stretch=1)
        layout.addLayout(action_row)
        layout.addWidget(panel)
        self._build_pages(home)

    def _build_pages(self, home: QWidget) -> None:
        self.wheel_page = WheelPage(self._registry, self.wheel)
        self.presets_page = PresetsPage(self._registry, self.wheel)
        self.shortcuts_page = ShortcutsPage()
        self.theme_page = ThemePage(self.settings.theme, self.settings.accent)
        self.engines_page = EnginesPage()
        self.general_page = GeneralPage(self.settings)
        self.about_page = AboutPage()
        self.wheel_page.changed.connect(self._save_wheel)
        self.presets_page.changed.connect(self._save_wheel)
        self.presets_page.changed.connect(self.wheel_page.refresh)
        self.theme_page.chosen.connect(self._choose_theme)
        self.engines_page.changed.connect(self.engines_changed)
        self.general_page.changed.connect(self._change_setting)
        self.pages = QStackedWidget()
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(212)
        column = QVBoxLayout(sidebar)
        column.setContentsMargins(0, 14, 0, 14)
        column.setSpacing(3)
        self.nav: dict[str, QPushButton] = {}
        group = QButtonGroup(sidebar)
        for name, text, page in (
            ("home", self.tr("Home"), home),
            ("wheel", self.tr("Orbit"), self.wheel_page),
            ("presets", self.tr("Presets"), self.presets_page),
            ("shortcuts", self.tr("Shortcuts"), self.shortcuts_page),
            ("theme", self.tr("Theme"), self.theme_page),
            ("engines", self.tr("Engines"), self.engines_page),
            ("general", self.tr("Settings"), self.general_page),
            ("about", self.tr("About"), self.about_page),
        ):
            button = QPushButton(text)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(partial(self.show_page, name))
            group.addButton(button)
            self.nav[name] = button
            if name == "general":
                column.addSpacing(6)
                column.addWidget(line())
                column.addSpacing(6)
            column.addWidget(button)
            self.pages.addWidget(page)
        column.addStretch()
        self.github_button = QPushButton("GitHub")
        self.support_button = support_button(self.tr("Support"))
        for button in (self.github_button, self.support_button):
            button.setObjectName("nav")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            column.addWidget(button)
        self.github_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_URL)))
        central = QWidget()
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(sidebar)
        row.addWidget(self.pages, stretch=1)
        self.setCentralWidget(central)
        self._paint_sidebar()
        self.show_page("home")

    def _paint_sidebar(self) -> None:
        for name, button in self.nav.items():
            set_icon(button, name, theme.MUTED, theme.RED_LIGHT)
        set_icon(self.github_button, "link", theme.MUTED)
        set_icon(self.support_button, "heart", theme.RED_LIGHT)
        set_icon(self.about_page.sponsor_button, "heart", theme.RED_LIGHT)
        set_icon(self.add_button, "plus", theme.RED_LIGHT)
        self.titlebar.sync()

    def show_page(self, name: str, *_args) -> None:
        self.nav[name].setChecked(True)
        self.pages.setCurrentIndex(list(self.nav).index(name))

    def _choose_theme(self, base: str, accent: str) -> None:
        self.update_settings(theme=base, accent=accent)
        self.theme_chosen.emit(base, accent)
        self._paint_sidebar()

    def _change_setting(self, name: str, value) -> None:
        self.update_settings(**{name: value})
        if name == "parallel":
            self._apply_parallel()
            self._start_jobs()
        elif name == "language":
            # Later: the page that sent the signal is replaced.
            QTimer.singleShot(0, self.change_language)
        elif name in ("destination", "folder"):
            self._show_destination()

    def show_engines(self, ffmpeg: str | None, office: str | None, office_found: str) -> None:
        self._engines_state = (ffmpeg, office, office_found)
        self.engines_page.show_state(*self._engines_state)

    def change_language(self) -> None:
        """Create every page again in the chosen language. Jobs, also running ones, stay."""
        if self._shutting_down:
            return
        if self.engines_page.is_installing():
            # The page owns the download; its end brings us back here.
            self.engines_page.changed.connect(
                lambda: QTimer.singleShot(0, self.change_language)  # this page goes away then
            )
            return
        i18n.install(self.settings.language)
        self.theme_chosen.emit(self.settings.theme, self.settings.accent)  # other fonts
        page = next(name for name, button in self.nav.items() if button.isChecked())
        hidden = [name for name, button in self.nav.items() if button.isHidden()]
        output = self.output_edit.text()
        old = self.takeCentralWidget()
        old.hide()
        self.titlebar.retranslate()
        self._build_ui()
        old.deleteLater()
        self.output_edit.setText(output)
        with QSignalBlocker(self.preserve_metadata_box):
            self.preserve_metadata_box.setChecked(self.settings.preserve_metadata)
        for name in hidden:
            self.nav[name].hide()
        self._show_destination()
        self.engines_page.show_state(*self._engines_state)
        self._model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(Column) - 1)
        self.statusBar().clearMessage()
        self._refresh_target_choice()
        self._update_buttons()
        self.show_page(page)
        self.rebuilt.emit()

    def _apply_parallel(self) -> None:
        if self.settings.parallel in ("1", "2", "4", "8"):
            count = int(self.settings.parallel)
        else:
            count = self._default_parallel
        self._queue.max_running = count
        self._pool.setMaxThreadCount(count)

    def _show_destination(self) -> None:
        text = self.tr("Same folder as each file")
        if self.settings.destination == "subfolder":
            text = self.tr("Subfolder “{0}”").format(self.tr("Converted"))
        elif self.settings.destination == "folder" and self.settings.folder:
            text = self.settings.folder
        self.output_edit.setPlaceholderText(text)

    def _output_dir_for(self, source: Path) -> Path:
        """Where the results go unless a folder is given on the Home page."""
        if self.settings.destination == "subfolder":
            return source.parent / self.tr("Converted")
        if self.settings.destination == "folder" and Path(self.settings.folder).is_absolute():
            return Path(self.settings.folder)
        return source.parent

    def _wanted_stem(self, source: Path) -> str:
        suffix = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", self.settings.suffix).rstrip(" .")
        return source.stem + suffix

    def _save_wheel(self) -> None:
        self.update_settings(wheel=self.wheel.dump())

    def refresh_formats(self) -> None:
        """The registry offers other conversions now (an engine was installed)."""
        self.wheel_page.refresh()
        self.presets_page.refresh()
        for job in list(self._model.jobs()):
            if job.state not in (JobState.READY, JobState.UNSUPPORTED) or job.extra_sources:
                continue
            fresh = self._make_job(job.source)
            row = self._model.row_of(job.id)
            same = any(target == job.target for target in fresh.targets)
            if job.state is JobState.READY and same:
                fresh.target, fresh.options = job.target, job.options
            self._model.remove_rows([row])
            self._model.insert_job(row, fresh)
        self._refresh_target_choice()
        self._update_buttons()

    # --- adding and removing files -----------------------------------------

    @property
    def model(self) -> JobTableModel:
        return self._model

    def add_files(self, paths: Iterable[Path]) -> None:
        if self._shutting_down:
            return
        # A file that is still waiting, queued or being converted is not added twice;
        # finished files may be added again to convert them once more.
        pending = {
            path
            for job in self._model.jobs()
            if job.state is JobState.READY or job.state in ACTIVE_STATES
            for path in (job.source, *job.extra_sources)
        }
        skipped = 0
        for path in paths:
            if path in pending:
                skipped += 1
                continue
            self._model.add_job(self._make_job(path))
            pending.add(path)
        if skipped:
            self.statusBar().showMessage(
                self.tr("{0} file(s) already in the list were not added again.").format(skipped)
            )
        self._refresh_target_choice()
        self._update_buttons()

    def _make_job(self, path: Path) -> Job:
        job_id = next(self._job_ids)
        if not path.is_file():
            problem = self.tr("Folders are not supported yet; add the files inside instead.")
            if not path.exists():
                problem = self.tr("The file does not exist.")
            return Job(job_id, path, state=JobState.UNSUPPORTED, problem=problem)
        try:
            source_format = self._registry.detect_format(path)
        except ConversionError as exc:
            return Job(job_id, path, state=JobState.UNSUPPORTED, problem=str(exc))

        targets = self._registry.targets_for(source_format.id)
        if not targets:
            # E.g. "needs FFmpeg, which was not found" - more useful than a generic text.
            problem = self._registry.unavailable_reason(source_format.id) or self.tr(
                "{0} files cannot be converted yet."
            ).format(source_format.display_name)
            return Job(job_id, path, state=JobState.UNSUPPORTED, problem=problem)
        target = next((t for t in targets if t.id == self._preferred_target), targets[0])
        return Job(job_id, path, targets, target, source_format=source_format)

    def _choose_files(self) -> None:
        def patterns(family: FormatFamily | None) -> str:
            return " ".join(
                f"*{extension}"
                for fmt in self._registry.formats()
                if fmt.can_be_source and (family is None or fmt.family is family)
                for extension in fmt.extensions
            )

        file_filter = ";;".join(
            [
                self.tr("All supported files ({0})").format(patterns(None)),
                self.tr("Images ({0})").format(patterns(FormatFamily.IMAGE)),
                self.tr("Video ({0})").format(patterns(FormatFamily.VIDEO)),
                self.tr("Audio ({0})").format(patterns(FormatFamily.AUDIO)),
                self.tr("Documents ({0})").format(patterns(FormatFamily.DOCUMENT)),
                self.tr("Archives ({0})").format(patterns(FormatFamily.ARCHIVE)),
                self.tr("All files (*)"),
            ]
        )
        names, _ = QFileDialog.getOpenFileNames(self, self.tr("Add Files"), "", file_filter)
        self.add_files(Path(name) for name in names)

    def _remove_selected(self) -> None:
        rows = []
        for row in self._selected_rows():
            job = self._model.job_at(row)
            if job.state is JobState.QUEUED:
                # Not started yet: take it out of the queue so that it never runs.
                if self._queue.cancel(job.id) is not CancelOutcome.REMOVED:
                    continue
            elif job.state in ACTIVE_STATES:
                continue  # running: use Cancel first
            rows.append(row)
        self._model.remove_rows(rows)
        self._refresh_target_choice()
        self._update_buttons()

    def clear_finished(self) -> None:
        """Remove finished rows from the list; files on disk are not touched."""
        done = (JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED, JobState.UNSUPPORTED)
        rows = [row for row, job in enumerate(self._model.jobs()) if job.state in done]
        self._model.remove_rows(rows)
        self._refresh_target_choice()
        self._update_buttons()

    def _forget_old_jobs(self) -> None:
        done = (JobState.SUCCEEDED, JobState.CANCELLED)
        rows = [row for row, job in enumerate(self._model.jobs()) if job.state in done]
        self._model.remove_rows(rows[: max(0, len(rows) - MAX_FINISHED_JOBS)])

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() and not self._shutting_down:
            event.setDropAction(Qt.DropAction.CopyAction)  # never move the user's originals
            event.accept()
            self.drop_zone.set_highlight(True)

    def dragLeaveEvent(self, event) -> None:
        self.drop_zone.set_highlight(False)

    def dropEvent(self, event: QDropEvent) -> None:
        self.drop_zone.set_highlight(False)
        urls = event.mimeData().urls()
        paths = [Path(url.toLocalFile()) for url in urls if url.isLocalFile()]
        if paths:
            self.show_page("home")
            self.add_files(paths)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    # --- target format ------------------------------------------------------

    def _rows_for_target_choice(self) -> list[int]:
        """Selected rows that can still be changed, or all such rows if none is selected."""
        rows = self._selected_rows() or range(self._model.rowCount())
        return [row for row in rows if self._model.job_at(row).state is JobState.READY]

    def _refresh_target_choice(self) -> None:
        """Offer only targets that every affected file supports."""
        jobs = [self._model.job_at(row) for row in self._rows_for_target_choice()]
        choices: list[Format] = []
        if jobs:
            common = set.intersection(*({t.id for t in job.targets} for job in jobs))
            choices = [fmt for fmt in self._registry.formats() if fmt.id in common]

        self.target_combo.clear()
        for fmt in choices:
            self.target_combo.addItem(fmt.display_name, fmt.id)
        current = {job.target.id for job in jobs if job.target}
        index = self.target_combo.findData(current.pop()) if len(current) == 1 else -1
        self.target_combo.setCurrentIndex(index)  # -1 shows the "Choose…" placeholder
        self.target_combo.setEnabled(bool(choices) and not self._shutting_down)
        self._refresh_route_options()

    def _apply_target(self, index: int) -> None:
        if index < 0:
            return  # nothing chosen (e.g. the list is empty)
        target = self._registry.get_format(self.target_combo.itemData(index))
        for row in self._rows_for_target_choice():
            self._model.update_job(self._model.job_at(row).id, target=target)
        self._preferred_target = target.id
        self._refresh_route_options()

    # --- conversion options -------------------------------------------------

    def _route_of(self, job: Job) -> Route | None:
        if job.source_format is None or job.target is None:
            return None
        try:
            return self._registry.find_route(job.source_format.id, job.target.id)[0]
        except ConversionError:
            return None

    def _refresh_route_options(self) -> None:
        """Show option fields only when every affected file uses the same conversion."""
        while self._route_options_layout.count():
            widget = self._route_options_layout.takeAt(0).widget()
            if widget is not None:
                widget.hide()  # deletion happens later
                widget.deleteLater()
        self.option_widgets = {}

        jobs = [self._model.job_at(row) for row in self._rows_for_target_choice()]
        routes = {self._route_of(job) for job in jobs}
        route = routes.pop() if len(routes) == 1 else None
        self.route_note.setText(" ".join(map(self.tr, route.notes)) if route else "")
        self.route_note.setHidden(not (route and route.notes))
        self.route_options.setHidden(not (route and route.options))
        if not (route and route.options):
            return

        values = jobs[0].options
        for option in route.options:
            if isinstance(option, IntOption):
                widget = QSpinBox()
                widget.setRange(option.minimum, option.maximum)
                widget.setValue(int(values.get(option.name, option.default)))
                widget.valueChanged.connect(partial(self._set_option, option.name))
            elif isinstance(option, ChoiceOption):
                widget = ComboBox()
                for value, label in option.choices:
                    widget.addItem(self.tr(label), value)
                widget.setCurrentIndex(widget.findData(values.get(option.name, option.default)))
                widget.setToolTip(self.tr(option.help))
                widget.currentIndexChanged.connect(
                    lambda index, combo=widget, name=option.name: self._set_option(
                        name, combo.itemData(index)
                    )
                )
            else:
                widget = QLineEdit(str(values.get(option.name, option.default)))
                widget.setPlaceholderText(self.tr(option.placeholder))
                widget.setMaxLength(option.max_length)
                widget.textChanged.connect(partial(self._set_option, option.name))
            self._route_options_layout.addWidget(
                QLabel(self.tr("{0}:").format(self.tr(option.label)))
            )
            self._route_options_layout.addWidget(widget)
            self.option_widgets[option.name] = widget
        self._route_options_layout.addStretch()
        self._link_presets(route)

    def _link_presets(self, route: Route) -> None:
        """A preset fills in the options it implies; editing one of them means Custom."""
        for preset in route.options:
            if not (isinstance(preset, ChoiceOption) and preset.implies):
                continue
            combo = self.option_widgets[preset.name]
            combo.currentIndexChanged.connect(partial(self._apply_preset, preset, combo))
            implied_names = {name for _, values in preset.implies for name, _ in values}
            for name in implied_names:
                widget = self.option_widgets.get(name)
                if isinstance(widget, QSpinBox):
                    widget.valueChanged.connect(partial(self._override_preset, preset, combo, name))

    def _apply_preset(self, preset: ChoiceOption, combo: QComboBox, index: int) -> None:
        self._applying_preset = True  # these changes come from the preset, not the user
        try:
            for name, value in preset.implied(combo.itemData(index)).items():
                widget = self.option_widgets.get(name)
                if isinstance(widget, QSpinBox):
                    widget.setValue(int(value))  # also stores the value via _set_option
        finally:
            self._applying_preset = False

    def _override_preset(
        self, preset: ChoiceOption, combo: QComboBox, name: str, value: int
    ) -> None:
        if self._applying_preset:
            return
        chosen = preset.implied(combo.currentData())
        if name in chosen and chosen[name] != value:
            # The user picked their own value: the preset no longer applies.
            custom = next(choice for choice, _ in preset.choices if not preset.implied(choice))
            combo.setCurrentIndex(combo.findData(custom))

    def _set_option(self, name: str, value: OptionValue) -> None:
        for row in self._rows_for_target_choice():
            job = self._model.job_at(row)
            self._model.update_job(job.id, options={**job.options, name: value})

    # --- combining images ---------------------------------------------------

    def _combinable_rows(self) -> list[int]:
        """Selected, not yet converted single files that can become PDF pages."""
        return [
            row
            for row in self._selected_rows()
            if (job := self._model.job_at(row)).state is JobState.READY
            and not job.extra_sources
            and job.source_format is not None
            and any(target.id == "pdf" for target in job.targets)
            and self._registry.find_route(job.source_format.id, "pdf")[0].multi_input
        ]

    def combine_selected_into_pdf(self) -> None:
        """Replace the selected images by one job that turns them into one PDF."""
        rows = self._combinable_rows()
        if len(rows) < 2 or self._shutting_down:
            return
        jobs = [self._model.job_at(row) for row in rows]
        pdf = self._registry.get_format("pdf")
        group = Job(
            next(self._job_ids),
            jobs[0].source,
            [pdf],
            pdf,
            source_format=jobs[0].source_format,
            extra_sources=tuple(job.source for job in jobs[1:]),
        )
        self._model.remove_rows(rows)
        self._model.insert_job(rows[0], group)
        self.table.selectRow(rows[0])
        self._refresh_target_choice()
        self._update_buttons()

    # --- output folder ------------------------------------------------------

    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, self.tr("Choose Output Folder"), self.output_edit.text()
        )
        if folder:
            self.output_edit.setText(str(Path(folder)))

    # --- running jobs -------------------------------------------------------

    def start_conversion(self) -> None:
        if self._shutting_down:
            return
        text = self.output_edit.text().strip()
        output_dir = Path(text) if text else None  # None: next to each source file
        if output_dir is not None and not (output_dir.is_absolute() and output_dir.is_dir()):
            QMessageBox.warning(
                self,
                self.tr("Output folder not found"),
                self.tr("The output folder does not exist:\n{0}").format(text),
            )
            return

        # Only READY jobs are picked, and queuing moves them out of READY, so pressing
        # Convert again can never schedule the same job twice.
        ready = [job for job in self._model.jobs() if job.state is JobState.READY and job.target]
        items = [
            (
                job,
                ConversionRequest(
                    job.source,
                    job.target.id,
                    output_dir or self._output_dir_for(job.source),
                    dict(job.options),
                    job.extra_sources,
                    preserve_metadata=self.preserve_metadata_box.isChecked(),
                ),
            )
            for job in ready
        ]
        self._enqueue(items)
        if ready:
            self.statusBar().showMessage(self.tr("Converting {0} file(s)…").format(len(ready)))
            self._save_settings()
        self._refresh_target_choice()
        self._update_buttons()

    def convert_now(
        self, paths: Iterable[Path], target_id: str, preset: Preset | None = None
    ) -> tuple[int, int]:
        """Convert files next to themselves, with default options, independently of the rest
        of the list. Returns (jobs started, files that cannot become this format)."""
        if self._shutting_down:
            return 0, 0
        self._forget_old_jobs()
        active = {job.source for job in self._model.jobs() if job.state in ACTIVE_STATES}
        items, rejected = [], 0
        for path in dict.fromkeys(paths):
            if path in active:
                continue  # already being converted: a second key press changes nothing
            job = self._make_job(path)
            target = next((fmt for fmt in job.targets if fmt.id == target_id), None)
            if target is None:
                rejected += 1
                continue
            job.target = target
            route = self._route_of(job)
            if preset and route:
                job.options = request_options(preset, route)
            self._model.add_job(job)
            request = ConversionRequest(
                path,
                target.id,
                self._output_dir_for(path),
                dict(job.options),
                preserve_metadata=self.preserve_metadata_box.isChecked(),
            )
            items.append((job, request))
        self._enqueue(items)
        self._refresh_target_choice()
        self._update_buttons()
        return len(items), rejected

    def _enqueue(self, items: list[tuple[Job, ConversionRequest]]) -> None:
        """Plan output file names and queue the jobs, in list order.

        Names are chosen now, not when each job finishes, so that jobs of one batch that
        would produce the same file name get predictable names: the earlier job in the
        list gets "photo.jpg", the next one "photo (1).jpg", whatever finishes first.
        """
        active = [
            job
            for job in self._model.jobs()
            if job.state in ACTIVE_STATES and job.request is not None
        ]
        stems = plan_output_stems(
            [self._planned_output(job, request) for job, request in items],
            reserved=[self._planned_output(job, job.request) for job in active],
        )
        for (job, request), stem in zip(items, stems, strict=True):
            request = dataclasses.replace(request, output_stem=stem)
            if request.output_dir != request.source.parent:
                with contextlib.suppress(OSError):  # the job itself reports the problem
                    request.output_dir.mkdir(exist_ok=True)
            if self.settings.originals == "recycle":
                self._recycle[job.id] = originals.Snapshot.of(request.source)
            self._model.set_state(job.id, JobState.QUEUED, request=request)
            self._queue.submit(job.id)
        self._start_jobs()

    def _planned_output(self, job: Job, request: ConversionRequest) -> PlannedOutput:
        target = self._registry.get_format(request.target_format)
        route = self._route_of(job)
        return PlannedOutput(
            request.output_dir,
            request.output_stem or self._wanted_stem(request.source),
            target.preferred_extension,
            check_disk=not (route and route.multi_output),
        )

    # --- retrying failed jobs -----------------------------------------------

    def _jobs_to_retry(self) -> list[Job]:
        """Selected failed jobs, or every failed job if no row is selected."""
        selected = [self._model.job_at(row) for row in self._selected_rows()]
        jobs = selected or self._model.jobs()
        return [job for job in jobs if job.can_retry]

    def retry_failed(self) -> None:
        """Run failed jobs again as new attempts with their original request.

        The failed job stays in the list as history and is marked as retried, so it can
        never be started twice. Successful and cancelled jobs are never rerun.
        """
        if self._shutting_down:
            return
        items, problems = [], []
        for job in self._jobs_to_retry():
            if problem := self._retry_problem(job):
                problems.append(f"{job.source.name}: {problem}")
                continue
            attempt = Job(
                next(self._job_ids),
                job.source,
                job.targets,
                job.target,
                source_format=job.source_format,
                options=dict(job.options),
                extra_sources=job.extra_sources,
                attempt=job.attempt + 1,
            )
            self._model.update_job(job.id, retried=True)
            self._model.insert_job(self._model.row_of(job.id) + 1, attempt)
            # Same input, target, options, output folder and privacy choice; the output
            # name is planned again, so an earlier result is never touched.
            items.append((attempt, dataclasses.replace(job.request, output_stem=None)))
        if items:
            self._enqueue(items)
            self.statusBar().showMessage(self.tr("Retrying {0} failed job(s)…").format(len(items)))
        if problems:
            QMessageBox.warning(self, self.tr("Some jobs cannot be retried"), "\n".join(problems))
        self._refresh_target_choice()
        self._update_buttons()

    def _retry_problem(self, job: Job) -> str | None:
        """Why a failed job cannot run again now, or None."""
        request = job.request
        for path in request.sources:
            if not path.is_file():
                return self.tr("the file {0} no longer exists.").format(path)
        if not request.output_dir.is_dir():
            return self.tr("the output folder {0} no longer exists.").format(request.output_dir)
        try:
            source_format = self._registry.detect_format(request.source)
            self._registry.find_route(source_format.id, request.target_format)
        except ConversionError as exc:
            return str(exc)
        return None

    def _start_jobs(self) -> None:
        """Hand jobs to worker threads while the queue has free slots."""
        for job_id, cancel_event in self._queue.take_startable():
            worker = ConversionWorker(
                job_id, self._model.job(job_id).request, self._registry, cancel_event
            )
            worker.signals.progress.connect(self._on_job_progress)
            worker.signals.finished.connect(self._on_job_finished)
            self._workers[job_id] = worker
            self._model.set_state(job_id, JobState.RUNNING)
            self._pool.start(worker)

    def cancel_selected(self) -> None:
        for row in self._selected_rows():
            self._cancel_job(self._model.job_at(row).id)
        self._update_buttons()

    def _cancel_job(self, job_id: int) -> None:
        job = self._model.job(job_id)
        if job.state not in (JobState.QUEUED, JobState.RUNNING):
            return  # finished, not started, or already cancelling
        outcome = self._queue.cancel(job_id)
        if outcome is CancelOutcome.REMOVED:
            self._model.set_state(job_id, JobState.CANCELLED)
        elif outcome is CancelOutcome.REQUESTED:
            # The worker stops at its next checkpoint; the result arrives later.
            self._model.set_state(job_id, JobState.CANCELLING, cancel_requested=True)

    def _on_job_progress(self, job_id: int, fraction: float | None) -> None:
        self._model.update_job(job_id, progress=fraction)

    def _on_job_finished(self, job_id: int, result: ConversionResult) -> None:
        # Release the job's slot and worker first, so that even if recording the
        # result failed, the queue would keep going.
        self._queue.finished(job_id)
        self._workers.pop(job_id, None)
        try:
            self._model.set_state(job_id, RESULT_STATES[result.status], result=result)
            self._handle_original(job_id, result)
            self._batch[0] += result.status is JobStatus.SUCCEEDED
            self._batch[1] += result.status is JobStatus.FAILED
        finally:
            self._start_jobs()
            if self._queue.is_idle():
                batch, self._batch = self._batch, [0, 0]
                self.batch_finished.emit(*batch)
                self._show_summary()
                if self._shutting_down:
                    self._finish_shutdown()
            self._update_buttons()

    def _handle_original(self, job_id: int, result: ConversionResult) -> None:
        if job_id not in self._recycle:
            return
        before = self._recycle.pop(job_id)
        job = self._model.job(job_id)
        route = self._route_of(job)
        if result.status is not JobStatus.SUCCEEDED or route is None:
            return
        waiting = (JobState.READY, *ACTIVE_STATES)
        used = any(
            other.id != job_id and other.state in waiting and job.source in _sources(other)
            for other in self._model.jobs()
        )
        same_kind = profile_of(job.source_format) == profile_of(job.target)
        reason = originals.keep_reason(
            result, job.source_format, job.target, same_kind, route, before, used
        )
        if reason is None and not _move_to_recycle_bin(job.source):
            reason = "the Recycle Bin is not available"
        if reason is None:
            note = self.tr("The original is in the Recycle Bin.")
        else:
            note = self.tr("The original was kept.")
            logger.info("Kept the original of job %d: %s", job_id, reason)
        self._model.update_job(job_id, note=note)

    def _show_summary(self) -> None:
        # Failed attempts that were retried are history, not open failures.
        states = [job.state for job in self._model.jobs() if not job.retried]
        self.statusBar().showMessage(
            self.tr("Finished: {0} converted, {1} failed, {2} cancelled.").format(
                states.count(JobState.SUCCEEDED),
                states.count(JobState.FAILED),
                states.count(JobState.CANCELLED),
            )
        )

    def has_running_jobs(self) -> bool:
        return self._queue.running_count > 0

    # --- shutdown -----------------------------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:
        """Shutdown policy.

        * No active jobs: save settings and close.
        * Active jobs: ask the user. If confirmed, drop queued jobs, request cancellation
          of running ones, and close once they have stopped - without blocking the event
          loop. If a job does not reach a cancellation point within the timeout, close
          anyway; the caller (app.main) then decides how to end the process.
        """
        stay = self.keep_in_background and self.settings.close_action != "quit"
        if stay and not self._shutting_down and not self._close_allowed:
            self._save_settings()
            event.ignore()
            self.hide()
            return
        if self._close_allowed or self._queue.is_idle():
            self.engines_page.stop()
            self._save_settings()
            event.accept()
            self.closed.emit()
            return
        event.ignore()
        if self._shutting_down or not self._confirm_stop():
            return
        self._shutting_down = True
        for job in self._model.jobs():
            self._cancel_job(job.id)
        self.statusBar().showMessage(
            self.tr("Stopping conversions… The window will close when they have stopped.")
        )
        self._refresh_target_choice()
        self._update_buttons()
        if self._queue.is_idle():
            self._finish_shutdown()
        else:
            self._shutdown_timer.start()

    def quit_application(self) -> None:
        """Really close (tray menu), with the usual question about running jobs."""
        keep, self.keep_in_background = self.keep_in_background, False
        if not self.close() and not self._shutting_down:
            self.keep_in_background = keep  # the user chose to keep running

    def _confirm_stop(self) -> bool:
        answer = QMessageBox.question(
            self,
            self.tr("Conversions in progress"),
            self.tr("Some files are still being converted. Cancel them and close?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _finish_shutdown(self) -> None:
        if self._close_allowed:
            return
        self._shutdown_timer.stop()
        if self.has_running_jobs():
            logger.warning(
                "Closing with %d conversion(s) that did not stop within the timeout",
                self._queue.running_count,
            )
        self._close_allowed = True
        self.engines_page.stop()
        self.close()

    # --- settings -----------------------------------------------------------

    def _restore_settings(self) -> None:
        self._apply_parallel()
        self._show_destination()
        if self._settings_store is None:
            return
        settings = self.settings
        if settings.output_dir and Path(settings.output_dir).is_dir():
            self.output_edit.setText(settings.output_dir)
        if any(fmt.id == settings.preferred_target for fmt in self._registry.formats()):
            self._preferred_target = settings.preferred_target
        if settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(settings.window_geometry.encode("ascii")))
        # No toggled() signal here: it would save while the window is half restored.
        with QSignalBlocker(self.preserve_metadata_box):
            self.preserve_metadata_box.setChecked(settings.preserve_metadata)

    def _save_settings(self) -> None:
        if self._settings_store is None:
            return
        geometry = bytes(self.saveGeometry().toBase64().data()).decode("ascii")
        self.update_settings(
            output_dir=self.output_edit.text().strip(),
            preferred_target=self._preferred_target or "",
            window_geometry=geometry,
            preserve_metadata=self.preserve_metadata_box.isChecked(),
        )

    def update_settings(self, **changes) -> None:
        """Change some settings and keep the others."""
        self.settings = dataclasses.replace(self.settings, **changes)
        if self._settings_store is not None:
            self._settings_store.save(self.settings)

    # --- helpers ------------------------------------------------------------

    def _selected_rows(self) -> list[int]:
        return sorted(index.row() for index in self.table.selectionModel().selectedRows())

    def _on_selection_changed(self) -> None:
        self._refresh_target_choice()
        self._update_buttons()

    def _update_buttons(self) -> None:
        open_for_changes = not self._shutting_down
        self._stack.setCurrentIndex(1 if self._model.rowCount() else 0)
        selected = [self._model.job_at(row) for row in self._selected_rows()]
        self.add_button.setEnabled(open_for_changes)
        self.convert_button.setEnabled(
            open_for_changes
            and any(job.state is JobState.READY and job.target for job in self._model.jobs())
        )
        self.remove_button.setEnabled(
            open_for_changes
            and any(
                job.state not in ACTIVE_STATES or job.state is JobState.QUEUED for job in selected
            )
        )
        self.cancel_button.setEnabled(
            any(job.state in (JobState.QUEUED, JobState.RUNNING) for job in selected)
        )
        self.combine_button.setEnabled(open_for_changes and len(self._combinable_rows()) >= 2)
        self.retry_button.setEnabled(open_for_changes and bool(self._jobs_to_retry()))
        self.clear_button.setEnabled(
            open_for_changes
            and any(
                job.state in (JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED)
                or job.state is JobState.UNSUPPORTED
                for job in self._model.jobs()
            )
        )
        for button in (
            self.remove_button,
            self.cancel_button,
            self.retry_button,
            self.combine_button,
            self.clear_button,
        ):
            button.setVisible(button.isEnabled())


def _sources(job: Job) -> tuple[Path, ...]:
    return (job.source, *job.extra_sources)


def _drive_type(root: str) -> int:
    return ctypes.windll.kernel32.GetDriveTypeW(root)


def _move_to_recycle_bin(path: Path) -> bool:
    """Never deletes permanently: network and removable drives have no Recycle Bin, and Qt
    refuses the operation if Windows would delete the file instead."""
    if os.name == "nt":
        root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
        if _drive_type(root) != 3:  # fixed disk
            return False
    return QFile(str(path)).moveToTrash()
