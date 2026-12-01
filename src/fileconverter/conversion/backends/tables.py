"""Tables: CSV, JSON and XLSX into each other, and into HTML or Markdown.

Text stays text: a cell such as "=HYPERLINK(...)" is stored in XLSX as a string (never as a
formula) and protected in CSV like in the XLSX -> CSV conversion. Only values that are
written exactly like a number ("12", "-3.5") become numbers; "007" or "1e5" do not.
"""

import contextlib
import csv
import datetime
import html
import io
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path

import openpyxl
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from fileconverter.conversion.backends import spreadsheets
from fileconverter.conversion.backends.documents import HTML_PAGE, check_archive_size
from fileconverter.conversion.backends.textdocs import read_text
from fileconverter.core.converter import JobContext
from fileconverter.core.errors import InvalidInputError, NoContentError
from fileconverter.core.models import OptionValue, Route

MAX_CELLS = 5_000_000
MAX_XLSX_ROWS, MAX_XLSX_COLUMNS, MAX_XLSX_TEXT = 1_048_576, 16_384, 32_767
_NUMBER = re.compile(r"-?(0|[1-9]\d{0,14})(?:([.,])(\d{1,15}))?")

NOTE_TABLE = "Values only: formatting, formulas and charts are not kept."
NOTE_JSON_IN = "Needs a list of records; nested values are written as JSON text."

type Value = None | bool | int | float | str
type Sheet = tuple[str, list[list[Value]]]


class TableConverter:
    def routes(self) -> Iterator[Route]:
        csv_options = (
            spreadsheets.DELIMITER_OPTION,
            spreadsheets.DECIMAL_OPTION,
            spreadsheets.FORMULAS_OPTION,
        )
        for source in ("csv", "json", "xlsx"):
            for target in ("xlsx", "csv", "json", "html", "md"):
                if source == target or (source, target) == ("xlsx", "csv"):
                    continue  # the latter: SpreadsheetConverter
                notes = (NOTE_TABLE, NOTE_JSON_IN) if source == "json" else (NOTE_TABLE,)
                yield Route(source, target, csv_options if target == "csv" else (), notes)

    def convert(
        self,
        source: Path,
        destination: Path,
        route: Route,
        options: Mapping[str, OptionValue],
        ctx: JobContext,
    ) -> None:
        if route.source == "csv":
            sheets = [(source.stem, _read_csv(source, ctx))]
        elif route.source == "json":
            sheets = [(source.stem, _read_json(source, ctx))]
        else:
            sheets = _read_xlsx(source, ctx)
        if not any(rows for _, rows in sheets):
            raise NoContentError(f"'{source.name}' contains no text or images to export.")
        ctx.raise_if_cancelled()
        if route.target == "xlsx":
            _write_xlsx(sheets, destination, ctx)
        elif route.target == "csv":
            _write_csv(sheets[0][1], destination, options, ctx)
        elif route.target == "json":
            data = [_records(rows) for _, rows in sheets]
            named = dict(zip((name for name, _ in sheets), data, strict=True))
            with destination.open("w", encoding="utf-8", newline="\n") as file:
                json.dump(data[0] if len(data) == 1 else named, file, ensure_ascii=False, indent=2)
                file.write("\n")
        elif route.target == "html":
            body = "".join(_html_table(name, rows, len(sheets) > 1) for name, rows in sheets)
            page = HTML_PAGE.format(title=html.escape(source.stem), body=body)
            destination.write_text(page, encoding="utf-8", newline="\n")
        else:
            parts = [_markdown_table(name, rows, len(sheets) > 1) for name, rows in sheets]
            destination.write_text("\n".join(parts), encoding="utf-8", newline="\n")


# --- reading --------------------------------------------------------------------


def _too_large(source: Path) -> InvalidInputError:
    return InvalidInputError(f"'{source.name}' is too large to process safely.")


def _read_csv(source: Path, ctx: JobContext) -> list[list[Value]]:
    text = read_text(source, ctx)
    delimiter = guess_delimiter(text)
    rows, cells = [], 0
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            cells += len(row) or 1
            if cells > MAX_CELLS:
                raise _too_large(source)
            if row or rows:
                rows.append([parse_value(cell, delimiter == ";") for cell in row])
            if len(rows) % 1000 == 0:
                ctx.raise_if_cancelled()
    except csv.Error as exc:
        raise InvalidInputError(f"'{source.name}' is damaged or not a supported table.") from exc
    while rows and not rows[-1]:
        rows.pop()
    return rows


