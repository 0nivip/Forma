"""Formats that need no extra programs: more images, text documents, tables, archives, PDF."""

import base64
import csv
import io
import json
import struct
import tarfile
import time
import zipfile

import openpyxl
import pypdfium2 as pdfium
import pytest
from PIL import Image

from fileconverter.conversion import runner
from fileconverter.conversion.backends import archives, tables, textdocs
from fileconverter.conversion.backends.documents import sanitize_html
from fileconverter.conversion.backends.markdown import html_to_markdown, markdown_to_html
from fileconverter.core.errors import InvalidInputError, NoContentError, UnsupportedFormatError
from fileconverter.core.models import ConversionRequest, JobStatus
from fileconverter.gui import i18n
from helpers import docx_paragraph, make_docx, temp_files

NEW_IMAGES = ("jp2", "tga", "qoi", "dds", "pcx", "ppm", "icns", "sgi")


def convert(registry, source, target, options=None, extra=()):
    request = ConversionRequest(source, target, source.parent, options or {}, tuple(extra))
    return runner.run_job(request, registry)


def ok(registry, source, target, options=None, extra=()):
    result = convert(registry, source, target, options, extra)
    assert result.status is JobStatus.SUCCEEDED, result.error
    return result.output_paths[0]


def fails(registry, source, target, error=InvalidInputError):
    before = sorted(source.parent.iterdir())
    result = convert(registry, source, target)
    assert result.status is JobStatus.FAILED
    assert isinstance(result.error, error), repr(result.error)
    assert sorted(source.parent.iterdir()) == before
    assert not temp_files(source.parent)


def write(path, data):
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path


def png_bytes(color="red", size=(8, 8)):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def pdf_text(path):
    pdf = pdfium.PdfDocument(str(path))
    try:
        return "\n".join(page.get_textpage().get_text_bounded() for page in pdf)
    finally:
        pdf.close()


# --- images -----------------------------------------------------------------------


@pytest.mark.parametrize("target", NEW_IMAGES)
def test_new_image_formats_round_trip(registry, tmp_path, target):
    size = (1024, 1024) if target == "icns" else (21, 13)  # ICNS scales to fixed sizes
    picture = Image.new("RGB", size)
    picture.putdata([(x * 9 % 256, x * 5 % 256, x % 256) for x in range(size[0] * size[1])])
    picture.save(tmp_path / "a.png")

    written = ok(registry, tmp_path / "a.png", target)
    assert registry.detect_format(written).id == target
    back = ok(registry, written, "png")

    with Image.open(back) as image:
        assert image.size == size
        assert image.convert("RGB").tobytes() == picture.tobytes()  # all are lossless


@pytest.mark.parametrize("target", NEW_IMAGES)
def test_new_image_formats_do_not_take_metadata_along(registry, tmp_path, target):
    exif = Image.Exif()
    exif[0x010E] = "SECRET-PLACE"
    source = tmp_path / "a.jpg"
    Image.new("RGB", (32, 32), "red").save(source, exif=exif, comment=b"SECRET-PLACE")
    assert b"SECRET-PLACE" in source.read_bytes()
    assert b"SECRET-PLACE" not in ok(registry, source, target).read_bytes()


@pytest.mark.parametrize("target", NEW_IMAGES)
@pytest.mark.parametrize("cut", [20, 60])
def test_damaged_new_images_are_refused_or_converted_but_never_crash(
    registry, tmp_path, target, cut
):
    Image.effect_noise((32, 32), 80).convert("RGB").save(tmp_path / "a.png")
    written = ok(registry, tmp_path / "a.png", target)
    written.write_bytes(written.read_bytes()[:cut])
    result = convert(registry, written, "bmp")
    if result.status is JobStatus.FAILED:
        assert "unexpected" not in str(result.error).lower(), result.error


