"""Writes the version resource of Forma.exe and prints the version."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from fileconverter import __version__  # noqa: E402

numbers = tuple(int(part) for part in __version__.split("."))
numbers = (*numbers, 0, 0, 0)[:4]
strings = {
    "CompanyName": "0nivip",
    "FileDescription": "Forma",
    "FileVersion": __version__,
    "InternalName": "Forma",
    "LegalCopyright": "Copyright 2026 0nivip. PolyForm Noncommercial License 1.0.0.",
    "OriginalFilename": "Forma.exe",
    "ProductName": "Forma",
    "ProductVersion": __version__,
}
entries = ", ".join(f"StringStruct({key!r}, {value!r})" for key, value in strings.items())
Path(sys.argv[1]).write_text(
    f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3F, flags=0, "
    "OS=0x40004, fileType=1, subtype=0, date=(0, 0)), kids=[StringFileInfo([StringTable("
    f"'040904B0', [{entries}])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n",
    encoding="utf-8",
)
print(__version__)
