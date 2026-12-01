"""ZIP, TAR and TGZ into each other, streamed entry by entry.

Nothing is ever unpacked to disk, so a hostile entry name cannot write anywhere; names that
point outside the archive are refused all the same, because the new archive would carry them
on. Only regular files and folders are copied (no links, no devices), and the real amount of
data is limited while reading, whatever the archive declares.
"""

import calendar
import contextlib
import gzip
import io
import lzma
import tarfile
import tempfile
import time
import zipfile
import zlib
from collections.abc import Iterator, Mapping
from pathlib import Path

from fileconverter.core.converter import JobContext
from fileconverter.core.errors import InvalidInputError, NoContentError
from fileconverter.core.models import OptionValue, Route

MAX_ENTRIES = 100_000
MAX_TOTAL_BYTES = 4 * 1024**3
CHUNK = 1024 * 1024
MAX_HEADER_BYTES = 1024 * 1024
_HEADER_TYPES = (
    tarfile.XHDTYPE,
    tarfile.XGLTYPE,
    tarfile.SOLARIS_XHDTYPE,
    tarfile.GNUTYPE_LONGNAME,
    tarfile.GNUTYPE_LONGLINK,
)
EPOCH = (1980, 1, 1, 0, 0, 0)

NOTE = "Files and folders are copied; links, permissions and comments are not."

type Entry = tuple[str, bool, tuple[int, ...], Iterator[bytes]]


class ArchiveConverter:
    def routes(self) -> Iterator[Route]:
        for source in ("zip", "tar", "tgz"):
            for target in ("zip", "tgz", "tar"):
                if source != target:
                    yield Route(source, target, notes=(NOTE,))

    def convert(
        self,
        source: Path,
        destination: Path,
        route: Route,
        options: Mapping[str, OptionValue],
        ctx: JobContext,
    ) -> None:
        read = _read_zip if route.source == "zip" else _read_tar
        write = _write_zip if route.target == "zip" else _write_tar
        try:
            count = write(read(source, route.source, ctx), destination, route.target, ctx)
        except (
            zipfile.BadZipFile,
            tarfile.TarError,
            zlib.error,
            lzma.LZMAError,
            gzip.BadGzipFile,
            EOFError,
            RuntimeError,  # encrypted entries
            NotImplementedError,
            UnicodeError,
        ) as exc:
            raise InvalidInputError(
                f"'{source.name}' is damaged, encrypted or not a supported archive."
            ) from exc
        if not count:
            raise NoContentError(f"'{source.name}' contains no files.")


def safe_name(name: str) -> str:
    """The entry name with forward slashes; raises for names that leave the archive."""
    path = name.replace("\\", "/").rstrip("/")
    while path.startswith("./"):
        path = path[2:]
    parts = path.split("/")
    if not path or path.startswith("/") or ".." in parts or ":" in parts[0] or "\0" in path:
        raise InvalidInputError("The archive contains unsafe file names and was not converted.")
    return path


def _limited(file, ctx: JobContext, budget: list[int]) -> Iterator[bytes]:
    while chunk := file.read(CHUNK):
        ctx.raise_if_cancelled()
        budget[0] -= len(chunk)
        if budget[0] < 0:
            raise InvalidInputError("The archive is too large to process safely.")
        yield chunk


def _count(number: int) -> None:
    if number > MAX_ENTRIES:
        raise InvalidInputError("The archive is too large to process safely.")


def _read_zip(source: Path, _format: str, ctx: JobContext) -> Iterator[Entry]:
    budget = [MAX_TOTAL_BYTES]
    with zipfile.ZipFile(source) as archive:
        _count(len(archive.infolist()))
        for info in archive.infolist():
            kind = (info.external_attr >> 16) & 0o170000
            if kind not in (0, 0o100000, 0o040000):
                ctx.warn(f"'{info.filename}' is a link or special file and was left out.")
                continue
            name = safe_name(info.filename)
            if info.is_dir():
                yield name, True, info.date_time, iter(())
                continue
            with archive.open(info) as file:
                yield name, False, info.date_time, _limited(file, ctx, budget)


class _Budget:
    """Limits how much tarfile may read in total."""

    def __init__(self, file) -> None:
        self._file, self._left = file, MAX_TOTAL_BYTES + MAX_HEADER_BYTES

    def read(self, size: int) -> bytes:
        data = self._file.read(size)
        self._left -= len(data)
        if self._left < 0:
            raise InvalidInputError("The archive is too large to process safely.")
        return data


class _TarInfo(tarfile.TarInfo):
    """tarfile loads long names and PAX headers into memory, however large they are."""

    @classmethod
    def frombuf(cls, buf, encoding, errors):
        info = super().frombuf(buf, encoding, errors)
        special = not info.isreg() and not info.isdir() and info.type not in tarfile.SUPPORTED_TYPES
        if (info.type in _HEADER_TYPES or special) and info.size > MAX_HEADER_BYTES:
            raise InvalidInputError("The archive is too large to process safely.")
        return info


def _read_tar(source: Path, format_id: str, ctx: JobContext) -> Iterator[Entry]:
    budget = [MAX_TOTAL_BYTES]
    # Everything read counts, including the data of entries that are left out.
    opened = gzip.open(source) if format_id == "tgz" else source.open("rb")  # noqa: SIM115
    with opened, tarfile.open(fileobj=_Budget(opened), mode="r|", tarinfo=_TarInfo) as archive:
        for number, info in enumerate(archive):
            _count(number)
            ctx.raise_if_cancelled()
            if not (info.isfile() or info.isdir()):
                ctx.warn(f"'{info.name}' is a link or special file and was left out.")
                continue
            if info.name.strip("./\\") == "" and info.isdir():
                continue  # the "./" entry many tools write
            name = safe_name(info.name)
            stamp = min(max(int(info.mtime), 315_532_800), 4_354_819_198)
            date = tuple(time.gmtime(stamp)[:6])
            if info.isdir():
                yield name, True, date, iter(())
            else:
                yield name, False, date, _limited(archive.extractfile(info), ctx, budget)
        while opened.read(CHUNK):  # to the end: only then is the checksum of a TGZ verified
            ctx.raise_if_cancelled()


def _write_zip(entries: Iterator[Entry], destination: Path, _format: str, ctx: JobContext) -> int:
    count = 0
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, is_dir, date, data in entries:
            info = zipfile.ZipInfo(name + "/" * is_dir, max(date, EPOCH))
            info.compress_type = zipfile.ZIP_DEFLATED
            if is_dir:
                archive.writestr(info, b"")
                continue
            count += 1
            with archive.open(info, "w", force_zip64=True) as out:
                for chunk in data:
                    out.write(chunk)
    return count


def _write_tar(entries: Iterator[Entry], destination: Path, format_id: str, ctx: JobContext) -> int:
    count = 0
    with tarfile.open(destination, "w:gz" if format_id == "tgz" else "w") as archive:
        for name, is_dir, date, data in entries:
            info = tarfile.TarInfo(name)
            with contextlib.suppress(ValueError):  # ZIP dates may be "month 0"
                info.mtime = calendar.timegm((*date, 0, 0, 0))
            if is_dir:
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                archive.addfile(info)
                continue
            count += 1
            # TAR needs the size first; a declared size may lie, so the data is counted.
            with tempfile.SpooledTemporaryFile(16 * CHUNK, dir=destination.parent) as buffer:
                for chunk in data:
                    buffer.write(chunk)
                info.size = buffer.tell()
                buffer.seek(io.SEEK_SET)
                archive.addfile(info, buffer)
    return count
