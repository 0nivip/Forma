"""What the radial menu offers for which files: per-kind order and the user's presets."""

import dataclasses
import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from fileconverter.core.errors import ConversionError
from fileconverter.core.formats import Format, FormatFamily
from fileconverter.core.models import ConversionRequest, OptionValue, Route
from fileconverter.core.registry import FormatRegistry

logger = logging.getLogger(__name__)

PROFILES = ("image", "pdf", "document", "sheet", "slides", "video", "audio", "archive")
_SHEETS = {"xlsx", "xls", "ods", "csv", "json"}
_SLIDES = {"pptx", "ppt", "odp"}
PRESET = "preset:"
MAX_PRESETS, MAX_NAME, MAX_ITEMS = 50, 24, 64

# The first page of the menu until the user arranges it; everything else follows.
DEFAULT_ORDER = {
    "image": ("jpeg", "png", "webp", "pdf", "avif", "gif", "ico", "bmp", "tiff"),
    "pdf": ("jpeg", "png", "txt", "webp"),
    "document": ("pdf", "docx", "txt", "html", "md", "odt", "rtf"),
    "sheet": ("pdf", "xlsx", "csv", "json", "ods", "html", "md"),
    "slides": ("pdf", "pptx", "odp"),
    "video": ("mp4", "mp3", "gif", "webm", "mkv", "mov", "wav", "m4a"),
    "audio": ("mp3", "wav", "flac", "m4a", "ogg", "opus", "aac", "wma"),
    "archive": ("zip", "tgz", "tar"),
}


def profile_of(fmt: Format) -> str:
    if fmt.family is not FormatFamily.DOCUMENT:
        return fmt.family.value
    if fmt.id == "pdf":
        return "pdf"
    return "sheet" if fmt.id in _SHEETS else "slides" if fmt.id in _SLIDES else "document"


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    profile: str  # the kind of files it is for
    target: str
    options: dict[str, OptionValue] = field(default_factory=dict)


@dataclass(frozen=True)
class WheelItem:
    """One segment: a target format or a preset."""

    id: str
    display_name: str
    family: FormatFamily
    detail: str = ""


@dataclass
class WheelConfig:
    wheels: dict[str, list[str]] = field(default_factory=dict)
    presets: list[Preset] = field(default_factory=list)

    @classmethod
    def parse(cls, text: str) -> "WheelConfig":
        """Anything invalid is skipped: a damaged setting must never break the menu."""
        try:
            data = json.loads(text) if text else {}
        except (ValueError, RecursionError):
            logger.warning("Ignoring the damaged menu settings")
            data = {}
        config = cls()
        if not isinstance(data, dict):
            return config
        wheels = data.get("wheels")
        for name, items in wheels.items() if isinstance(wheels, dict) else ():
            if name in PROFILES and isinstance(items, list):
                texts = [item for item in items if isinstance(item, str)]
                config.wheels[name] = list(dict.fromkeys(texts))[:MAX_ITEMS]
        presets = data.get("presets")
        for entry in presets[:MAX_PRESETS] if isinstance(presets, list) else ():
            preset = _preset(entry)
            if preset and config.preset(preset.id) is None:
                config.presets.append(preset)
        return config

    def dump(self) -> str:
        presets = [dataclasses.asdict(preset) for preset in self.presets]
        return json.dumps({"wheels": self.wheels, "presets": presets}, ensure_ascii=False)

    def preset(self, preset_id: str) -> Preset | None:
        return next((p for p in self.presets if p.id == preset_id), None)

    def new_id(self) -> str:
        used = {preset.id for preset in self.presets}
        return next(str(n) for n in range(1, MAX_PRESETS + 2) if str(n) not in used)

    def remove_preset(self, preset_id: str) -> None:
        self.presets = [preset for preset in self.presets if preset.id != preset_id]
        for items in self.wheels.values():
            if PRESET + preset_id in items:
                items.remove(PRESET + preset_id)


