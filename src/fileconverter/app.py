"""Composition root: the one place that wires formats and backends together."""

from fileconverter.conversion.backends.archives import ArchiveConverter
from fileconverter.conversion.backends.documents import DocumentConverter
from fileconverter.conversion.backends.images import register_images
from fileconverter.conversion.backends.media import MediaConverter, register_media
from fileconverter.conversion.backends.office import OfficeConverter, register_office
from fileconverter.conversion.backends.pdf import PdfConverter
from fileconverter.conversion.backends.spreadsheets import SpreadsheetConverter
from fileconverter.conversion.backends.tables import TableConverter
from fileconverter.conversion.backends.textdocs import TextDocumentConverter
from fileconverter.core.formats import BUILTIN_FORMATS, FormatFamily
from fileconverter.core.registry import FormatRegistry
from fileconverter.infrastructure import paths
from fileconverter.infrastructure.ffmpeg import FFmpegTools
from fileconverter.infrastructure.libreoffice import LibreOffice


def reload_engines(
    registry: FormatRegistry, ffmpeg: FFmpegTools | None, office: LibreOffice | None
) -> None:
    """Use the engines found now, without restarting the program."""
    families = (FormatFamily.VIDEO, FormatFamily.AUDIO)
    registry.replace_converters(
        MediaConverter, [fmt.id for fmt in registry.formats() if fmt.family in families]
    )
    register_media(registry, ffmpeg)
    registry.replace_converters(OfficeConverter, ("doc", "rtf", "xls", "ods", "ppt", "pptx", "odp"))
    registry.replace_converters(TextDocumentConverter)
    registry.register_converter(_text_documents(office))
    register_office(registry, office, paths.data_dir() / "sandbox")


def _text_documents(office: LibreOffice | None) -> TextDocumentConverter:
    """LibreOffice keeps the original layout, so it takes over these conversions."""
    return TextDocumentConverter(
        frozenset((("docx", "pdf"), ("odt", "pdf"))) if office else frozenset()
    )


def build_registry(ffmpeg: FFmpegTools | None, office: LibreOffice | None = None) -> FormatRegistry:
    """Pass the result of infrastructure.ffmpeg.find_ffmpeg(); None disables audio/video."""
    registry = FormatRegistry()
    registry.register_formats(BUILTIN_FORMATS)
    images = register_images(registry)
    registry.register_converter(DocumentConverter())
    registry.register_converter(SpreadsheetConverter())
    registry.register_converter(_text_documents(office))
    registry.register_converter(TableConverter())
    registry.register_converter(PdfConverter(images.readable))
    registry.register_converter(ArchiveConverter())
    register_office(registry, office, paths.data_dir() / "sandbox")
    register_media(registry, ffmpeg)
    return registry
