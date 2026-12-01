"""Translation of the interface, switchable while the program runs.

Plain dictionaries behind Qt's translator (see gui/languages). `translate_message` covers
texts created outside the GUI (errors and warnings of the engines), which contain file names
and numbers. The texts of Qt's own dialogs come from the files that are part of Qt.
"""

import re

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator

from fileconverter.gui import theme
from fileconverter.gui.languages import LANGUAGES, ru

RU = ru.TEXTS
DEFAULT = "en"


class _Translator(QTranslator):
    def __init__(self, texts: dict[str, str]) -> None:
        super().__init__()
        self._texts = texts

    def translate(self, context, source, disambiguation=None, n=-1):
        return self._texts.get(source)  # None: not translated

    def isEmpty(self) -> bool:
        return False


_installed: list[QTranslator] = []
_messages: list[tuple[re.Pattern, str]] = []


def effective(language: str) -> str:
    """The language that a setting means; "" is the language of Windows."""
    if language == "":
        language = QLocale.system().name()  # e.g. "pt_PT"
    base = language.partition("_")[0]
    for code in (language, base):
        if code in LANGUAGES:
            return code
    # Another country's variant is better than English: pt_PT -> pt_BR.
    return next((code for code in LANGUAGES if code.partition("_")[0] == base), DEFAULT)


def install(language: str) -> str:
    """Use this language from now on; returns its code."""
    uninstall()
    code = effective(language)
    theme.use_language(code)
    _, texts, messages = LANGUAGES[code]
    if texts:
        # Our own texts are installed last, so they are asked first.
        qt = QTranslator()
        if qt.load(f"qtbase_{code}", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            _installed.append(qt)
        _installed.append(_Translator(texts))
        for translator in _installed:
            QCoreApplication.installTranslator(translator)
        _messages.extend((re.compile(pattern, re.DOTALL), text) for pattern, text in messages)
    return code


def uninstall() -> None:
    for translator in _installed:
        QCoreApplication.removeTranslator(translator)
    _installed.clear()
    _messages.clear()


def translate_message(text: str) -> str:
    """An engine's message in the current language, if it is known."""
    for pattern, translated in _messages:
        if match := pattern.fullmatch(text.strip()):
            return translated.format(*match.groups())
    return text