def _preset(entry: object) -> Preset | None:
    if not isinstance(entry, dict):
        return None
    texts = [entry.get(key) for key in ("id", "name", "profile", "target")]
    options = entry.get("options", {})
    if not all(isinstance(text, str) and text.strip() for text in texts):
        return None
    if not isinstance(options, dict) or entry["profile"] not in PROFILES:
        return None
    if not all(isinstance(value, (str, int)) for value in options.values()):
        return None
    return Preset(texts[0], texts[1][:MAX_NAME], texts[2], texts[3], dict(options))


# --- what can be offered --------------------------------------------------------


def targets_of_profile(registry: FormatRegistry, profile: str) -> list[Format]:
    """Every target of at least one format of this kind, in the default order."""
    ids = {
        target.id
        for fmt in registry.formats()
        if profile_of(fmt) == profile
        for target in registry.targets_for(fmt.id)
        if target.id != "pdf" or fmt.id != "pdf"
    }
    return _ordered([fmt for fmt in registry.formats() if fmt.id in ids], profile)


def routes_of_profile(registry: FormatRegistry, profile: str, target: str) -> list[Route]:
    routes = []
    for fmt in registry.formats():
        if profile_of(fmt) == profile:
            try:
                routes.append(registry.find_route(fmt.id, target)[0])
            except ConversionError:
                continue
    return routes


def _ordered(targets: Iterable[Format], profile: str) -> list[Format]:
    order = DEFAULT_ORDER.get(profile, ())
    return sorted(  # stable: the others keep the registry's order
        targets, key=lambda fmt: order.index(fmt.id) if fmt.id in order else len(order)
    )


def item_of(key: str, registry: FormatRegistry, config: WheelConfig) -> WheelItem | None:
    if not key.startswith(PRESET):
        fmt = next((fmt for fmt in registry.formats() if fmt.id == key), None)
        return WheelItem(fmt.id, fmt.display_name, fmt.family) if fmt else None
    preset = config.preset(key.removeprefix(PRESET))
    fmt = next((f for f in registry.formats() if preset and f.id == preset.target), None)
    return WheelItem(key, preset.name, fmt.family, fmt.display_name) if fmt else None


def default_items(registry: FormatRegistry, profile: str) -> list[str]:
    return [fmt.id for fmt in targets_of_profile(registry, profile)]


def wheel_items(
    registry: FormatRegistry, config: WheelConfig, files: list[Path], targets: list[Format]
) -> list[WheelItem]:
    """The segments for files that all support `targets`."""
    profiles = set()
    for path in files:
        try:
            profiles.add(profile_of(registry.detect_format(path)))
        except (ConversionError, OSError):
            continue
    available = {fmt.id for fmt in targets}
    profile = profiles.pop() if len(profiles) == 1 else ""
    keys = [fmt.id for fmt in _ordered(targets, profile)]
    if profile in config.wheels:

        def usable(key: str) -> bool:
            preset = config.preset(key.removeprefix(PRESET)) if key.startswith(PRESET) else None
            return (preset.target if preset else key) in available

        # An arrangement without anything for these files must not leave an empty menu.
        keys = [key for key in config.wheels[profile] if usable(key)] or keys
    items = (item_of(key, registry, config) for key in keys)
    return [item for item in items if item is not None]


def request_options(preset: Preset, route: Route) -> dict[str, OptionValue]:
    """The preset's options that this conversion has and accepts; others keep the default."""
    result: dict[str, OptionValue] = {}
    for option in route.options:
        if option.name not in preset.options:
            continue
        try:
            result[option.name] = option.validate(preset.options[option.name])
        except ConversionError:
            logger.warning("Preset %r: ignoring invalid option %r", preset.name, option.name)
    try:
        route.resolve_options(result)
    except ConversionError:
        logger.warning("Preset %r contradicts itself; using the defaults", preset.name)
        return {}
    return result


__all__ = ["ConversionRequest", "Preset", "WheelConfig", "WheelItem"]
