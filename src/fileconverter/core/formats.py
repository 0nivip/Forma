"""Static descriptions of the file formats the application knows about."""

from dataclasses import dataclass
from enum import Enum

# A signature is a set of (offset, bytes) checks that must ALL match the file header.
# Example: WebP files start with b"RIFF" at offset 0 and contain b"WEBP" at offset 8.
# An offset of None means "anywhere in the header", for fields without a fixed position.
type Signature = tuple[tuple[int | None, bytes], ...]


class FormatFamily(Enum):
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"  # a container that usually holds video (and often audio)
    DOCUMENT = "document"
    ARCHIVE = "archive"


@dataclass(frozen=True)
class Format:
    id: str  # stable identifier used everywhere in code, e.g. "jpeg"
    display_name: str  # human-readable name, e.g. "JPEG"
    family: FormatFamily
    extensions: tuple[str, ...]  # lowercase, with dot; the first one is used for output files
    # Any one matching signature identifies the format. Output-only formats have none.
    signatures: tuple[Signature, ...]
    # For ZIP-based formats (DOCX, XLSX): an entry the archive must contain.
    zip_member: str | None = None
    # The content alone is not enough (e.g. every ZIP-based format looks like a ZIP): the
    # file name must have one of the extensions, too.
    needs_extension: bool = False
    # No signature exists; recognised by extension. "text": the content must look like text.
    by_extension: str = ""  # "", "text" or "binary"

    @property
    def can_be_source(self) -> bool:
        return bool(self.signatures or self.by_extension)

    @property
    def preferred_extension(self) -> str:
        return self.extensions[0]

    def matches_header(self, header: bytes) -> bool:
        return self.match_strength(header) > 0

    def match_strength(self, header: bytes) -> int:
        """Number of signature bytes that matched (0 = no match).

        Several formats share a container (MP4/MOV/M4A, MKV/WebM, Ogg/Opus); the more
        specific signature matches more bytes, so the registry can prefer it.
        """
        return max(
            (
                sum(len(magic) for _, magic in signature)
                for signature in self.signatures
                if all(_matches(header, offset, magic) for offset, magic in signature)
            ),
            default=0,
        )


def _matches(header: bytes, offset: int | None, magic: bytes) -> bool:
    if offset is None:
        return magic in header
    return header[offset : offset + len(magic)] == magic


# --- images -----------------------------------------------------------------

PNG = Format(
    id="png",
    display_name="PNG",
    family=FormatFamily.IMAGE,
    extensions=(".png",),
    signatures=(((0, b"\x89PNG\r\n\x1a\n"),),),
)

JPEG = Format(
    id="jpeg",
    display_name="JPEG",
    family=FormatFamily.IMAGE,
    extensions=(".jpg", ".jpeg", ".jpe", ".jfif"),
    signatures=(((0, b"\xff\xd8\xff"),),),
)

WEBP = Format(
    id="webp",
    display_name="WebP",
    family=FormatFamily.IMAGE,
    extensions=(".webp",),
    signatures=(((0, b"RIFF"), (8, b"WEBP")),),
)

BMP = Format(
    id="bmp",
    display_name="BMP",
    family=FormatFamily.IMAGE,
    extensions=(".bmp", ".dib"),
    signatures=(((0, b"BM"),),),
)

TIFF = Format(
    id="tiff",
    display_name="TIFF",
    family=FormatFamily.IMAGE,
    extensions=(".tif", ".tiff"),
    signatures=(
        ((0, b"II*\x00"),),  # little-endian
        ((0, b"MM\x00*"),),  # big-endian
    ),
)

AVIF = Format(
    id="avif",
    display_name="AVIF",
    family=FormatFamily.IMAGE,
    extensions=(".avif",),
    signatures=(
        ((4, b"ftyp"), (8, b"avif")),  # still image
        ((4, b"ftyp"), (8, b"avis")),  # image sequence (animation)
        ((4, b"ftyp"), (8, b"mif1"), (None, b"avif")),  # generic HEIF brand, AVIF compatible
    ),
)

GIF = Format(
    id="gif",
    display_name="GIF",
    family=FormatFamily.IMAGE,
    extensions=(".gif",),
    signatures=(((0, b"GIF87a"),), ((0, b"GIF89a"),)),
)

