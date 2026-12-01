"""Text documents: TXT, Markdown, HTML, DOCX, ODT, EPUB, FB2 -> TXT, Markdown, HTML, PDF.

Every source is first turned into the same small, sanitized HTML (documents.sanitize_html:
no scripts, no remote or local references, only embedded images); every target is written
from that. PDF is drawn by Qt's text engine in a separate process that is killed on cancel
or timeout. It shows text, lists, tables and pictures, not the original page layout.
"""

import base64
import contextlib
import html
import locale
import posixpath
import re
import urllib.parse
import zipfile
from collections.abc import Iterator, Mapping
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from fileconverter.conversion.backends import documents
from fileconverter.conversion.backends.markdown import html_to_markdown, markdown_to_html
from fileconverter.conversion.backends.pdf import check_written_pdf
from fileconverter.core.converter import JobContext
from fileconverter.core.errors import InvalidInputError, NoContentError
from fileconverter.core.models import OptionValue, Route

MAX_TEXT_BYTES = 20 * 1024 * 1024
MAX_HTML_CHARS = 60_000_000  # including embedded pictures
PDF_TIMEOUT_S = 180.0

NOTE_PDF = "Text, lists, tables and pictures; the original page layout is not reproduced."
NOTE_HTML = documents.NOTE_HTML
NOTE_TXT = documents.NOTE_TXT
NOTE_MD = "Markdown: headings, lists, tables and links; pictures are dropped."
NOTES = {"pdf": NOTE_PDF, "html": NOTE_HTML, "txt": NOTE_TXT, "md": NOTE_MD}

SOURCES = ("docx", "txt", "md", "html", "odt", "epub", "fb2")
TARGETS = ("pdf", "html", "txt", "md")
_IMAGE_TYPES = {
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".gif": "gif",
    ".bmp": "bmp",
    ".webp": "webp",
}


class TextDocumentConverter:
    def __init__(self, skip: frozenset[tuple[str, str]] = frozenset()) -> None:
        self._skip = skip  # routes that a better engine provides

    def routes(self) -> Iterator[Route]:
        for source in SOURCES:
            for target in TARGETS:
                if source == target or (source == "docx" and target in ("html", "txt")):
                    continue  # the latter: DocumentConverter
                if (source, target) not in self._skip:
                    yield Route(source, target, notes=(NOTES[target],))

    def convert(
        self,
        source: Path,
        destination: Path,
        route: Route,
        options: Mapping[str, OptionValue],
        ctx: JobContext,
    ) -> None:
        body = _load_body(source, route.source, ctx)
        ctx.raise_if_cancelled()
        body, dropped = documents.sanitize_html(body)
        if len(body) > MAX_HTML_CHARS:
            raise InvalidInputError(f"'{source.name}' is too large to process safely.")
        if dropped:
            ctx.warn(f"{dropped} image(s) that are not part of the file were left out.")
        text = documents.html_to_text(body)
        if not text.strip() and "<img" not in body:
            raise NoContentError(f"'{source.name}' contains no text or images to export.")
        ctx.raise_if_cancelled()
        if route.target == "pdf":
            page = documents.HTML_PAGE.format(title=html.escape(source.stem), body=body)
            data, _ = documents.run_child(pdf_child, (page,), source, ctx, PDF_TIMEOUT_S)
            destination.write_bytes(data)
            check_written_pdf(destination, ctx)
            return
        if route.target == "html":
            content = documents.HTML_PAGE.format(title=html.escape(source.stem), body=body)
        elif route.target == "md":
            content = html_to_markdown(body)
        else:
            content = text
        if not content.strip():
            raise NoContentError(f"'{source.name}' contains no text or images to export.")
        destination.write_text(content, encoding="utf-8", newline="\n")


# --- reading --------------------------------------------------------------------


