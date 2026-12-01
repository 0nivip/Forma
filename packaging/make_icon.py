"""Writes build/forma.ico from the icon the program draws itself."""

import os
from pathlib import Path

from PIL import Image

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication  # noqa: E402

from fileconverter.gui.icons import app_icon  # noqa: E402

app = QApplication([])
folder = Path("build")
folder.mkdir(exist_ok=True)
app_icon().pixmap(256, 256).save(str(folder / "forma.png"))
sizes = [(size, size) for size in (16, 24, 32, 48, 64, 128, 256)]
Image.open(folder / "forma.png").save(folder / "forma.ico", sizes=sizes)
