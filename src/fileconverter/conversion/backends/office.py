"""Office documents through an installed LibreOffice, always inside the sandbox.

LibreOffice never runs with the user's rights: no network, no access to the user's files,
limited memory, macros off (see infrastructure/sandbox). If the sandbox cannot be set up,
the conversion fails; there is no unprotected fallback.
"""

import json
import logging
import shutil
import zipfile
from collections.abc import Iterator, Mapping
from pathlib import Path

from fileconverter.conversion.backends.documents import check_archive_size
from fileconverter.conversion.backends.pdf import check_written_pdf
from fileconverter.core.converter import JobContext
from fileconverter.core.errors import (
    ConversionCancelled,
    ConversionError,
    ConversionTimeout,
    InvalidInputError,
    MissingDependencyError,
    OutputError,
)
from fileconverter.core.models import OptionValue, Route
from fileconverter.core.registry import FormatRegistry
from fileconverter.infrastructure.libreoffice import SUPPORTED_VERSION, LibreOffice

logger = logging.getLogger(__name__)

TIMEOUT_S = 180.0
MAX_INPUT_BYTES = 200 * 1024 * 1024
NOTE = "Converted by LibreOffice in a sandbox without network access. Macros are not run."

TEXT, SHEET, SLIDES = 0, 1, 2  # LibreOfficeKit document types
KINDS: dict[int, tuple[tuple[str, ...], tuple[str, ...]]] = {
    TEXT: (("docx", "doc", "odt", "rtf"), ("pdf", "docx", "odt", "rtf", "doc")),
    SHEET: (("xlsx", "xls", "ods"), ("pdf", "xlsx", "ods", "xls")),
    SLIDES: (("pptx", "ppt", "odp"), ("pdf", "pptx", "odp", "ppt")),
}
ZIP_FORMATS = {"docx", "odt", "xlsx", "ods", "pptx", "odp"}
_MAGIC = {"rtf": b"{\\rtf", "doc": b"\xd0\xcf\x11\xe0", "xls": b"\xd0\xcf\x11\xe0"}
_MAGIC["ppt"] = _MAGIC["doc"]

# Written into the private profile before LibreOffice starts.
_SETTINGS = (
    ("Common/Security/Scripting", "DisableMacrosExecution", "true"),
    ("Common/Security/Scripting", "MacroSecurityLevel", "3"),
    ("Common/Security/Scripting", "BlockUntrustedRefererLinks", "true"),
    ("Writer/Content/Update", "Link", "2"),
    ("Calc/Content/Update", "Link", "2"),
)


class OfficeConverter:
    def __init__(self, office: LibreOffice, sandbox_root: Path) -> None:
        self._office, self._root = office, sandbox_root

    def routes(self) -> Iterator[Route]:
        for sources, targets in KINDS.values():
            for source in sources:
                for target in targets:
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
        from fileconverter.infrastructure.sandbox import profile as sandbox_profile
        from fileconverter.infrastructure.sandbox import run as sandbox
        from fileconverter.infrastructure.sandbox.lok_driver import SOURCE

        if source.stat().st_size > MAX_INPUT_BYTES:
            raise InvalidInputError(f"'{source.name}' is too large to process safely.")
        if route.source in ZIP_FORMATS:
            check_archive_size(source)
        kind = next(k for k, (sources, _) in KINDS.items() if route.source in sources)
        name = f"output.{route.target}"

        def argv(paths: sandbox.SandboxPaths) -> list[str]:
            _write_settings(paths.profile / "lo" / "user")
            return [
                str(self._office.python),
                "-I",
                "-c",
                SOURCE,
                str(self._office.program),
                paths.source.as_uri(),
                (paths.out / name).as_uri(),
                (paths.profile / "lo").as_uri(),
                SUPPORTED_VERSION,
                route.target,
                str(kind),
            ]

        def collect(folder: Path) -> None:
            produced = folder / name
            if produced.is_file() and not produced.is_symlink():
                shutil.copyfile(produced, destination)

        try:
            result = sandbox.run(
                self._root,
                source,
                f"input.{route.source}",
                argv,
                collect,
                timeout_s=TIMEOUT_S,
                should_stop=ctx.is_cancelled,
            )
        except (OSError, sandbox.SandboxError, sandbox_profile.ProfileError) as exc:
            logger.warning("The sandbox failed", exc_info=True)
            raise ConversionError(
                "The protected environment for LibreOffice could not be started, so the file "
                "was not opened."
            ) from exc
        if result.cancelled:
            raise ConversionCancelled()
        if result.timed_out:
            raise ConversionTimeout(
                f"Converting '{source.name}' took longer than {TIMEOUT_S:.0f} seconds "
                "and was stopped."
            )
        if result.exit_code != 0:
            logger.info("LibreOffice failed (%s): %s", result.exit_code, result.output)
            if result.exit_code in (5, 6):
                raise MissingDependencyError("This version of LibreOffice is not supported.")
            raise InvalidInputError(f"'{source.name}' is damaged or not a supported document.")
        self._verify(destination, route.target, ctx)

    def _verify(self, path: Path, target: str, ctx: JobContext) -> None:
        if target == "pdf":
            check_written_pdf(path, ctx)
        elif target in ZIP_FORMATS:
            if not zipfile.is_zipfile(path):
                raise OutputError("LibreOffice did not produce a valid file.")
        elif not path.read_bytes().startswith(_MAGIC[target]):
            raise OutputError("LibreOffice did not produce a valid file.")


def _write_settings(folder: Path) -> None:
    folder.mkdir(parents=True)
    items = "".join(
        f'<item oor:path="/org.openoffice.Office.{path}"><prop oor:name="{name}" '
        f'oor:op="fuse"><value>{value}</value></prop></item>'
        for path, name, value in _SETTINGS
    )
    (folder / "registrymodifications.xcu").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><oor:items '
        'xmlns:oor="http://openoffice.org/2001/registry">' + items + "</oor:items>",
        encoding="utf-8",
    )


def driver_report(output: str) -> dict:
    """The driver's last JSON line (for the log and tests)."""
    for line in reversed(output.strip().splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return {}


def register_office(
    registry: FormatRegistry, office: LibreOffice | None, sandbox_root: Path
) -> None:
    if office is not None:
        registry.register_converter(OfficeConverter(office, sandbox_root))
        return
    for fmt in ("doc", "rtf", "xls", "ods", "ppt", "pptx", "odp"):
        registry.note_unavailable(
            fmt,
            f"This format needs LibreOffice {SUPPORTED_VERSION}x, which was not found. See the "
            "Engines page.",
        )