def _load_body(source: Path, format_id: str, ctx: JobContext) -> str:
    if format_id == "docx":
        documents.check_archive_size(source)
        return documents.docx_to_html(source, ctx)
    try:
        if format_id == "txt":
            return _paragraphs(read_text(source, ctx))
        if format_id == "md":
            return markdown_to_html(read_text(source, ctx))
        if format_id == "html":
            return read_text(source, ctx)
        if format_id == "fb2":
            return _Fb2(_parse_xml(_read_limited(source))).body()
        documents.check_archive_size(source)
        with zipfile.ZipFile(source) as archive:
            if format_id == "odt":
                return _Odt(archive).body()
            return _epub_body(archive, ctx)
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        ElementTree.ParseError,
        KeyError,
        RuntimeError,  # encrypted ZIP entries; NotImplementedError and RecursionError
        EOFError,
        StopIteration,
        ValueError,
        OSError,
        zipfile.zlib.error,
    ) as exc:
        raise InvalidInputError(f"'{source.name}' is damaged or not a supported document.") from exc


def _read_limited(source: Path) -> bytes:
    with source.open("rb") as file:
        data = file.read(MAX_TEXT_BYTES + 1)
    if len(data) > MAX_TEXT_BYTES:
        raise InvalidInputError(f"'{source.name}' is too large to process safely.")
    return data


def read_text(source: Path, ctx: JobContext) -> str:
    """UTF-8, UTF-16 with BOM, otherwise the legacy encoding of this Windows."""
    data = _read_limited(source)
    utf16 = data.startswith((b"\xff\xfe", b"\xfe\xff"))
    encoding = "utf-16" if utf16 else "utf-8-sig"
    with contextlib.suppress(UnicodeDecodeError):
        return _clean(data.decode(encoding))
    legacy = locale.getencoding()
    ctx.warn(f"The text is not Unicode; it was read as {legacy}.")
    return _clean(data.decode(legacy, errors="replace"))


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)


def _paragraphs(text: str) -> str:
    blocks = re.split(r"\n[ \t]*\n", text.strip("\n"))
    return "".join(
        "<p>" + "<br>".join(_keep_indent(line) for line in block.split("\n")) + "</p>"
        for block in blocks
        if block.strip()
    )


def _keep_indent(line: str) -> str:
    line = line.expandtabs(4)
    stripped = line.lstrip(" ")
    return " " * (len(line) - len(stripped)) + html.escape(stripped, quote=False)


def _parse_xml(data: bytes) -> ElementTree.Element:
    # No document needs a DTD here; refusing it rules out entity tricks altogether.
    if b"<!ENTITY" in data or "<!ENTITY".encode("utf-16-le") in data:
        raise ValueError("entity declarations are not allowed")
    if "<!ENTITY".encode("utf-16-be") in data:
        raise ValueError("entity declarations are not allowed")
    return ElementTree.fromstring(data)


def _read_member(archive: zipfile.ZipFile, name: str) -> bytes:
    """Read an entry; the declared size can lie, so the real one is limited."""
    with archive.open(name) as file:
        data = file.read(MAX_TEXT_BYTES + 1)
    if len(data) > MAX_TEXT_BYTES:
        raise ValueError(f"{name} is too large")
    return data


def _tag(element: ElementTree.Element) -> str:
    return element.tag.rpartition("}")[2] if isinstance(element.tag, str) else ""


def _attribute(element: ElementTree.Element, name: str) -> str:
    for key, value in element.attrib.items():
        if key.rpartition("}")[2] == name:
            return value
    return ""


class _Pictures:
    """Turns embedded pictures into data: URIs, limiting their total size: one picture may
    be referenced any number of times."""

    def __init__(self) -> None:
        self._left = MAX_HTML_CHARS

    def uri(self, kind: str, data: bytes) -> str:
        self._left -= len(data) * 4 // 3 + 100
        if self._left < 0:
            raise ValueError("too many pictures")
        return _data_uri(kind, data)


def _data_uri(kind: str, data: bytes) -> str:
    return f"data:image/{kind};base64,{base64.b64encode(data).decode('ascii')}"


class _XmlToHtml:
    """Turns a tree of named XML elements into HTML with a tag table. Not recursive for
    siblings; depth is limited, so a crafted file cannot exhaust the stack."""

    BLOCKS: Mapping[str, str] = {}
    INLINE: Mapping[str, str] = {}
    SKIP: frozenset[str] = frozenset()
    MAX_DEPTH = 100

    def special(self, element: ElementTree.Element, depth: int) -> str | None:
        return None

    def render(self, element: ElementTree.Element, depth: int = 0) -> str:
        if depth > self.MAX_DEPTH:
            raise ValueError("the document is nested too deeply")
        name = _tag(element)
        if name in self.SKIP or not name:
            return ""
        replaced = self.special(element, depth)
        if replaced is not None:
            return replaced
        inner = self.children(element, depth)
        tag = self.BLOCKS.get(name) or self.INLINE.get(name)
        return f"<{tag}>{inner}</{tag}>" if tag else inner

    def children(self, element: ElementTree.Element, depth: int) -> str:
        out = [html.escape(element.text or "", quote=False)]
        for child in element:
            out.append(self.render(child, depth + 1))
            out.append(html.escape(child.tail or "", quote=False))
        return "".join(out)


