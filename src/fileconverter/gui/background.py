"""Background mode: tray icon, global hotkey, radial menu, single running instance."""

import contextlib
import ctypes
import logging
import os
import sys
import time
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QMenu, QMessageBox, QSystemTrayIcon

from fileconverter.core.errors import ConversionError
from fileconverter.core.formats import Format
from fileconverter.core.registry import FormatRegistry
from fileconverter.gui.hotkey import OFF, GlobalHotkey, initial_hotkey, is_usable
from fileconverter.gui.icons import app_icon
from fileconverter.gui.main_window import MainWindow
from fileconverter.gui.profiles import PRESET, WheelConfig, wheel_items
from fileconverter.gui.radial_menu import RadialMenu, cursor_position, left_button_down
from fileconverter.gui.tap import TAP_KEYS
from fileconverter.gui.welcome import KeyStep, WelcomeDialog
from fileconverter.infrastructure import explorer, paths

logger = logging.getLogger(__name__)

INSTANCE_NAME = "FormaFileConverter"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
BACKGROUND_FLAG = "--background"
QUIT_FLAG = "--quit"


class SingleInstance(QObject):
    """One program per user. A second start only asks the first to show its window; the
    connection itself is the message, nothing that is sent is ever read or interpreted."""

    activated = Signal()
    quit_requested = Signal()  # by the installer, see request_quit()

    def __init__(self, name: str = INSTANCE_NAME) -> None:
        super().__init__()
        self._name = name
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(lambda: self._answer(self._server, self.activated))
        self._quit_server = QLocalServer(self)
        self._quit_server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._quit_server.newConnection.connect(
            lambda: self._answer(self._quit_server, self.quit_requested)
        )
        self._mutex = None

    def acquire(self) -> bool:
        """True for the first program. The named mutex decides: Windows creates it
        atomically, so of two programs started at the same moment exactly one gets it. A
        later one asks the first to show its window and returns False."""
        self._mutex, existed = _create_mutex(self._name)
        if existed:
            self._release_mutex()
            self._wake_first()
            return False
        for server, name in ((self._server, self._name), (self._quit_server, self._quit_name)):
            QLocalServer.removeServer(name)
            if not server.listen(name):
                logger.warning("Cannot listen for other instances: %s", server.errorString())
        return True

    def _wake_first(self) -> None:
        # Windows lets only the program the user has just started take the foreground.
        # This one gives that right away, so the first program can bring its window up.
        allow_foreground()
        deadline = time.monotonic() + WAKE_TIMEOUT_S  # the first may still be starting
        while True:
            socket = QLocalSocket()
            socket.connectToServer(self._name)
            if socket.waitForConnected(100):
                socket.disconnectFromServer()
                return
            if time.monotonic() > deadline:
                logger.warning("The running program did not answer")
                return
            time.sleep(0.1)

    def _release_mutex(self) -> None:
        if self._mutex:
            ctypes.windll.kernel32.CloseHandle(self._mutex)
            self._mutex = None

    @property
    def _quit_name(self) -> str:
        return f"{self._name}.quit"

    def request_quit(self) -> bool:
        """Ask the running program to close; False if there is none."""
        socket = QLocalSocket()
        socket.connectToServer(self._quit_name)
        if not socket.waitForConnected(500):
            return False
        socket.waitForDisconnected(2000)  # it has received the request
        return True

    @staticmethod
    def _answer(server: QLocalServer, signal) -> None:
        while (socket := server.nextPendingConnection()) is not None:
            socket.abort()
            socket.deleteLater()
        signal.emit()

    def close(self) -> None:
        self._server.close()
        self._quit_server.close()
        self._release_mutex()


WAKE_TIMEOUT_S = 5.0
_ERROR_ALREADY_EXISTS = 183
_ASFW_ANY = 0xFFFFFFFF


def _create_mutex(name: str):
    """(handle, existed). The mutex also tells the installer that Forma is running; it
    exists exactly as long as a process that holds it."""
    if os.name != "nt":
        return None, False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    ctypes.windll.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.CreateMutexW(None, False, name)
    return handle, ctypes.get_last_error() == _ERROR_ALREADY_EXISTS


def allow_foreground() -> None:
    if os.name == "nt":
        ctypes.windll.user32.AllowSetForegroundWindow(wintypes.DWORD(_ASFW_ANY))