def test_non_square_icns_is_not_stretched(registry, tmp_path):
    Image.new("RGB", (64, 32), "red").save(tmp_path / "a.png")
    result = convert(registry, tmp_path / "a.png", "icns")
    assert any("square" in text for text in result.warnings)
    with Image.open(result.output_paths[0]) as image:
        rgba = image.convert("RGBA")
        assert rgba.getpixel((rgba.width // 2, 1))[3] == 0  # transparent band
        assert rgba.getpixel((rgba.width // 2, rgba.height // 2))[:3] == (255, 0, 0)


def test_tga_bomb_is_refused(registry, tmp_path):
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 10, 0, 0, 0, 0, 0, 65535, 65535, 24, 0)
    fails(registry, write(tmp_path / "a.tga", header + b"\xff\0\0\0"), "png")


def psd_bytes():
    """A 2 x 1 RGB Photoshop file: red, blue (no layers, uncompressed)."""
    header = b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, 1, 2, 8, 3)
    return header + bytes(12) + b"\0\0" + bytes([255, 0, 0, 0, 0, 255])


def test_psd_is_read(registry, tmp_path):
    written = ok(registry, write(tmp_path / "a.psd", psd_bytes()), "png")
    with Image.open(written) as image:
        assert [image.getpixel((x, 0)) for x in (0, 1)] == [(255, 0, 0), (0, 0, 255)]


def test_eps_is_never_decoded_whatever_its_name(registry, tmp_path):
    eps = b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n%%EndComments\nshowpage\n"
    fails(registry, write(tmp_path / "a.tga", eps), "png")
    fails(registry, write(tmp_path / "a.tga", eps), "pdf")


# --- detection --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        ("note.txt", "BM is how this note starts", "txt"),
        ("note.txt", "P1 is the first priority", "txt"),
        ("note.txt", "Привет".encode("cp1251"), "txt"),
        ("note.txt", "Привет".encode("utf-16"), "txt"),
        ("a.md", "# x", "md"),
        ("a.csv", "a,b", "csv"),
        ("a.json", "[]", "json"),
        ("a.html", "<p>x</p>", "html"),
        ("photo.txt", png_bytes(), "png"),  # content wins over the name
        ("photo.zip", png_bytes(), "png"),
    ],
)
def test_detection(registry, tmp_path, name, content, expected):
    assert registry.detect_format(write(tmp_path / name, content)).id == expected


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.txt", b"MZ\x90\x00\x03\x00\x00\x00"),
        ("a.csv", b"\x00\x01\x02\x03"),
        ("a.exe", b"MZ\x90\x00"),
        ("a.xyz", b"plain text"),
        ("a.jar", b"PK\x03\x04" + bytes(40)),
    ],
)
def test_binary_data_is_not_taken_for_text(registry, tmp_path, name, content):
    with pytest.raises(UnsupportedFormatError):
        registry.detect_format(write(tmp_path / name, content))


def test_docx_named_zip_is_still_a_docx(registry, tmp_path):
    path = make_docx(tmp_path / "a.zip", docx_paragraph("x"))
    assert registry.detect_format(path).id == "docx"


# --- text documents ---------------------------------------------------------------

MARKDOWN = """# Заголовок

Some **bold** and *slanted* text with `code` and a [link](https://example.com/a?b=1&c=2).

- one
- two
    - deep

1. first
2. second

> quoted

| Name | Wert |
| --- | --- |
| Ёлка | 5 |

```
x < y
```
"""


def test_markdown_to_html(registry, tmp_path):
    text = ok(registry, write(tmp_path / "a.md", MARKDOWN), "html").read_text("utf-8")
    for part in (
        "<h1>Заголовок</h1>",
        "<strong>bold</strong>",
        "<em>slanted</em>",
        '<a href="https://example.com/a?b=1&amp;c=2">link</a>',
        "<td>Ёлка</td>",
        "x &lt; y",
        "<blockquote>",
        "<ol>",
    ):
        assert part in text


def test_nested_markdown_lists_are_balanced():
    for text in (MARKDOWN, "- a\n    - b\n- c\n1. d", "1. a\n- b\n        - c\n  - d\n- e"):
        out = markdown_to_html(text)
        for tag in ("ul", "ol", "li"):
            assert out.count(f"<{tag}>") == out.count(f"</{tag}>"), (tag, out)