class _Odt(_XmlToHtml):
    BLOCKS = {
        "p": "p",
        "list": "ul",
        "list-item": "li",
        "table": "table",
        "table-row": "tr",
        "table-cell": "td",
    }
    SKIP = frozenset({"annotation", "tracked-changes", "sequence-decls", "forms", "note-citation"})

    def __init__(self, archive: zipfile.ZipFile) -> None:
        self._archive = archive
        self._pictures = _Pictures()
        self._root = _parse_xml(_read_member(archive, "content.xml"))

    def body(self) -> str:
        for element in self._root.iter():
            if _tag(element) == "body":
                for child in element:
                    if _tag(child) == "text":
                        return self.render(child)
        raise ValueError("not a text document")

    def special(self, element, depth):
        name = _tag(element)
        if name == "h":
            level = _attribute(element, "outline-level")
            level = level if level in ("1", "2", "3", "4", "5", "6") else "6"
            return f"<h{level}>{self.children(element, depth)}</h{level}>"
        if name == "s":
            count = _attribute(element, "c")
            return " " * min(int(count) if count.isdigit() else 1, 100)
        if name == "tab":
            return " " * 4
        if name == "line-break":
            return "<br>"
        if name == "a" and "xlink" in "".join(element.attrib):
            href = html.escape(_attribute(element, "href"))
            return f'<a href="{href}">{self.children(element, depth)}</a>'
        if name == "image":
            path = _attribute(element, "href")
            kind = _IMAGE_TYPES.get(posixpath.splitext(path)[1].lower())
            if kind and path in self._archive.namelist():
                return f'<img src="{self._pictures.uri(kind, _read_member(self._archive, path))}">'
            return ""
        return None


class _Fb2(_XmlToHtml):
    BLOCKS = {
        "p": "p",
        "v": "p",
        "subtitle": "h3",
        "text-author": "p",
        "cite": "blockquote",
        "epigraph": "blockquote",
        "table": "table",
        "tr": "tr",
        "td": "td",
        "th": "th",
    }
    INLINE = {"strong": "strong", "emphasis": "em", "sub": "sub", "sup": "sup", "code": "code"}

    def __init__(self, root: ElementTree.Element) -> None:
        if _tag(root) != "FictionBook":
            raise ValueError("not an FB2 book")
        self._root = root
        self._pictures = _Pictures()
        self._images = {_attribute(child, "id"): child for child in root if _tag(child) == "binary"}

    def body(self) -> str:
        return "".join(self.render(child) for child in self._root if _tag(child) == "body")

    def special(self, element, depth):
        name = _tag(element)
        if name == "title":
            lines = [self.children(p, depth) for p in element if _tag(p) == "p"]
            return f"<h2>{'<br>'.join(lines)}</h2>"
        if name == "empty-line":
            return "<p></p>"
        if name == "image":
            binary = self._images.get(_attribute(element, "href").removeprefix("#"))
            if binary is None:
                return ""
            kind = _attribute(binary, "content-type").rpartition("/")[2].replace("jpg", "jpeg")
            if kind not in _IMAGE_TYPES.values():
                return ""
            return f'<img src="{self._pictures.uri(kind, base64.b64decode(binary.text or ""))}">'
        return None


