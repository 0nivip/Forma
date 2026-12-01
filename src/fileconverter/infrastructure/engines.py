"""Installing FFmpeg for Forma only: into the user's own folder, when the user asks for it.

The exact file is fixed in the program: its size and SHA-256 are compared before anything
is unpacked, so a changed file on the server or a tampered download is never used. Nothing
is added to PATH and no administrator rights are needed.
"""

import contextlib
import hashlib
import logging
import os
import shutil
import tempfile
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from fileconverter.infrastructure import paths

logger = logging.getLogger(__name__)

CHUNK = 256 * 1024
TIMEOUT_S = 30
MAX_UNPACKED = 400 * 1024 * 1024


@dataclass(frozen=True)
class Download:
    name: str
    version: str
    url: str
    size: int
    sha256: str


# LGPL build (no GPL parts) of the builds linked from ffmpeg.org.
FFMPEG = Download(
    "ffmpeg",
    "8.1.3",
    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/"
    "autobuild-2026-11-30-12-45/ffmpeg-n8.1.3-1018-g945159fc5b-win64-lgpl-shared-8.1.zip",
    81_589_449,
    "ee25bbe9f737686b2184ff119cada3f3db3371e73d9a5839c63feaee84537d4e",
)


class InstallError(Exception):
    """The engine was not installed; the message can be shown to the user."""


class InstallCancelled(Exception):
    pass


def engines_dir() -> Path:
    return paths.data_dir() / "engines"


def ffmpeg_dir() -> Path:
    return engines_dir() / f"{FFMPEG.name}-{FFMPEG.version}"


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise InstallError("The download was redirected to an insecure address.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def install(
    item: Download = FFMPEG,
    progress: Callable[[float], None] = lambda fraction: None,
    cancelled: Callable[[], bool] = lambda: False,
    opener: Callable | None = None,
) -> Path:
    target = engines_dir() / f"{item.name}-{item.version}"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".install-", dir=target.parent) as name:
            folder = Path(name)
            archive = folder / "download.zip"
            _download(item, archive, progress, cancelled, opener)
            unpacked = folder / "unpacked"
            unpacked.mkdir()
            _unpack(archive, unpacked, cancelled)
            if target.exists():
                shutil.rmtree(target)  # an earlier installation of exactly this engine
            os.replace(unpacked, target)
    except zipfile.BadZipFile as exc:
        raise InstallError("The downloaded file is damaged.") from exc
    except OSError as exc:  # includes urllib's network errors
        logger.warning("Installing %s failed", item.name, exc_info=True)
        raise InstallError(
            "The download or installation failed. Check the connection and disk."
        ) from exc
    logger.info("Installed %s %s", item.name, item.version)
    return target


def uninstall_ffmpeg() -> None:
    with contextlib.suppress(FileNotFoundError):
        shutil.rmtree(ffmpeg_dir())


def _download(item, archive, progress, cancelled, opener) -> None:
    if opener is None:
        opener = urllib.request.build_opener(_HttpsOnly()).open
    request = urllib.request.Request(item.url, headers={"User-Agent": "Forma"})
    digest, received = hashlib.sha256(), 0
    with opener(request, timeout=TIMEOUT_S) as response, archive.open("wb") as file:
        while chunk := response.read(CHUNK):
            if cancelled():
                raise InstallCancelled()
            received += len(chunk)
            if received > item.size:
                break
            digest.update(chunk)
            file.write(chunk)
            progress(received / item.size)
    if received != item.size or digest.hexdigest() != item.sha256:
        raise InstallError("The downloaded file is not the expected one and was deleted.")


def _unpack(archive: Path, folder: Path, cancelled) -> None:
    """Only the programs, their libraries and the licence, all into one flat folder."""
    left = MAX_UNPACKED
    with zipfile.ZipFile(archive) as packed:
        for info in packed.infolist():
            path = PurePosixPath(info.filename)
            wanted = path.parent.name == "bin" and (
                path.suffix == ".dll" or path.name in ("ffmpeg.exe", "ffprobe.exe")
            )
            if info.is_dir() or not (wanted or path.name == "LICENSE.txt"):
                continue
            with packed.open(info) as source, (folder / path.name).open("xb") as out:
                while chunk := source.read(CHUNK):
                    if cancelled():
                        raise InstallCancelled()
                    left -= len(chunk)
                    if left < 0:
                        raise InstallError("The downloaded file is damaged.")
                    out.write(chunk)
    if not (folder / "ffmpeg.exe").is_file() or not (folder / "ffprobe.exe").is_file():
        raise InstallError("The downloaded file is damaged.")