def test_markdown_survives_a_round_trip():
    once = html_to_markdown(sanitize_html(markdown_to_html(MARKDOWN))[0])
    twice = html_to_markdown(sanitize_html(markdown_to_html(once))[0])
    for part in ("# Заголовок", "**bold**", "- one", "    - deep", "2. second", "| Ёлка | 5 |"):
        assert part in once
        assert part in twice
    assert "> quoted" in once
    assert "```\nx < y\n```" in once


@pytest.mark.parametrize(
    "unit",
    ["[", "![", "[a](", "**a", "__a", "`a", "_a", "|-", "- ", "#", "> ", "*", "<", "\\", "(["],
)
def test_hostile_markdown_is_not_slow(unit):
    start = time.perf_counter()
    for text in (unit * 30_000, f"|\n|{unit * 30_000}x", f"{unit}\n" * 30_000):
        html_to_markdown(sanitize_html(markdown_to_html(text))[0])
    assert time.perf_counter() - start < 20


HOSTILE_HTML = (
    "<title>T</title><script>steal()</script><script src='x'/><p onclick=evil()>Hello</p>"
    "<img src='file:///C:/secret.png'><img src='https://tracker.example/x.png'>"
    "<iframe src='https://evil.example'></iframe><a href='javascript:evil()'>go</a>"
    "<style>@import url(https://evil.example)</style><p>End</p>"
)


@pytest.mark.parametrize("target", ["md", "txt", "pdf"])
def test_hostile_html(registry, tmp_path, target):
    path = ok(
        registry, write(tmp_path / "a.html", HOSTILE_HTML.replace("<script src='x'/>", "")), target
    )
    text = pdf_text(path) if target == "pdf" else path.read_text("utf-8")
    assert "Hello" in text and "End" in text
    raw = path.read_bytes().decode("latin-1")
    for word in ("steal", "evil", "tracker", "secret", "javascript"):
        assert word not in text and word not in raw


def test_markdown_cannot_smuggle_html(registry, tmp_path):
    source = write(tmp_path / "a.md", "<script>alert(1)</script> [x](javascript:alert(1))")
    text = ok(registry, source, "html").read_text("utf-8")
    assert "<script" not in text
    assert "href" not in text  # the dangerous link is left as plain text


def test_self_closing_script_does_not_swallow_the_rest():
    # html.parser only reports the tag as self-closing in this form (usual in EPUB).
    assert "kept" in sanitize_html("<svg/><object/><p>kept</p>")[0]


def test_text_to_pdf_with_cyrillic_and_many_pages(registry, tmp_path):
    lines = "\n".join(f"Строка {number}" for number in range(300))
    path = ok(registry, write(tmp_path / "a.txt", lines), "pdf")
    text = pdf_text(path)
    assert "Строка 0" in text and "Строка 299" in text
    pdf = pdfium.PdfDocument(str(path))
    assert len(pdf) > 3
    pdf.close()


def test_docx_to_pdf_contains_the_text(registry, tmp_path):
    source = make_docx(tmp_path / "a.docx", docx_paragraph("Привет, Größe"))
    assert "Привет, Größe" in pdf_text(ok(registry, source, "pdf"))


def test_embedded_picture_is_drawn_in_the_pdf(registry, tmp_path):
    data = base64.b64encode(png_bytes("red", (3000, 300))).decode()
    source = write(tmp_path / "a.html", f"<p>x</p><img src='data:image/png;base64,{data}'>")
    pdf = pdfium.PdfDocument(str(ok(registry, source, "pdf")))
    image = pdf[0].render().to_pil().convert("RGB")
    colors = {color for _, color in image.getcolors(1 << 24)}
    assert any(r > 200 and g < 60 and b < 60 for r, g, b in colors)
    pdf.close()


def test_legacy_encoding_is_reported(registry, tmp_path, monkeypatch):
    monkeypatch.setattr(textdocs.locale, "getencoding", lambda: "cp1251")
    result = convert(registry, write(tmp_path / "a.txt", "Привет".encode("cp1251")), "md")
    assert "Привет" in result.output_paths[0].read_text("utf-8")
    assert any("not Unicode" in text for text in result.warnings)


def test_too_large_text_is_refused(registry, tmp_path, monkeypatch):
    monkeypatch.setattr(textdocs, "MAX_TEXT_BYTES", 10)
    fails(registry, write(tmp_path / "a.txt", "x" * 11), "md")