# Shown after the others, so that the first page of the menu holds what people need most.
RARE_TARGETS = frozenset(("jp2", "tga", "qoi", "dds", "pcx", "ppm", "icns", "sgi"))


def common_targets(registry: FormatRegistry, files: list[Path]) -> tuple[list[Path], list[Format]]:
    """Convertible files among `files`, and the targets that all of them support."""
    usable, common = [], None
    for path in files:
        try:
            source = registry.detect_format(path).id
            # "PDF to PDF" (page choice, joining) needs the main window.
            ids = {fmt.id for fmt in registry.targets_for(source)} - {source}
        except (ConversionError, OSError):
            continue
        if ids:
            usable.append(path)
            common = ids if common is None else common & ids
    targets = [fmt for fmt in registry.formats() if fmt.id in (common or ())]
    return usable, sorted(targets, key=lambda fmt: fmt.id in RARE_TARGETS)  # stable


class _SelectionSignals(QObject):
    ready = Signal(int, list, list, int)  # request number, files, targets, skipped


class _SelectionTask(QRunnable):
    """Asks Explorer and inspects the files away from the GUI thread."""

    def __init__(
        self, number: int, registry: FormatRegistry, config: WheelConfig, source: Callable
    ) -> None:
        super().__init__()
        self.number, self.registry, self.source = number, registry, source
        # A copy: the user may be editing the wheel meanwhile.
        self.config = WheelConfig.parse(config.dump())
        self.signals = _SelectionSignals()

    def run(self) -> None:
        files, targets, skipped = [], [], 0
        try:
            selected = self.source()
            files, formats = common_targets(self.registry, selected)
            targets = wheel_items(self.registry, self.config, files, formats)
            skipped = len(selected) - len(files)
        except Exception:
            logger.exception("Reading the selected files failed")
        self.signals.ready.emit(self.number, files, targets, skipped)