ICO = Format(
    id="ico",
    display_name="ICO",
    family=FormatFamily.IMAGE,
    extensions=(".ico",),
    signatures=(((0, b"\x00\x00\x01\x00"),),),  # reserved=0, type=1 (icon)
)

JPEG2000 = Format(
    id="jp2",
    display_name="JPEG 2000",
    family=FormatFamily.IMAGE,
    extensions=(".jp2", ".j2k", ".jpx", ".jpf"),
    signatures=(((0, b"\x00\x00\x00\x0cjP  \r\n\x87\n"),), ((0, b"\xff\x4f\xff\x51"),)),
)

# TGA files have no signature at their beginning.
TGA = Format("tga", "TGA", FormatFamily.IMAGE, (".tga",), (), by_extension="binary")
QOI = Format("qoi", "QOI", FormatFamily.IMAGE, (".qoi",), (((0, b"qoif"),),))
DDS = Format("dds", "DDS", FormatFamily.IMAGE, (".dds",), (((0, b"DDS "),),))
PCX = Format(
    "pcx", "PCX", FormatFamily.IMAGE, (".pcx",), (((0, b"\x0a\x05\x01"),), ((0, b"\x0a\x03\x01"),))
)
PPM = Format(
    "ppm",
    "PPM",
    FormatFamily.IMAGE,
    (".ppm", ".pgm", ".pbm", ".pnm"),
    tuple(((0, b"P%d%c" % (n, space)),) for n in range(1, 7) for space in b"\n\r\t "),
)
ICNS = Format("icns", "ICNS", FormatFamily.IMAGE, (".icns",), (((0, b"icns"),),))
SGI = Format("sgi", "SGI", FormatFamily.IMAGE, (".sgi", ".rgb", ".bw"), (((0, b"\x01\xda"),),))
PSD = Format("psd", "PSD", FormatFamily.IMAGE, (".psd",), (((0, b"8BPS\x00\x01"),),))
CUR = Format(
    "cur",
    "CUR",
    FormatFamily.IMAGE,
    (".cur",),
    (((0, b"\x00\x00\x02\x00"),),),
    needs_extension=True,
)

# --- video containers ---------------------------------------------------------
# Signatures only pick a likely container; ffprobe validates the actual streams
# before anything is converted.

EBML = b"\x1a\x45\xdf\xa3"  # Matroska/WebM header

MP4 = Format(
    id="mp4",
    display_name="MP4",
    family=FormatFamily.VIDEO,
    extensions=(".mp4", ".m4v"),
    signatures=(((4, b"ftyp"),),),  # generic ISO media; brand-specific formats win
)

MKV = Format(
    id="mkv",
    display_name="MKV",
    family=FormatFamily.VIDEO,
    extensions=(".mkv",),
    signatures=(((0, EBML),),),
)

WEBM = Format(
    id="webm",
    display_name="WebM",
    family=FormatFamily.VIDEO,
    extensions=(".webm",),
    signatures=(((0, EBML), (None, b"webm")),),  # EBML DocType "webm"
)

MOV = Format(
    id="mov",
    display_name="MOV",
    family=FormatFamily.VIDEO,
    extensions=(".mov", ".qt"),
    signatures=(
        ((4, b"ftyp"), (8, b"qt  ")),
        ((4, b"moov"),),  # older QuickTime files without an ftyp box
        ((4, b"wide"),),
        ((4, b"mdat"),),
    ),
)

AVI = Format(
    id="avi",
    display_name="AVI",
    family=FormatFamily.VIDEO,
    extensions=(".avi",),
    signatures=(((0, b"RIFF"), (8, b"AVI ")),),
)