def test_text_with_nothing_in_it(registry, tmp_path):
    fails(registry, write(tmp_path / "a.txt", "  \n "), "pdf", NoContentError)


ODT_NS = " ".join(
    f'xmlns:{name}="urn:oasis:names:tc:opendocument:xmlns:{name}:1.0"'
    for name in ("office", "text", "table", "drawing")
)


def make_zip(path, members):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def make_odt(path, body):
    content = (
        f'<office:document-content {ODT_NS} xmlns:xlink="http://www.w3.org/1999/xlink">'
        f"<office:body><office:text>{body}</office:text></office:body>"
        "</office:document-content>"
    )
    return make_zip(path, {"content.xml": content, "Pictures/a.png": png_bytes()})


def test_odt(registry, tmp_path):
    body = (
        '<text:h text:outline-level="1">Глава</text:h><text:p>one<text:s text:c="2"/>two</text:p>'
        "<text:list><text:list-item><text:p>item</text:p></text:list-item></text:list>"
        '<drawing:image xlink:href="Pictures/a.png"/><drawing:image xlink:href="../x.png"/>'
    )
    source = make_odt(tmp_path / "a.odt", body)
    assert registry.detect_format(source).id == "odt"
    text = ok(registry, source, "html").read_text("utf-8")
    assert "<h1>Глава</h1>" in text and "item" in text
    assert text.count("<img ") == 1
    assert "# Глава" in ok(registry, source, "md").read_text("utf-8")


def make_epub(path, chapter):
    return make_zip(
        path,
        {
            "mimetype": "application/epub+zip",
            "META-INF/container.xml": '<c><rootfile full-path="OEBPS/p.opf"/></c>',
            "OEBPS/p.opf": '<package><item id="c" href="text/c.xhtml"/><itemref idref="c"/>'
            '<itemref idref="missing"/></package>',
            "OEBPS/text/c.xhtml": chapter,
            "OEBPS/img/a.png": png_bytes(),
        },
    )


def test_epub(registry, tmp_path):
    chapter = (
        '<html><head><title/><script src="a.js"/></head><body><h1>Глава &amp; 1</h1>'
        '<img src="../img/a.png"/><img src="../../../../etc/x.png"/>'
        '<img src="https://t.example/x.png"/><p>end</p></body></html>'
    )
    source = make_epub(tmp_path / "a.epub", chapter)
    assert registry.detect_format(source).id == "epub"
    text = ok(registry, source, "html").read_text("utf-8")
    assert "Глава &amp; 1" in text and "end" in text
    assert text.count("<img ") == 1 and "t.example" not in text


def test_epub_picture_bomb_is_refused(registry, tmp_path, monkeypatch):
    monkeypatch.setattr(textdocs, "MAX_HTML_CHARS", 20_000)
    fails(registry, make_epub(tmp_path / "a.epub", '<img src="../img/a.png"/>' * 1000), "html")


def test_fb2(registry, tmp_path):
    picture = base64.b64encode(png_bytes()).decode()
    source = write(
        tmp_path / "a.fb2",
        '<?xml version="1.0" encoding="utf-8"?><FictionBook xmlns:l="http://www.w3.org/1999/xlink">'
        "<body><title><p>Книга</p></title><section><p>Текст <strong>жирный</strong></p>"
        '<image l:href="#i"/></section></body>'
        f'<binary id="i" content-type="image/png">{picture}</binary></FictionBook>',
    )
    text = ok(registry, source, "html").read_text("utf-8")
    assert "<h2>Книга</h2>" in text and "<strong>жирный</strong>" in text and "<img " in text
    assert "Книга" in pdf_text(ok(registry, source, "pdf"))


BOMB = (
    '<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>'
    "<FictionBook><body>&b;</body></FictionBook>"
)


