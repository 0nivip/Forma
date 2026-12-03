"""Collects the licence texts of everything that is part of the packaged program.

usage: third_party.py <folder>   (writes the texts there)
Fails if a bundled package has no text, so that nothing is distributed without one.
"""

import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

HERE = Path(__file__).parent
PACKAGES = ("pillow", "mammoth", "openpyxl", "et_xmlfile", "pypdfium2")
# pywinrt: the startup task of the Microsoft Store version (all of them are bundled).
PACKAGES += tuple(
    f"winrt-{name}"
    for name in (
        "runtime",
        "Windows.ApplicationModel",
        "Windows.ApplicationModel.Activation",
        "Windows.Foundation",
        "Windows.Foundation.Collections",
        "Windows.Storage.Streams",
    )
)
QT_NOTICE = """Qt 6, PySide6 and Shiboken6 (The Qt Company Ltd.) are used under the GNU
Lesser General Public
License, version 3 (LGPL-3.0.txt, which refers to GPL-3.0.txt).

They are unmodified and loaded as separate libraries from the folder _internal/PySide6, where
they can be replaced by a compatible, modified version. Source code: https://code.qt.io and
https://download.qt.io/official_releases/QtForPython/. Licences of the components inside Qt:
https://doc.qt.io/qt-6/licenses-used-in-qt.html

The license of Forma does not restrict modifying these libraries for your own use, or reverse
engineering that is needed to debug such modifications.
"""
COBBLE_NOTICE = """cobble (Copyright (c) Michael Williamson) is used under the 2-Clause BSD
License. The package contains no separate text; this is the text of the
same license by the same author:

"""


def license_files(package: str) -> list[Path]:
    dist = distribution(package)
    wanted = ("licen", "copying", "notice")
    return [
        Path(dist.locate_file(file))
        for file in dist.files or ()
        if any(word in str(file).lower() for word in wanted)
        and ".dist-info" in str(file)
        and not file.name.endswith((".py", ".pyc"))
    ]


def collect(target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for package in PACKAGES:
        found = license_files(package)
        if not found:
            raise SystemExit(f"No licence text for {package}")
        folder = target / package
        folder.mkdir()
        for path in found:
            # Files of different folders may share a name.
            name = "_".join(path.parts[-2:]) if (folder / path.name).exists() else path.name
            shutil.copyfile(path, folder / name)
    mammoth = next(path for path in license_files("mammoth") if path.name.startswith("LICEN"))
    (target / "cobble").mkdir()
    text = COBBLE_NOTICE + mammoth.read_text(encoding="utf-8")
    (target / "cobble" / "LICENSE.txt").write_text(text, encoding="utf-8")
    qt = target / "Qt and PySide6"
    qt.mkdir()
    (qt / "NOTICE.txt").write_text(QT_NOTICE, encoding="utf-8")
    for name in ("LGPL-3.0.txt", "GPL-3.0.txt"):
        shutil.copyfile(HERE / "licenses" / name, qt / name)
    python = Path(sys.base_prefix) / "LICENSE.txt"  # includes OpenSSL, libffi, zlib, ...
    (target / "Python").mkdir()
    shutil.copyfile(python, target / "Python" / "LICENSE.txt")
    (target / "PyInstaller").mkdir()
    copying = next(path for path in license_files("pyinstaller") if "COPYING" in path.name)
    shutil.copyfile(copying, target / "PyInstaller" / "COPYING.txt")
    shutil.copyfile(HERE.parent / "THIRD_PARTY.md", target / "README.md")
    print(f"{sum(path.is_file() for path in target.rglob('*'))} licence files")


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