def guess_delimiter(text: str) -> str:
    """The delimiter that splits the first rows most evenly ("1,5;2,5" is two columns)."""
    sample = text[:20_000]

    def score(mark: str) -> tuple[int, int]:
        widths = []
        with contextlib.suppress(csv.Error):
            for row in csv.reader(io.StringIO(sample, newline=""), delimiter=mark):
                if row:
                    widths.append(len(row))
        if len(text) > len(sample):
            widths = widths[:-1] or widths  # the last row may be cut off
        widths = widths[:50]
        common = max(set(widths), key=widths.count, default=1)
        return (widths.count(common) if common > 1 else 0, common)

    return max(",;\t|", key=score)


def parse_value(text: str, decimal_comma: bool) -> Value:
    """A number only if writing it back gives exactly the same text."""
    match = _NUMBER.fullmatch(text)
    if match is None or text.startswith("-0") and not match[3]:
        return text
    if match[2] is None:
        return int(text)
    if (match[2] == ",") != decimal_comma or match[3].endswith("0"):
        return text
    number = float(text.replace(",", "."))
    return number if repr(number) == text.replace(",", ".") else text


def _read_json(source: Path, ctx: JobContext) -> list[list[Value]]:
    try:
        return _json_rows(json.loads(read_text(source, ctx)), source)
    except (ValueError, RecursionError) as exc:
        raise InvalidInputError(f"'{source.name}' is damaged or not a supported table.") from exc


def _json_rows(data: object, source: Path) -> list[list[Value]]:
    if isinstance(data, dict):
        # {"items": [...]} is a common wrapper around the actual list
        lists = [value for value in data.values() if isinstance(value, list)]
        data = lists[0] if len(lists) == 1 and len(data) == 1 else [data]
    if not isinstance(data, list):
        data = [[data]]
    columns: dict[str, None] = {}
    for item in data:
        if isinstance(item, dict):
            columns.update(dict.fromkeys(item))
    if len(data) * max(1, len(columns)) > MAX_CELLS:
        raise _too_large(source)
    rows: list[list[Value]] = [[_flat(name) for name in columns]] if columns else []
    for item in data:
        if isinstance(item, dict):
            rows.append([_flat(item.get(name)) for name in columns])
        else:
            rows.append([_flat(v) for v in item] if isinstance(item, list) else [_flat(item)])
    if sum(map(len, rows)) > MAX_CELLS:
        raise _too_large(source)
    return rows if any(rows) else []


def _flat(value: object) -> Value:
    if isinstance(value, str):
        # JSON may hold half of a surrogate pair, which no file encoding can store.
        return value.encode("utf-8", errors="replace").decode("utf-8")
    if isinstance(value, (dict, list)):
        return _flat(json.dumps(value, ensure_ascii=False))
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) >= 10**15:
        return str(value)  # spreadsheets would silently round it
    if isinstance(value, float) and value - value != 0:  # NaN or infinity
        return str(value)
    return value  # type: ignore[return-value]


def _read_xlsx(source: Path, ctx: JobContext) -> list[Sheet]:
    check_archive_size(source)
    book = spreadsheets.open_workbook(source, data_only=True)
    formulas = spreadsheets.open_workbook(source, data_only=False)
    sheets, cells, unsaved = [], 0, 0
    try:
        for sheet, formula_sheet in zip(book.worksheets, formulas.worksheets, strict=True):
            rows: list[list[Value]] = []
            sheet.reset_dimensions()
            formula_sheet.reset_dimensions()
            formula_rows = formula_sheet.iter_rows(values_only=True)
            for row in sheet.iter_rows(values_only=True):
                values = [_plain(value) for value in row]
                for i, formula in enumerate(next(formula_rows, ())):
                    if i < len(values) and values[i] is None and formula is not None:
                        # Never calculated by Excel: there is no value, only the formula.
                        values[i] = _plain(getattr(formula, "text", formula))
                        unsaved += 1
                while values and values[-1] is None:
                    values.pop()
                cells += len(values) + 1
                if cells > MAX_CELLS:
                    raise _too_large(source)
                rows.append(values)
                if len(rows) % 1000 == 0:
                    ctx.raise_if_cancelled()
            while rows and not rows[-1]:
                rows.pop()
            if rows:
                sheets.append((sheet.title, rows))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        raise InvalidInputError(
            f"'{source.name}' is damaged or not a supported Excel workbook."
        ) from exc
    finally:
        book.close()
        formulas.close()
    if unsaved:
        ctx.warn(
            f"{unsaved} formula cell(s) had no saved result (the file was not recalculated in "
            "Excel), so their formula text was exported."
        )
    return sheets