@pytest.mark.parametrize(
    "data",
    [
        BOMB,
        BOMB.encode("utf-16"),
        "<FictionBook>" + "<body>" * 5000 + "</body>" * 5000 + "</FictionBook>",
        "<FictionBook><body>",
        "<other/>",
        '<!DOCTYPE x [<!ENTITY a SYSTEM "file:///C:/Windows/win.ini">]><FictionBook>'
        "<body>&a;</body></FictionBook>",
    ],
    ids=["entities", "entities16", "deep", "cut", "other", "xxe"],
)
def test_hostile_fb2_is_refused(registry, tmp_path, data):
    fails(registry, write(tmp_path / "a.fb2", data), "txt")


def test_damaged_zip_documents_are_refused(registry, tmp_path):
    fails(registry, make_zip(tmp_path / "a.epub", {"META-INF/container.xml": "<c/>"}), "txt")
    fails(registry, make_zip(tmp_path / "b.odt", {"content.xml": "<x"}), "txt")
    fails(registry, make_zip(tmp_path / "c.odt", {"content.xml": "<x/>"}), "txt")


# --- tables -----------------------------------------------------------------------


def test_csv_to_xlsx_keeps_text_and_never_creates_formulas(registry, tmp_path):
    source = write(
        tmp_path / "a.csv",
        'name,zip,sum\n"=HYPERLINK(""http://x"")",007,1.5\n"two\nlines",1e5,-3\n@x,+7,-0\n',
    )
    book = openpyxl.load_workbook(ok(registry, source, "xlsx"))
    rows = [[cell.value for cell in row] for row in book.active.rows]
    assert rows == [
        ["name", "zip", "sum"],
        ['=HYPERLINK("http://x")', "007", 1.5],
        ["two\nlines", "1e5", -3],
        ["@x", "+7", "-0"],
    ]
    assert all(cell.data_type != "f" for row in book.active.rows for cell in row)
    with zipfile.ZipFile(tmp_path / "a.xlsx") as archive:
        assert b"<f>" not in archive.read("xl/worksheets/sheet1.xml")


def test_csv_dialects(registry, tmp_path):
    source = write(tmp_path / "a.csv", "a;b\n1,5;2,5\n3;4\n")
    assert json.loads(ok(registry, source, "json").read_text("utf-8")) == [
        {"a": 1.5, "b": 2.5},
        {"a": 3, "b": 4},
    ]
    assert tables.guess_delimiter("a\tb\n1\t2") == "\t"
    assert tables.guess_delimiter('"x;y",2\n"a;b;c",3') == ","
    assert tables.guess_delimiter("single") == ","


@pytest.mark.parametrize(
    "text", ["0", "-1", "1.5", "007", "1.50", "-0", "1e5", "0.1", "123456789012345678", "1,5", ".5"]
)
def test_numbers_are_recognised_only_if_nothing_is_lost(text):
    assert str(tables.parse_value(text, False)) == text