class BackgroundController(QObject):
    def __init__(self, window: MainWindow, registry: FormatRegistry) -> None:
        super().__init__(window)
        self._window, self._registry = window, registry
        self._files: list[Path] = []
        self._request = 0
        self._position = QPoint()
        self._task: _SelectionTask | None = None
        self._dragging = False
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._pool.setExpiryTimeout(5000)  # no idle thread is kept around
        self.menu = RadialMenu()
        self.menu.chosen.connect(self._on_chosen)
        self.menu.center_clicked.connect(self.show_window)
        self.menu.files_dragged.connect(self._on_files_dragged)
        self.hotkey = GlobalHotkey(self.open_menu)
        self.hotkey_text = initial_hotkey(window.settings.trigger, window.settings.hotkey)
        self.hotkey_ok = self.hotkey.register(self.hotkey_text)
        window.batch_finished.connect(self._on_batch_finished)
        self._attach_pages()
        window.rebuilt.connect(self._on_rebuilt)
        self._build_tray()

    def _attach_pages(self) -> None:
        window = self._window
        page = window.shortcuts_page
        page.edit.recording.connect(self._on_recording)
        page.submitted.connect(self._on_hotkey_submitted)
        if os.name == "nt":
            box = window.general_page.autostart_box
            box.setEnabled(True)
            box.setChecked(autostart_enabled())
            window.general_page.autostart_chosen.connect(self._set_autostart)

    def _on_rebuilt(self) -> None:
        self.menu.hide()
        self._attach_pages()
        self._fill_tray_menu()
        self._update_hotkey_texts()

    # --- tray ---------------------------------------------------------------

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self)
        self._tray_menu = QMenu()  # the tray icon does not own its menu
        self._fill_tray_menu()
        self.tray.setContextMenu(self._tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._update_hotkey_texts()
        self.tray.show()
        if not self.hotkey_ok:
            self._notify(
                self.tr(
                    "The hotkey {0} is used by another program. Choose another one in the settings."
                ).format(self.hotkey_text)
            )

    def _fill_tray_menu(self) -> None:
        menu = self._tray_menu
        menu.clear()
        menu.addAction(self.tr("Open Forma"), self.show_window)
        menu.addAction(self.tr("Settings…"), self.open_settings)
        menu.addSeparator()
        menu.addAction(self.tr("Quit"), self._window.quit_application)

    def _update_hotkey_texts(self) -> None:
        self._window.shortcuts_page.show_state(self.hotkey_text, self.hotkey_ok)
        off = self.hotkey_text == OFF
        self._window.drop_zone.set_hotkey(self.hotkey_text if self.hotkey_ok and not off else "")
        if off:
            state = self.tr("Orbit is off")
        else:
            state = self.hotkey_text if self.hotkey_ok else self.tr("hotkey unavailable")
        self.tray.setToolTip(f"Forma – {state}")

    def _notify(self, text: str) -> None:
        self.tray.showMessage("Forma", text, app_icon(), 5000)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason is QSystemTrayIcon.ActivationReason.Trigger:
            self.show_window()

    def show_window(self) -> None:
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()
        if os.name == "nt":  # allowed when a second start has passed its right on
            ctypes.windll.user32.SetForegroundWindow(wintypes.HWND(int(self._window.winId())))

    # --- hotkey and menu ----------------------------------------------------

    def open_menu(self) -> None:
        if self.menu.isVisible():
            self.menu.hide()
            return
        if left_button_down():
            # Files are being dragged: the drop itself will tell which ones. Asking Explorer
            # now could block, because it is busy with the drag.
            self._request += 1  # an answer still on its way is outdated
            self._files = []
            self.menu.open_at(cursor_position(), [], self.tr("Drag files here"), dragging=True)
            return
        if self._task is not None:
            return  # Explorer has not answered the previous request yet
        self._position = cursor_position()
        hwnd = explorer.foreground_window()
        self._dragging = False
        self._inspect(lambda: explorer.selected_files(hwnd))

    def _inspect(self, source: Callable) -> None:
        self._request += 1
        task = _SelectionTask(self._request, self._registry, self._window.wheel, source)
        task.signals.ready.connect(self._on_selection, Qt.ConnectionType.QueuedConnection)
        task.setAutoDelete(False)
        self._task = task
        self._pool.start(task)

    def _on_files_dragged(self, files: list) -> None:
        self._dragging = True
        self.menu.set_content([], self.tr("Reading…"))
        chosen = files[: explorer.MAX_FILES]
        self._inspect(lambda: [path for path in chosen if path.is_file()])

    def _on_selection(self, number: int, files: list, targets: list, skipped: int) -> None:
        if number != self._request:
            return  # replaced by a newer request
        self._task = None
        self._files = files
        if not files:
            if self.hotkey_text in TAP_KEYS and not self.menu.isVisible() and not skipped:
                logger.info("Key tapped, but no files are selected")
                return  # a key tapped by chance must not open an empty wheel
            caption = self.tr("Select files in Explorer")
        elif not targets:
            caption = self.tr("No common format")
        else:
            caption = self.tr("{0} file(s)").format(len(files))
            if skipped:
                caption += "\n" + self.tr("{0} skipped").format(skipped)
        if self.menu.isVisible():
            self.menu.set_content(targets, caption)  # files dragged onto the open menu
        elif not self._dragging:  # after a drag there is nothing to show any more
            self.menu.open_at(self._position, targets, caption)

    def _on_chosen(self, target_id: str, dropped: list) -> None:
        files = dropped[: explorer.MAX_FILES] or self._files
        preset = None
        if target_id.startswith(PRESET):
            preset = self._window.wheel.preset(target_id.removeprefix(PRESET))
            if preset is None:
                return  # deleted while the menu was open
            target_id = preset.target
        started, rejected = self._window.convert_now(files, target_id, preset)
        if rejected:
            self._notify(
                self.tr("{0} file(s) cannot be converted to this format.").format(rejected)
            )
        logger.info("Radial menu: %d job(s) to %s, %d rejected", started, target_id, rejected)

    def _on_batch_finished(self, converted: int, failed: int) -> None:
        wanted = self._window.settings.notify and not self._window.isVisible()
        if wanted and (converted or failed):
            self._notify(self.tr("{0} converted, {1} failed.").format(converted, failed))

    def open_settings(self) -> None:
        self._window.show_page("general")
        self.show_window()

    def show_intro(self) -> WelcomeDialog | None:
        """Once, at the first start: which key Forma reacts to, and that the user can change
        it or turn it off. Shown even when Windows started Forma in the background."""
        self._window.update_settings(intro_seen=True)
        if self.hotkey_text == OFF or not self.hotkey_ok:
            return None
        self.show_window()
        key = KeyStep(self.hotkey_text)
        dialog = WelcomeDialog(self._window, [key])
        key.change_requested.connect(dialog.accept)
        key.change_requested.connect(self._open_shortcuts)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()
        return dialog

    def _open_shortcuts(self) -> None:
        self._window.show_page("shortcuts")
        self.show_window()

    def _on_recording(self, active: bool) -> None:
        # Windows would deliver the registered combination to us, never to the key field.
        if active:
            self.hotkey.unregister()
        else:
            self.hotkey_ok = self.hotkey.register(self.hotkey_text)
            self._update_hotkey_texts()

    def _on_hotkey_submitted(self, text: str) -> None:
        if not self.set_hotkey(text):
            QMessageBox.warning(
                self._window,
                "Forma",
                self.tr(
                    "This key cannot be used or belongs to another program. The old one was kept."
                ),
            )

    def set_hotkey(self, text: str) -> bool:
        previous = self.hotkey_text
        if is_usable(text) and self.hotkey.register(text):
            self.hotkey_text, self.hotkey_ok = text, True
            self._window.update_settings(hotkey=text, trigger=text)
            self._update_hotkey_texts()
            return True
        self.hotkey_ok = self.hotkey.register(previous)  # keep the working one
        self._update_hotkey_texts()
        return False

    def _set_autostart(self, enabled: bool) -> None:
        try:
            set_autostart(enabled)
        except AutostartBlocked:
            logger.info("The startup task was switched off by the user")
            self._notify(
                self.tr(
                    "Autostart was switched off in Windows. Switch Forma on in Settings → Apps → "
                    "Startup."
                )
            )
            self._window.general_page.autostart_box.setChecked(autostart_enabled())
        except OSError:
            logger.warning("Cannot change autostart", exc_info=True)
            self._notify(self.tr("Windows refused to change the autostart setting."))
            self._window.general_page.autostart_box.setChecked(autostart_enabled())

    def close(self) -> None:
        self.hotkey.unregister()
        self.menu.hide()
        self.tray.hide()


# --- autostart (per user, off unless the user enables it) ------------------------
#
# The installed program uses the Run key of the user. A program from an MSIX package (the
# Microsoft Store version) cannot: Windows keeps its registry writes inside the package.
# It uses the startup task declared in packaging/msix/AppxManifest.xml instead, which
# the user also sees and can switch off in Task Manager and Settings → Apps → Startup.

STARTUP_TASK = "FormaStartup"
_STARTUP_ACTIVATION = 1020  # ActivationKind.StartupTask


class AutostartBlocked(OSError):
    """The user switched the startup task off in Windows; only they can switch it on."""


def is_packaged() -> bool:
    """True when Forma runs from an MSIX package, i.e. it has a package identity."""
    return paths.package_family() is not None


def _run_winrt(make_operation):
    import asyncio

    async def wait():
        return await make_operation()

    return asyncio.run(wait())


def _startup_task():
    from winrt.windows.applicationmodel import StartupTask

    return _run_winrt(lambda: StartupTask.get_async(STARTUP_TASK))


def started_by_windows() -> bool:
    """Started at sign-in: by the Run key (it adds the flag) or by the startup task."""
    if BACKGROUND_FLAG in sys.argv[1:]:
        return True
    if not is_packaged():
        return False
    try:
        from winrt.windows.applicationmodel import AppInstance

        arguments = AppInstance.get_activated_event_args()
        return arguments is not None and int(arguments.kind) == _STARTUP_ACTIVATION
    except Exception:
        logger.warning("Cannot tell how the package was started", exc_info=True)
        return False


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" {BACKGROUND_FLAG}'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" -m fileconverter.gui {BACKGROUND_FLAG}'


def autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    if is_packaged():
        from winrt.windows.applicationmodel import StartupTaskState

        try:
            state = _startup_task().state
        except OSError:
            logger.warning("Cannot read the startup task", exc_info=True)
            return False
        return state in (StartupTaskState.ENABLED, StartupTaskState.ENABLED_BY_POLICY)
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, INSTANCE_NAME)[0] == autostart_command()
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    if is_packaged():
        from winrt.windows.applicationmodel import StartupTaskState

        task = _startup_task()
        if not enabled:
            task.disable()
            return
        state = _run_winrt(task.request_enable_async)
        if state not in (StartupTaskState.ENABLED, StartupTaskState.ENABLED_BY_POLICY):
            raise AutostartBlocked(f"startup task: {state!r}")
        return
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, INSTANCE_NAME, 0, winreg.REG_SZ, autostart_command())
            return
        with contextlib.suppress(FileNotFoundError):
            winreg.DeleteValue(key, INSTANCE_NAME)