def _plain(value: object) -> Value:
    if isinstance(value, datetime.datetime) and value.time() == datetime.time(0):
        return value.date().isoformat()
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    if value is None or isinstance(value, (bool, int, str)):
        return value
    return _flat(value) if isinstance(value, float) else str(value)


# --- writing --------------------------------------------------------------------


def _write_xlsx(sheets: list[Sheet], destination: Path, ctx: JobContext) -> None:
    book = openpyxl.Workbook(write_only=True)
    shortened = 0
    for name, rows in sheets:
        if len(rows) > MAX_XLSX_ROWS or max(map(len, rows), default=0) > MAX_XLSX_COLUMNS:
            raise InvalidInputError("The table is too large for an Excel worksheet.")
        sheet = book.create_sheet(re.sub(r"[\[\]:*?/\\\x00-\x1f']", "_", name)[:31] or "Sheet")
        for number, row in enumerate(rows):
            cells = []
            for value in row:
                if isinstance(value, str):
                    clean = ILLEGAL_CHARACTERS_RE.sub("", value)
                    shortened += len(clean) > MAX_XLSX_TEXT
                    cell = WriteOnlyCell(sheet)
                    cell.value = clean[:MAX_XLSX_TEXT]
                    cell.data_type = "s"  # otherwise "=..." would become a live formula
                    value = cell
                cells.append(value)
            sheet.append(cells)
            if number % 1000 == 0:
                ctx.raise_if_cancelled()
    if shortened:
        ctx.warn(f"{shortened} cell(s) were longer than Excel allows and were shortened.")
    book.save(destination)


def _write_csv(
    rows: list[list[Value]], destination: Path, options: Mapping[str, OptionValue], ctx: JobContext
) -> None:
    comma = options["decimal"] == "comma"
    protect = options["formulas"] == "protect"
    protected = 0
    with destination.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(
            file,
            delimiter=spreadsheets.DELIMITERS[str(options["delimiter"])],
            lineterminator="\r\n",
        )
        for row in rows:
            out = []
            for value in row:
                text = spreadsheets.format_value(value, comma)
                if protect and isinstance(value, str):
                    safe = spreadsheets.protect_cell(text)
                    protected += safe != text
                    text = safe
                out.append(text)
            writer.writerow(out)
    if protected:
        ctx.warn(
            f"{protected} text cell(s) starting with =, +, - or @ were prefixed with ' so "
            "they open as text, not formulas."
        )


def _records(rows: list[list[Value]]) -> list:
    """Objects if the first row is a usable header (unique, non-empty texts), else lists."""
    if not rows:
        return []
    header = [_text(name) for name in rows[0]]
    usable = len(rows) > 1 and all(name.strip() for name in header)
    if not usable or len(set(header)) != len(header) or max(map(len, rows)) > len(header):
        return rows
    return [
        dict(zip(header, row + [None] * (len(header) - len(row)), strict=True)) for row in rows[1:]
    ]


def _text(value: Value) -> str:
    return spreadsheets.format_value(value, False)


def _html_table(name: str, rows: list[list[Value]], titled: bool) -> str:
    out = [f"<h2>{html.escape(name)}</h2>"] if titled else []
    out.append("<table>")
    for number, row in enumerate(rows):
        tag = "td" if number else "th"
        cells = "".join(f"<{tag}>{html.escape(_text(value))}</{tag}>" for value in row)
        out.append(f"<tr>{cells}</tr>")
    out.append("</table>\n")
    return "\n".join(out)


def _markdown_table(name: str, rows: list[list[Value]], titled: bool) -> str:
    def line(values: list[Value]) -> str:
        texts = [
            re.sub(r"([\\`*_\[\]<>|])", r"\\\1", _text(value)).replace("\n", " ")
            for value in values + [None] * (width - len(values))
        ]
        return "| " + " | ".join(texts) + " |"

    width = max(map(len, rows))
    out = [f"## {name}", ""] if titled else []
    out += [line(rows[0]), "|" + " --- |" * width]
    out += [line(row) for row in rows[1:]]
    return "\n".join(out) + "\n"