M4V = Format("m4v", "M4V", FormatFamily.VIDEO, (".m4v",), (((4, b"ftyp"), (8, b"M4V ")),))
GP3 = Format(
    "3gp",
    "3GP",
    FormatFamily.VIDEO,
    (".3gp", ".3g2"),
    (((4, b"ftyp"), (8, b"3gp")), ((4, b"ftyp"), (8, b"3g2"))),
)
FLV = Format("flv", "FLV", FormatFamily.VIDEO, (".flv",), (((0, b"FLV\x01"),),))
ASF = b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"
WMV = Format(
    "wmv", "WMV", FormatFamily.VIDEO, (".wmv", ".asf"), (((0, ASF),),), needs_extension=True
)
MPG = Format(
    "mpg",
    "MPEG",
    FormatFamily.VIDEO,
    (".mpg", ".mpeg", ".vob"),
    (((0, b"\x00\x00\x01\xba"),), ((0, b"\x00\x00\x01\xb3"),)),
)
TS = Format(
    "ts", "MPEG-TS", FormatFamily.VIDEO, (".ts", ".m2ts", ".mts"),
    (((0, b"G"), (188, b"G"), (376, b"G")), ((4, b"G"), (196, b"G"), (388, b"G"))),
    needs_extension=True,
)  # fmt: skip

# --- audio --------------------------------------------------------------------

MP3 = Format(
    id="mp3",
    display_name="MP3",
    family=FormatFamily.AUDIO,
    extensions=(".mp3",),
    signatures=(
        ((0, b"ID3"),),  # ID3v2 tag in front of the audio
        ((0, b"\xff\xfb"),),  # MPEG-1 Layer III frame sync
        ((0, b"\xff\xfa"),),
        ((0, b"\xff\xf3"),),  # MPEG-2 Layer III
        ((0, b"\xff\xf2"),),
    ),
)

WAV = Format(
    id="wav",
    display_name="WAV",
    family=FormatFamily.AUDIO,
    extensions=(".wav",),
    signatures=(((0, b"RIFF"), (8, b"WAVE")),),
)

FLAC = Format(
    id="flac",
    display_name="FLAC",
    family=FormatFamily.AUDIO,
    extensions=(".flac",),
    signatures=(((0, b"fLaC"),),),
)

AAC = Format(
    id="aac",
    display_name="AAC",
    family=FormatFamily.AUDIO,
    extensions=(".aac",),
    signatures=tuple(((0, bytes([0xFF, second])),) for second in (0xF1, 0xF9, 0xF0, 0xF8)),
)

M4A = Format(
    id="m4a",
    display_name="M4A",
    family=FormatFamily.AUDIO,
    extensions=(".m4a",),
    signatures=(((4, b"ftyp"), (8, b"M4A ")),),
)

OGG = Format(
    id="ogg",
    display_name="OGG",
    family=FormatFamily.AUDIO,
    extensions=(".ogg", ".oga"),
    signatures=(((0, b"OggS"),),),
)

OPUS = Format(
    id="opus",
    display_name="Opus",
    family=FormatFamily.AUDIO,
    extensions=(".opus",),
    signatures=(((0, b"OggS"), (28, b"OpusHead")),),  # Ogg stream whose first packet is Opus
)

WMA = Format("wma", "WMA", FormatFamily.AUDIO, (".wma",), (((0, ASF),),), needs_extension=True)
AIFF = Format(
    "aiff",
    "AIFF",
    FormatFamily.AUDIO,
    (".aiff", ".aif"),
    (((0, b"FORM"), (8, b"AIFF")), ((0, b"FORM"), (8, b"AIFC"))),
)
AMR = Format("amr", "AMR", FormatFamily.AUDIO, (".amr",), (((0, b"#!AMR"),),))
AC3 = Format(
    "ac3", "AC-3", FormatFamily.AUDIO, (".ac3",), (((0, b"\x0b\x77"),),), needs_extension=True
)
MKA = Format("mka", "MKA", FormatFamily.AUDIO, (".mka",), (((0, EBML),),), needs_extension=True)

# --- documents ----------------------------------------------------------------

ZIP = b"PK\x03\x04"

PDF = Format(
    id="pdf",
    display_name="PDF",
    family=FormatFamily.DOCUMENT,
    extensions=(".pdf",),
    signatures=(((0, b"%PDF-"),),),
)

DOCX = Format(
    id="docx",
    display_name="DOCX",
    family=FormatFamily.DOCUMENT,
    extensions=(".docx",),
    signatures=(((0, ZIP),),),
    zip_member="word/document.xml",
)

XLSX = Format(
    id="xlsx",
    display_name="XLSX",
    family=FormatFamily.DOCUMENT,
    extensions=(".xlsx",),
    signatures=(((0, ZIP),),),
    zip_member="xl/workbook.xml",
)

