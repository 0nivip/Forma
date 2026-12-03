"""Per-user directories for settings and logs, following each OS's conventions.

None of these depend on the current working directory.
"""

import os
import sys
from collections.abc import Mapping
from pathlib import Path

APP_NAME = "FileConverter"


def package_family() -> str | None:
    """The package family name when Forma runs from an MSIX package (the Store version)."""
    if not sys.platform.startswith("win"):
        return None
    import ctypes

    length = ctypes.c_uint(0)
    get = ctypes.windll.kernel32.GetCurrentPackageFamilyName
    if get(ctypes.byref(length), None) != 122:  # ERROR_INSUFFICIENT_BUFFER: there is one
        return None
    buffer = ctypes.create_unicode_buffer(length.value)
    return buffer.value if get(ctypes.byref(length), buffer) == 0 else None


def _package_folder(environ: Mapping[str, str], kind: str) -> Path | None:
    """In a package, Windows redirects AppData into the package's own LocalCache folder.
    Forma uses that folder directly: programs started from a redirected path (FFmpeg) or
    outside the package (the sandbox) would otherwise not find their files reliably."""
    family = package_family()
    if family is None:
        return None
    local = _env_path(environ, "LOCALAPPDATA", Path.home() / "AppData" / "Local")
    return local / "Packages" / family / "LocalCache" / kind / APP_NAME


def settings_dir(platform: str = sys.platform, environ: Mapping[str, str] = os.environ) -> Path:
    """Windows: %APPDATA%\\FileConverter (roams with the user's profile)."""
    home = Path.home()
    if platform.startswith("win"):
        if packaged := _package_folder(environ, "Roaming"):
            return packaged
        return _env_path(environ, "APPDATA", home / "AppData" / "Roaming") / APP_NAME
    if platform == "darwin":
        return home / "Library" / "Application Support" / APP_NAME
    return _env_path(environ, "XDG_CONFIG_HOME", home / ".config") / APP_NAME


def log_dir(platform: str = sys.platform, environ: Mapping[str, str] = os.environ) -> Path:
    """Windows: %LOCALAPPDATA%\\FileConverter\\logs (machine-local; logs should not roam)."""
    home = Path.home()
    if platform.startswith("win"):
        if packaged := _package_folder(environ, "Local"):
            return packaged / "logs"
        return _env_path(environ, "LOCALAPPDATA", home / "AppData" / "Local") / APP_NAME / "logs"
    if platform == "darwin":
        return home / "Library" / "Logs" / APP_NAME
    return _env_path(environ, "XDG_STATE_HOME", home / ".local" / "state") / APP_NAME / "logs"


def data_dir(platform: str = sys.platform, environ: Mapping[str, str] = os.environ) -> Path:
    """Installed engines and sandbox folders (machine-local, next to the logs)."""
    return log_dir(platform, environ).parent


def _env_path(environ: Mapping[str, str], name: str, fallback: Path) -> Path:
    # A relative value would depend on the working directory, so it is ignored.
    value = environ.get(name, "")
    return Path(value) if value and Path(value).is_absolute() else fallback
