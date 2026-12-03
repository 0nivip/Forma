# Third-party software

Forma contains or uses the following software. The full license texts are installed with
Forma in the folder `licenses`.

## Part of Forma

| Component | License | Used for |
|---|---|---|
| [Qt 6, PySide6, Shiboken6](https://www.qt.io) | LGPL-3.0 | Interface, text to PDF |
| [Pillow](https://python-pillow.github.io) | MIT-CMU | Images |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) with [PDFium](https://pdfium.googlesource.com/pdfium/) | Apache-2.0 / BSD-3-Clause | PDF |
| [mammoth](https://github.com/mwilliamson/python-mammoth), [cobble](https://github.com/mwilliamson/python-cobble) | BSD-2-Clause | DOCX |
| [openpyxl](https://openpyxl.readthedocs.io), et-xmlfile | MIT | XLSX |
| [pywinrt](https://github.com/pywinrt/pywinrt) (winrt-runtime and Windows.* projections) | MIT | Start with Windows in the Microsoft Store version |
| [Python](https://www.python.org) with OpenSSL, libffi, zlib and others | PSF-2.0 and others | Everything |
| [PyInstaller](https://pyinstaller.org) (start program) | GPL-2.0-or-later with an exception for bundled programs | Packaging |
| [Inno Setup](https://jrsoftware.org) (installer) | Inno Setup License | Installation |

Pillow and PDFium contain further libraries, among them FreeType, HarfBuzz, libjpeg-turbo,
libpng, libtiff, libwebp, libavif, OpenJPEG, Little CMS and zlib. Their notices are part of the
license texts of Pillow and pypdfium2. Portions of this software are copyright © The FreeType
Project (www.freetype.org). All rights reserved.

## Not part of Forma, optional

| Program | License | How it is used |
|---|---|---|
| [FFmpeg](https://ffmpeg.org) | LGPL-3.0 (the build that Forma offers) | Downloaded only when you ask for it; a separate program |
| [LibreOffice](https://www.libreoffice.org) | MPL-2.0 | Used only if you have installed it; a separate program in a sandbox |

Names and trademarks belong to their owners. They do not endorse Forma.
