"""Writes the logos of the MSIX package into the given folder, from the icon the program
draws itself: every size Windows asks for, so that nothing is scaled up and blurred."""

import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from fileconverter.gui.icons import app_icon  # noqa: E402

SCALES = (100, 125, 150, 200, 400)
# name: (width, height, share of the height taken by the icon)
TILES = {
    "Square44x44Logo": (44, 44, 1.0),
    "Square150x150Logo": (150, 150, 0.6),
    "Wide310x150Logo": (310, 150, 0.6),
    "StoreLogo": (50, 50, 1.0),
}
TARGET_SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256)


def draw(width: int, height: int, share: float) -> QImage:
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    side = round(min(width, height) * share)
    pixmap = app_icon().pixmap(side, side)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawPixmap((width - side) // 2, (height - side) // 2, side, side, pixmap)
    painter.end()
    return image


def main(folder: Path) -> None:
    app = QApplication([])  # noqa: F841 (icons need it)
    folder.mkdir(parents=True, exist_ok=True)
    for name, (width, height, share) in TILES.items():
        for scale in SCALES:
            image = draw(width * scale // 100, height * scale // 100, share)
            image.save(str(folder / f"{name}.scale-{scale}.png"))
    for size in TARGET_SIZES:
        image = draw(size, size, 1.0)
        image.save(str(folder / f"Square44x44Logo.targetsize-{size}.png"))
        image.save(str(folder / f"Square44x44Logo.targetsize-{size}_altform-unplated.png"))
        image.save(str(folder / f"Square44x44Logo.targetsize-{size}_altform-lightunplated.png"))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
