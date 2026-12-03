"""GUI entry point: `python -m fileconverter.gui` or the `fileconverter-gui` command."""

import logging
import os
import platform
import sys

from PySide6 import __version__ as pyside_version
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from fileconverter import __version__
from fileconverter.app import build_registry, reload_engines
from fileconverter.gui import i18n, icons, theme
from fileconverter.gui.background import (
    QUIT_FLAG,
    BackgroundController,
    SingleInstance,
    started_by_windows,
)
from fileconverter.gui.main_window import MainWindow
from fileconverter.infrastructure import paths
from fileconverter.infrastructure.ffmpeg import find_ffmpeg
from fileconverter.infrastructure.libreoffice import find_libreoffice, installed_libreoffice
from fileconverter.infrastructure.logging_setup import install_excepthook, setup_file_logging
from fileconverter.infrastructure.settings import SETTINGS_FILE_NAME, SettingsStore

logger = logging.getLogger(__name__)


def _show_engines(window, ffmpeg, office) -> None:
    found = installed_libreoffice()
    version = ffmpeg.version.removeprefix("ffmpeg version ").split()[0] if ffmpeg else None
    window.show_engines(version, office.version if office else None, found.version if found else "")


def _reload_engines(window, registry) -> None:
    ffmpeg, office = find_ffmpeg(), find_libreoffice()
    reload_engines(registry, ffmpeg, office)
    _show_engines(window, ffmpeg, office)
    window.refresh_formats()


def _apply_theme(app, window, base: str, accent: str) -> None:
    theme.apply(app, base, accent)
    app.setWindowIcon(icons.app_icon())
    for widget in app.allWidgets():
        widget.update()


def main() -> int:
    # Logging first, so that problems during startup are recorded too.
    log_file = setup_file_logging(paths.log_dir())
    install_excepthook()
    logger.info(
        "Starting FileConverter %s (Python %s, PySide6 %s, %s); log file: %s",
        __version__,
        platform.python_version(),
        pyside_version,
        platform.platform(),
        log_file,
    )

    app = QApplication(sys.argv)
    app.setApplicationName("FileConverter")
    app.setApplicationDisplayName("Forma")
    settings_store = SettingsStore(paths.settings_dir() / SETTINGS_FILE_NAME)
    settings = settings_store.load()
    i18n.install(settings.language)  # also chooses the fonts
    theme.apply(app, settings.theme, settings.accent)
    app.setWindowIcon(icons.app_icon())
    instance = SingleInstance()
    if QUIT_FLAG in sys.argv[1:]:
        logger.info("Asked the running program to close: %s", instance.request_quit())
        return 0
    if not instance.acquire():
        logger.info("Another instance is running; asked it to show its window")
        return 0

    ffmpeg, office = find_ffmpeg(), find_libreoffice()
    registry = build_registry(ffmpeg, office)
    window = MainWindow(registry, settings_store)
    _show_engines(window, ffmpeg, office)
    window.engines_changed.connect(lambda: _reload_engines(window, registry))
    window.theme_chosen.connect(lambda base, accent: _apply_theme(app, window, base, accent))
    instance.quit_requested.connect(window.quit_application)
    controller = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        app.setQuitOnLastWindowClosed(False)
        window.keep_in_background = True
        controller = BackgroundController(window, registry)
        window.closed.connect(app.quit)
        instance.activated.connect(controller.show_window)
    else:
        # Without a tray a hidden window could never be reached again.
        instance.activated.connect(window.showNormal)
        window.nav["shortcuts"].hide()
    if controller is None or not started_by_windows():
        window.show()
    if controller is not None and not window.settings.intro_seen:
        controller.show_intro()
    exit_code = app.exec()
    if controller is not None:
        controller.close()
    instance.close()

    if window.has_running_jobs():
        # A conversion ignored cancellation for longer than the shutdown timeout
        # (e.g. stuck inside one long library call). Python threads cannot be
        # killed, and waiting would leave an invisible process running, so end the
        # process now. That job's temporary file may remain in its output folder.
        logger.warning("Exiting while a conversion is still running; forcing process exit")
        logging.shutdown()
        os._exit(exit_code)

    logger.info("FileConverter exited normally")
    return exit_code
