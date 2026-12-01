"""The languages of the interface. English is the language of the source code itself.

To add one: copy ru.py, translate it, and add a line here. Texts that are missing appear in
English; a test lists them.
"""

from fileconverter.gui.languages import de, es, fr, ja, ko, pt_BR, ru, zh_CN

# code: own name of the language, texts, messages of the engines
LANGUAGES: dict[str, tuple[str, dict[str, str], tuple[tuple[str, str], ...]]] = {
    "en": ("English", {}, ()),
    "zh_CN": ("简体中文", zh_CN.TEXTS, zh_CN.MESSAGES),
    "es": ("Español", es.TEXTS, es.MESSAGES),
    "pt_BR": ("Português (Brasil)", pt_BR.TEXTS, pt_BR.MESSAGES),
    "ru": ("Русский", ru.TEXTS, ru.MESSAGES),
    "de": ("Deutsch", de.TEXTS, de.MESSAGES),
    "fr": ("Français", fr.TEXTS, fr.MESSAGES),
    "ja": ("日本語", ja.TEXTS, ja.MESSAGES),
    "ko": ("한국어", ko.TEXTS, ko.MESSAGES),
}