PPTX = Format(
    "pptx", "PPTX", FormatFamily.DOCUMENT, (".pptx",), (((0, ZIP),),), "ppt/presentation.xml"
)
ODS = Format("ods", "ODS", FormatFamily.DOCUMENT, (".ods",), (((0, ZIP),),), "content.xml", True)
ODP = Format("odp", "ODP", FormatFamily.DOCUMENT, (".odp",), (((0, ZIP),),), "content.xml", True)
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # one container for DOC, XLS, PPT, MSI, ...
DOC = Format("doc", "DOC", FormatFamily.DOCUMENT, (".doc",), (((0, OLE),),), needs_extension=True)
XLS = Format("xls", "XLS", FormatFamily.DOCUMENT, (".xls",), (((0, OLE),),), needs_extension=True)
PPT = Format("ppt", "PPT", FormatFamily.DOCUMENT, (".ppt",), (((0, OLE),),), needs_extension=True)
RTF = Format("rtf", "RTF", FormatFamily.DOCUMENT, (".rtf",), (((0, b"{\\rtf"),),))
ODT = Format("odt", "ODT", FormatFamily.DOCUMENT, (".odt",), (((0, ZIP),),), "content.xml", True)
EPUB = Format(
    "epub", "EPUB", FormatFamily.DOCUMENT, (".epub",), (((0, ZIP),),), "META-INF/container.xml"
)


def _text(id_: str, name: str, *extensions: str) -> Format:
    return Format(id_, name, FormatFamily.DOCUMENT, extensions, (), by_extension="text")


TXT = _text("txt", "TXT", ".txt", ".log")
MD = _text("md", "Markdown", ".md", ".markdown")
HTML = _text("html", "HTML", ".html", ".htm", ".xhtml")
CSV = _text("csv", "CSV", ".csv", ".tsv")
JSON = _text("json", "JSON", ".json")
FB2 = _text("fb2", "FB2", ".fb2")

# --- archives -----------------------------------------------------------------

ZIP_ARCHIVE = Format(
    "zip", "ZIP", FormatFamily.ARCHIVE, (".zip",), (((0, ZIP),),), needs_extension=True
)
TAR = Format(
    "tar", "TAR", FormatFamily.ARCHIVE, (".tar",), (((257, b"ustar"),),), needs_extension=True
)
TGZ = Format(
    "tgz",
    "TGZ",
    FormatFamily.ARCHIVE,
    (".tgz", ".gz"),
    (((0, b"\x1f\x8b\x08"),),),
    needs_extension=True,
)

IMAGE_FORMATS: tuple[Format, ...] = (
    (PNG, JPEG, WEBP, AVIF, GIF, BMP, TIFF, ICO)
    + (JPEG2000, TGA, QOI, DDS, PCX, PPM, ICNS, SGI, PSD, CUR)
)  # fmt: skip
VIDEO_FORMATS: tuple[Format, ...] = (
    (MP4, MKV, WEBM, MOV, AVI) + (M4V, WMV, FLV, MPG, TS, GP3)
)  # fmt: skip
AUDIO_FORMATS: tuple[Format, ...] = (
    (MP3, WAV, FLAC, AAC, M4A, OGG, OPUS) + (WMA, AIFF, AC3, MKA, AMR)
)  # fmt: skip
DOCUMENT_FORMATS: tuple[Format, ...] = (
    (PDF, DOCX, XLSX, TXT, HTML, CSV) + (MD, JSON, ODT, EPUB, FB2)
    + (PPTX, RTF, ODS, ODP, DOC, XLS, PPT)
)  # fmt: skip
ARCHIVE_FORMATS: tuple[Format, ...] = (ZIP_ARCHIVE, TGZ, TAR)
# Order is the display order in the UI; detection does not depend on it.
BUILTIN_FORMATS: tuple[Format, ...] = (
    IMAGE_FORMATS + VIDEO_FORMATS + AUDIO_FORMATS + DOCUMENT_FORMATS + ARCHIVE_FORMATS
)

# Enough bytes to check every signature above (Opus needs offset 28 + 8,
# the Matroska DocType is usually within the first 40 bytes, TAR offset 257 + 5).
HEADER_SIZE = 512