def _epub_body(archive: zipfile.ZipFile, ctx: JobContext) -> str:
    names = set(archive.namelist())
    if "META-INF/encryption.xml" in names and b"EncryptedData" in _read_member(
        archive, "META-INF/encryption.xml"
    ):
        ctx.warn("Parts of the book are encrypted and may be missing.")
    container = _parse_xml(_read_member(archive, "META-INF/container.xml"))
    package_path = next(
        _attribute(element, "full-path")
        for element in container.iter()
        if _tag(element) == "rootfile"
    )
    package = _parse_xml(_read_member(archive, package_path))
    folder = posixpath.dirname(package_path)
    items = {
        element.get("id"): element.get("href", "")
        for element in package.iter()
        if _tag(element) == "item"
    }
    chapters, size = [], 0
    pictures = _Pictures()
    for element in package.iter():
        if _tag(element) != "itemref":
            continue
        ctx.raise_if_cancelled()
        path = _inside(folder, items.get(element.get("idref"), ""))
        if path not in names:
            continue
        chapter = _read_member(archive, path).decode("utf-8", errors="replace")
        images = _EmbedImages(archive, names, posixpath.dirname(path), pictures)
        images.feed(chapter)
        images.close()
        chapters.append("".join(images.out))
        size += len(chapters[-1])
        if size > MAX_HTML_CHARS:
            raise ValueError("the book is too large")
    return "\n".join(chapters)


def _inside(folder: str, href: str) -> str:
    """Path of a reference within the archive ('' if it points outside)."""
    path = urllib.parse.unquote(href.partition("#")[0])
    joined = posixpath.normpath(posixpath.join(folder, path))
    return "" if joined.startswith(("..", "/")) else joined


class _EmbedImages(HTMLParser):
    """Copies a chapter, replacing references to the book's own pictures by their data."""

    def __init__(
        self, archive: zipfile.ZipFile, names: set[str], folder: str, pictures: _Pictures
    ) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self._archive, self._names, self._folder = archive, names, folder
        self._pictures = pictures

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            path = _inside(self._folder, dict(attrs).get("src") or "")
            kind = _IMAGE_TYPES.get(posixpath.splitext(path)[1].lower())
            if kind and path in self._names:
                uri = self._pictures.uri(kind, _read_member(self._archive, path))
                self.out.append(f'<img src="{uri}">')
        else:
            self.out.append(self.get_starttag_text() or "")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        self.out.append(data)

    def handle_entityref(self, name):
        self.out.append(f"&{name};")

    def handle_charref(self, name):
        self.out.append(f"&#{name};")


# --- PDF (runs in a child process) ------------------------------------------------


def pdf_child(page: str, connection) -> None:
    import os
    import traceback

    try:
        if os.name == "nt":
            os.environ["QT_QPA_PLATFORM"] = "windows"  # real fonts; no window is opened
        connection.send(("ok", _render_pdf(page), []))
    except Exception as exc:
        connection.send(("error", f"{type(exc).__name__}: {exc}", traceback.format_exc()))
    finally:
        connection.close()


def _render_pdf(page: str) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QMarginsF, QSizeF, Qt
    from PySide6.QtGui import (
        QColor,
        QFont,
        QGuiApplication,
        QImage,
        QPageLayout,
        QPageSize,
        QPalette,
        QPdfWriter,
        QTextDocument,
    )

    class Document(QTextDocument):
        """Loads embedded pictures only: never a file or a network address."""

        max_width = 0

        def loadResource(self, kind, url):
            text = url.toString()
            if not text.startswith("data:image/"):
                return QImage()
            data = QByteArray.fromBase64(text.partition(",")[2].encode("ascii"))
            image = QImage.fromData(data)  # Qt refuses to allocate more than 256 MB
            if image.width() > self.max_width:
                mode = Qt.TransformationMode.SmoothTransformation
                image = image.scaledToWidth(self.max_width, mode)
            return image

    _app = QGuiApplication.instance() or QGuiApplication(["forma-pdf"])
    palette = QPalette(QColor("white"))  # the result must not depend on the Windows theme
    palette.setColor(QPalette.ColorRole.Text, QColor("black"))
    palette.setColor(QPalette.ColorRole.Link, QColor("#0b57d0"))
    QGuiApplication.setPalette(palette)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setResolution(96)
    writer.setCreator("Forma")
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(18, 18, 18, 18), QPageLayout.Unit.Millimeter)
    area = QSizeF(writer.pageLayout().paintRectPixels(96).size())
    document = Document()
    document.max_width = int(area.width()) - 10
    document.setDocumentMargin(0)
    document.setDefaultFont(QFont("Segoe UI", 11))
    document.setPageSize(area)
    document.setHtml(page)
    document.print_(writer)
    buffer.close()
    return data.data()
