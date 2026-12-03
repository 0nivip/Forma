"""Finding an installed LibreOffice. It is never run here, only looked at."""

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from fileconverter.infrastructure import paths

logger = logging.getLogger(__name__)

# The branch the sandbox was tested with. Others are refused before a document is opened.
SUPPORTED_VERSION = "26.8."


@dataclass(frozen=True)
class LibreOffice:
    program: Path
    version: str

    @property
    def python(self) -> Path:
        return self.program / "python.exe"


def installed_libreoffice() -> LibreOffice | None:
    """Any LibreOffice in Program Files. Only administrators can write there, so another
    program of the user cannot plant a fake one (unlike PATH or the user's own folders)."""
    if os.name != "nt":
        return None
    program = _program_files() / "LibreOffice" / "program"
    office = LibreOffice(program, _file_version(program / "soffice.exe"))
    if not office.python.is_file() or not (program / "mergedlo.dll").is_file():
        return None
    return office


def office_possible() -> bool:
    """False in the Microsoft Store (MSIX) version. Inside a package Windows makes the
    sandbox a child of the package and gives it the package's own capability, with which it
    could read Forma's settings and write into its data, FFmpeg included. Until the sandbox
    is started from outside the package (github.com/0nivip/Forma/issues/3), Office files are
    not opened there at all."""
    return paths.package_family() is None


def find_libreoffice() -> LibreOffice | None:
    """An installed LibreOffice that Forma can use."""
    if not office_possible():
        logger.info("Office files are not offered in the Microsoft Store version")
        return None
    office = installed_libreoffice()
    if office is not None and not office.version.startswith(SUPPORTED_VERSION):
        logger.warning("LibreOffice %s is not supported", office.version)
        return None
    return office


def _program_files() -> Path:
    import winreg

    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
        return Path(winreg.QueryValueEx(handle, "ProgramFilesDir")[0])


def _file_version(path: Path) -> str:
    """File version from the resource of an .exe ('' if there is none)."""
    import ctypes

    api = ctypes.WinDLL("version")
    size = api.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return ""
    data = ctypes.create_string_buffer(size)
    value, length = ctypes.c_void_p(), ctypes.c_uint()
    if not api.GetFileVersionInfoW(str(path), 0, size, data) or not api.VerQueryValueW(
        data, "\\", ctypes.byref(value), ctypes.byref(length)
    ):
        return ""
    numbers = ctypes.cast(value, ctypes.POINTER(ctypes.c_uint32))
    high, low = numbers[2], numbers[3]
    return f"{high >> 16}.{high & 0xFFFF}.{low >> 16}.{low & 0xFFFF}"