def test_json_to_csv_protects_formulas(registry, tmp_path):
    data = [{"a": "=1+1", "b": {"x": [1]}}, {"a": -5, "c": "\ud800"}, {"a": 10**20, "b": True}]
    source = write(tmp_path / "a.json", json.dumps(data))
    result = convert(registry, source, "csv", {"delimiter": "comma"})
    text = result.output_paths[0].read_text("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == ["a", "b", "c"]
    assert rows[1] == ["'=1+1", '{"x": [1]}', ""]
    assert rows[2] == ["-5", "", "?"]
    assert rows[3][0] == str(10**20)
    assert any("prefixed" in text for text in result.warnings)


@pytest.mark.parametrize("text", ["[" * 100_000, "{", "[1e", "9" * 5000])
def test_bad_json_is_refused(registry, tmp_path, text):
    fails(registry, write(tmp_path / "a.json", text), "csv")


@pytest.mark.parametrize("text", ["[]", "[{}]", "[[]]"])
def test_empty_json_has_no_content(registry, tmp_path, text):
    fails(registry, write(tmp_path / "a.json", text), "md", NoContentError)


def test_table_limit(registry, tmp_path, monkeypatch):
    monkeypatch.setattr(tables, "MAX_CELLS", 5)
    fails(registry, write(tmp_path / "a.csv", "a,b,c\n1,2,3\n"), "json")
    fails(registry, write(tmp_path / "b.json", "[[1,2,3],[4,5,6]]"), "csv")


def test_csv_to_html_and_markdown_are_escaped(registry, tmp_path):
    source = write(tmp_path / "a.csv", "a,b\n<script>x</script>,p|q\n")
    page = ok(registry, source, "html").read_text("utf-8")
    assert "&lt;script&gt;" in page and "<script" not in page
    assert "p\\|q" in ok(registry, source, "md").read_text("utf-8")


def test_xlsx_to_json_with_several_sheets_and_uncalculated_formula(registry, tmp_path):
    book = openpyxl.Workbook()
    book.active.title = "Первый"
    book.active.append(["a", "b"])
    book.active.append([1, "=A2+1"])
    book.create_sheet("Second").append(["only"])
    book.save(tmp_path / "a.xlsx")
    result = convert(registry, tmp_path / "a.xlsx", "json")
    assert json.loads(result.output_paths[0].read_text("utf-8")) == {
        "Первый": [{"a": 1, "b": "=A2+1"}],
        "Second": [["only"]],
    }
    assert any("formula text" in text for text in result.warnings)


# --- archives ---------------------------------------------------------------------


def read_archive(path):
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            return {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
    with tarfile.open(path) as archive:
        return {m.name: archive.extractfile(m).read() for m in archive if m.isfile()}


def make_tar(path, members, mode="w"):
    with tarfile.open(path, mode) as archive:
        for info, data in members:
            if isinstance(info, str):
                info = tarfile.TarInfo(info)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


def test_archives_keep_every_file(registry, tmp_path):
    files = {"a.txt": b"hello", "папка/b.bin": bytes(range(256)) * 9000, "empty": b""}
    source = make_zip(tmp_path / "a.zip", {**files, "dir/": b""})
    tgz = ok(registry, source, "tgz")
    tar = ok(registry, tgz, "tar")
    again = ok(registry, tar, "zip")
    for path in (tgz, tar, again):
        assert read_archive(path) == files
    assert "dir/" in zipfile.ZipFile(again).namelist()


@pytest.mark.parametrize(
    "name", ["../x", "/etc/x", "C:/x", "C:x", "a/../../x", "..\\x", "\\\\s\\x"]
)
def test_unsafe_names_are_refused(registry, tmp_path, name):
    fails(registry, make_tar(tmp_path / "a.tar", [(name, b"x")]), "zip")
    fails(registry, make_zip(tmp_path / "b.zip", {name: b"x"}), "tar")


def test_links_are_left_out(registry, tmp_path):
    link = tarfile.TarInfo("link")
    link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
    source = make_tar(tmp_path / "a.tar", [(link, b""), ("a", b"1")])
    result = convert(registry, source, "zip")
    assert read_archive(result.output_paths[0]) == {"a": b"1"}
    assert any("link" in text for text in result.warnings)


def test_zip_date_with_month_zero(registry, tmp_path):
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as archive:
        info = zipfile.ZipInfo("a")
        info.date_time = (1980, 0, 0, 0, 0, 0)
        archive.writestr(info, b"x")
    assert read_archive(ok(registry, tmp_path / "a.zip", "tar")) == {"a": b"x"}


def test_archive_bombs_are_stopped(registry, tmp_path, monkeypatch):
    monkeypatch.setattr(archives, "MAX_TOTAL_BYTES", 1_000_000)
    with zipfile.ZipFile(tmp_path / "a.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("a", bytes(3_000_000))
    fails(registry, tmp_path / "a.zip", "tgz")
    fails(registry, make_tar(tmp_path / "b.tgz", [("a", bytes(3_000_000))], "w:gz"), "zip")
    # also when the data belongs to an entry that is only skipped
    hidden = tarfile.TarInfo("fifo")
    hidden.type = b"Z"
    fails(registry, make_tar(tmp_path / "c.tgz", [(hidden, bytes(3_000_000))], "w:gz"), "zip")
    monkeypatch.setattr(archives, "MAX_ENTRIES", 2)
    fails(registry, make_zip(tmp_path / "d.zip", dict.fromkeys("abc", "x")), "tar")


@pytest.mark.parametrize("kind", [tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.GNUTYPE_LONGNAME])
def test_giant_tar_headers_are_not_loaded(registry, tmp_path, kind):
    info = tarfile.TarInfo("x")
    info.type = kind
    info.size = archives.MAX_HEADER_BYTES + 1
    fails(registry, write(tmp_path / "a.tar", info.tobuf(tarfile.GNU_FORMAT) + bytes(4096)), "zip")


@pytest.mark.parametrize("name", ["a.zip", "a.tar", "a.tgz"])
def test_damaged_archives_are_refused(registry, tmp_path, name):
    files = {"a": bytes(range(256)) * 100}
    if name.endswith("zip"):
        source = make_zip(tmp_path / name, files)
    else:
        source = make_tar(tmp_path / name, files.items(), "w:gz" if name == "a.tgz" else "w")
    data = bytearray(source.read_bytes())
    fails(
        registry, write(source, bytes(data[: len(data) // 3])), "zip" if name != "a.zip" else "tar"
    )


def test_wrong_tgz_checksum_is_noticed(registry, tmp_path):
    source = make_tar(tmp_path / "a.tgz", [("a", b"hello")], "w:gz")
    data = bytearray(source.read_bytes())
    data[-8] ^= 0xFF  # CRC32
    fails(registry, write(source, bytes(data)), "zip")


def test_gz_that_is_no_tar(registry, tmp_path):
    import gzip

    fails(registry, write(tmp_path / "a.gz", gzip.compress(b"just text" * 200)), "zip")


# --- PDF ----------------------------------------------------------------------------


def make_pdf(path, sizes):
    pdf = pdfium.PdfDocument.new()
    for width, height in sizes:
        pdf.new_page(width, height)
    pdf.save(str(path))
    pdf.close()
    return path


def page_sizes(path):
    pdf = pdfium.PdfDocument(str(path))
    sizes = [tuple(map(round, pdf.get_page_size(i))) for i in range(len(pdf))]
    pdf.close()
    return sizes


def test_pdf_pages_are_extracted(registry, tmp_path):
    source = make_pdf(tmp_path / "a.pdf", [(100, 100), (200, 100), (300, 100)])
    before = source.read_bytes()
    result = ok(registry, source, "pdf", {"pages": "3,1"})
    assert sorted(page_sizes(result)) == [(100, 100), (300, 100)]
    assert result != source and source.read_bytes() == before


def test_pdfs_and_images_are_joined_in_order(registry, tmp_path):
    first = make_pdf(tmp_path / "a.pdf", [(100, 100), (200, 100)])
    image = tmp_path / "b.png"
    Image.new("RGB", (96, 96)).save(image, dpi=(96, 96))
    last = make_pdf(tmp_path / "c.pdf", [(300, 100)])
    sizes = page_sizes(ok(registry, first, "pdf", extra=[image, last]))
    assert sizes[:2] == [(100, 100), (200, 100)] and sizes[3] == (300, 100) and len(sizes) == 4
    assert len(page_sizes(ok(registry, image, "pdf", extra=[first]))) == 3


def test_damaged_pdf_cannot_be_joined(registry, tmp_path):
    first = make_pdf(tmp_path / "a.pdf", [(100, 100)])
    bad = write(tmp_path / "b.pdf", b"%PDF-1.7 rubbish")
    result = convert(registry, first, "pdf", extra=[bad])
    assert result.status is JobStatus.FAILED and isinstance(result.error, InvalidInputError)


def test_pdf_to_text(registry, tmp_path):
    pdf = ok(registry, write(tmp_path / "a.txt", "Привет, мир"), "pdf")
    assert "Привет, мир" in ok(registry, pdf, "txt").read_text("utf-8")
    fails(registry, make_pdf(tmp_path / "b.pdf", [(100, 100)]), "txt", NoContentError)


# --- interface ----------------------------------------------------------------------


def test_every_route_text_has_a_russian_translation(registry):
    texts = set()
    for fmt in registry._formats.values():
        for target in registry.targets_for(fmt.id):
            route, _ = registry.find_route(fmt.id, target.id)
            texts.update(route.notes)
            for option in route.options:
                texts.add(option.label)
                if getattr(option, "help", ""):
                    texts.add(option.help)
                texts.update(label for _, label in getattr(option, "choices", ()))
    assert sorted(text for text in texts if text not in i18n.RU) == []
