"""Moving an original to the Recycle Bin after it was converted (only if the user chose so).

Never a permanent deletion, and only when the new file can really take the original's place.
In doubt the original stays.
"""

from dataclasses import dataclass
from pathlib import Path

from fileconverter.core.formats import Format
from fileconverter.core.models import ConversionResult, JobStatus, Route

# Targets that hold less than the original: text without layout, values without formulas,
# one picture instead of layers. (source or None for any, target)
_REDUCED_TARGETS = {"txt", "md", "csv", "json", "html"}
_REDUCED_SOURCES = {"psd", "cur"}


@dataclass(frozen=True)
class Snapshot:
    """What the original looked like when its conversion was queued."""

    size: int
    modified_ns: int
    identity: tuple[int, int]

    @classmethod
    def of(cls, path: Path) -> "Snapshot | None":
        try:
            info = path.lstat()
        except OSError:
            return None
        return cls(info.st_size, info.st_mtime_ns, (info.st_dev, info.st_ino))


def keep_reason(
    result: ConversionResult,
    source: Format,
    target: Format,
    same_kind: bool,
    route: Route,
    before: Snapshot | None,
    used_elsewhere: bool,
) -> str | None:
    """Why the original must stay, or None if it may go to the Recycle Bin."""
    request = result.request
    if result.status is not JobStatus.SUCCEEDED or len(result.output_paths) != 1:
        return "several results"
    if request.extra_sources or route.multi_output or used_elsewhere:
        return "several results"
    if not same_kind or target.id == source.id:
        return "another kind of file"
    if target.id in _REDUCED_TARGETS or source.id in _REDUCED_SOURCES:
        return "the new file holds less"
    if request.options.get("sound") == "none" or request.options.get("pages"):
        return "the new file holds less"
    if result.warnings:
        return "the conversion had warnings"
    path, output = request.source, result.output_paths[0]
    try:
        if output.stat().st_size == 0 or output.samefile(path):
            return "the new file is not usable"
        if path.is_symlink() or not path.is_file():
            return "the original is a link"
    except OSError:
        return "the new file is not usable"
    if before is None or Snapshot.of(path) != before:
        return "the original changed meanwhile"
    return None
