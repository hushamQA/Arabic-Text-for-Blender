"""Give a text object fonts that show Arabic: analysis cache, fixed copies, system fallback."""

import hashlib
import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import bpy

from ..config import FONT_CACHE_DIRNAME, FONT_REPORT_CACHE_SIZE, PATCH_VERSION, PATCHED_SUFFIX
from ..core.errors import FontFormatError
from ..core.fontpatch import FontReport, analyze_bytes, patch_font
from .prefs import ROOT_PACKAGE, PrefValues

log = logging.getLogger(__name__)

BUILTIN: Final = "<builtin>"
STYLE_SLOTS: Final = ("font_bold", "font_italic", "font_bold_italic")
_WINDOWS_FONTS: Final = ("tahoma.ttf", "arial.ttf", "segoeui.ttf", "times.ttf")
_MAC_FONTS: Final = (
    "/System/Library/Fonts/Supplemental/Tahoma.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
)
_LINUX_FONTS: Final = (
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
)
_MESSAGES: Final = {
    "NATIVE": "Font '{name}' supports Arabic",
    "PATCHED": "Using fixed copy '{name}' with all Arabic forms",
    "PARTIAL": "Font '{name}' lacks some Arabic forms; letters may not connect",
    "FALLBACK": "'{old}' has no Arabic letters; switched to '{name}'",
    "ERROR": "No font with Arabic letters was found; set a fallback font in Preferences",
}


@dataclass(frozen=True, slots=True)
class FontOutcome:
    status: str  # an identifier of config.FONT_STATUS_ITEMS
    message: str
    changed: bool


class FontCache:
    """Runtime-only font analyses keyed by file identity (bounded, cleared on load)."""

    reports: dict[tuple, FontReport | None] = {}
    unfixable: set[tuple] = set()

    @classmethod
    def lookup(cls, key: tuple) -> tuple[bool, FontReport | None]:
        if key in cls.reports:
            return True, cls.reports[key]
        return False, None

    @classmethod
    def store(cls, key: tuple, report: FontReport | None) -> None:
        if len(cls.reports) >= FONT_REPORT_CACHE_SIZE:
            cls.reports.pop(next(iter(cls.reports)))
        cls.reports[key] = report

    @classmethod
    def clear(cls) -> None:
        cls.reports.clear()
        cls.unfixable.clear()


# ----------------------------------------------------------------------------- file access


def is_builtin(font: bpy.types.VectorFont | None) -> bool:
    return font is None or font.filepath == BUILTIN


def _abspath(font: bpy.types.VectorFont) -> Path:
    return Path(bpy.path.abspath(font.filepath, library=font.library))


def _font_key(font: bpy.types.VectorFont | None) -> tuple | None:
    if is_builtin(font):
        return None
    if font.packed_file is not None:
        return ("packed", font.name, font.packed_file.size)
    try:
        stat = _abspath(font).stat()
    except (OSError, ValueError):
        return None
    return (str(_abspath(font)), stat.st_size, stat.st_mtime_ns)


def _font_bytes(font: bpy.types.VectorFont) -> bytes | None:
    if font.packed_file is not None:
        return bytes(font.packed_file.data)
    try:
        return _abspath(font).read_bytes()
    except (OSError, ValueError):
        return None


def report_for(font: bpy.types.VectorFont | None) -> FontReport | None:
    """Arabic coverage of a font datablock (cached); None when built in or unreadable."""
    key = _font_key(font)
    if key is None:
        return None
    hit, report = FontCache.lookup(key)
    if hit:
        return report
    data = _font_bytes(font)
    try:
        report = analyze_bytes(data) if data else None
    except FontFormatError as exc:
        log.warning("cannot read font %s: %s", font.name, exc)
        report = None
    FontCache.store(key, report)
    return report


def has_arabic(font: bpy.types.VectorFont | None) -> bool:
    report = report_for(font)
    return report is not None and report.has_arabic


def supported_forms(curve: bpy.types.TextCurve) -> frozenset[int] | None:
    """Presentation forms the regular font can draw (None: unknown, assume all)."""
    report = report_for(curve.font)
    return report.present if report is not None else None


def cache_dir() -> Path:
    """User folder of the extension (falls back to datafiles when not run as an extension)."""
    try:
        return Path(
            bpy.utils.extension_path_user(ROOT_PACKAGE, path=FONT_CACHE_DIRNAME, create=True)
        )
    except ValueError:
        name = f"{ROOT_PACKAGE.rpartition('.')[2]}_{FONT_CACHE_DIRNAME}"
        return Path(bpy.utils.user_resource("DATAFILES", path=name, create=True))


def _in_cache(font: bpy.types.VectorFont) -> bool:
    """True for a fixed copy made by any version of the extension."""
    if font.packed_file is not None:
        return font.name.endswith(PATCHED_SUFFIX)
    try:
        return _abspath(font).resolve().parent == cache_dir().resolve()
    except (OSError, ValueError):
        return False


def is_patched(font: bpy.types.VectorFont) -> bool:
    """A fixed copy made by this version (older copies are fixed again from themselves)."""
    if not _in_cache(font):
        return False
    return font.packed_file is not None or Path(font.filepath).stem.endswith(f"-p{PATCH_VERSION}")


# ----------------------------------------------------------------------------- fixed copies


def _safe_stem(font: bpy.types.VectorFont) -> str:
    stem = Path(font.filepath).stem or font.name
    return re.sub(r"[^A-Za-z0-9_-]+", "_", stem)[:40] or "font"


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _load_fixed(font: bpy.types.VectorFont, path: Path) -> bpy.types.VectorFont:
    fixed = bpy.data.fonts.load(str(path), check_existing=True)
    if not fixed.name.endswith(PATCHED_SUFFIX):
        fixed.name = font.name.removesuffix(PATCHED_SUFFIX) + PATCHED_SUFFIX
    return fixed


def fixed_copy(font: bpy.types.VectorFont) -> bpy.types.VectorFont:
    """Fixed copy of a font with every Arabic form it can draw (the font itself if none)."""
    key = _font_key(font)
    if key is None or key in FontCache.unfixable:
        return font
    data = _font_bytes(font)
    if not data:
        return font
    digest = hashlib.sha1(data, usedforsecurity=False).hexdigest()[:12]
    stem = f"{_safe_stem(font)}-{digest}-p{PATCH_VERSION}"
    folder = cache_dir()
    for ext in (".ttf", ".otf"):
        if (folder / (stem + ext)).is_file():
            return _load_fixed(font, folder / (stem + ext))
    result = patch_font(data)
    if result.added == 0 and result.marks == 0:
        FontCache.unfixable.add(key)
        return font
    target = folder / (stem + (".otf" if result.data[:4] == b"OTTO" else ".ttf"))
    _write_atomic(target, result.data)
    log.info(
        "fixed font %s: %d forms, %d marks, %d composites",
        font.name,
        result.added,
        result.marks,
        result.composites,
    )
    return _load_fixed(font, target)


def _fix_if_needed(font: bpy.types.VectorFont, prefs: PrefValues) -> tuple:
    """(font to use, status) for a font that has Arabic letters."""
    if is_patched(font):
        return font, "PATCHED"
    report = report_for(font)
    if report is None or not report.needs_fix:
        return font, "NATIVE"
    if not prefs.auto_fix:
        return font, "PARTIAL"
    try:
        fixed = fixed_copy(font)
    except (FontFormatError, OSError) as exc:
        log.warning("cannot fix font %s: %s", font.name, exc)
        return font, "PARTIAL"
    return fixed, ("PATCHED" if fixed != font or _in_cache(font) else "PARTIAL")


# ----------------------------------------------------------------------------- fallback


def _fallback_candidates(prefs: PrefValues) -> list[Path]:
    paths = [Path(bpy.path.abspath(prefs.fallback_font))] if prefs.fallback_font else []
    if sys.platform == "win32":
        fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        paths += [fonts / name for name in _WINDOWS_FONTS]
    elif sys.platform == "darwin":
        paths += [Path(p) for p in _MAC_FONTS]
    else:
        paths += [Path(p) for p in _LINUX_FONTS]
    return paths


def fallback_font(prefs: PrefValues) -> bpy.types.VectorFont | None:
    """First available font with Arabic letters: the preference, then common system fonts."""
    for path in _fallback_candidates(prefs):
        if not path.is_file():
            continue
        try:
            font = bpy.data.fonts.load(str(path), check_existing=True)
        except RuntimeError:
            continue
        if has_arabic(font):
            return font
    return None


# ----------------------------------------------------------------------------- per object


def _apply_style_slots(curve: bpy.types.TextCurve, regular, prefs: PrefValues) -> bool:
    """Bold/italic slots follow the regular font unless the user keeps their own Arabic fonts."""
    same = curve.arabic_text.same_style_fonts
    changed = False
    for slot in STYLE_SLOTS:
        font = getattr(curve, slot)
        target = regular if same or not has_arabic(font) else _fix_if_needed(font, prefs)[0]
        if target != font:
            setattr(curve, slot, target)
            changed = True
    return changed


def ensure_fonts(curve: bpy.types.TextCurve, prefs: PrefValues) -> FontOutcome:
    """Switch the object to fonts that show Arabic; changes nothing else."""
    original = curve.font
    old_name = original.name if original is not None else "Built-in"
    status = ""
    regular = original
    if not has_arabic(original):
        regular = fallback_font(prefs)
        if regular is None:
            return FontOutcome("ERROR", _MESSAGES["ERROR"], False)
        status = "FALLBACK"
    regular, fix_status = _fix_if_needed(regular, prefs)
    status = status or fix_status
    changed = regular != original
    if changed:
        curve.font = regular
    changed |= _apply_style_slots(curve, regular, prefs)
    return FontOutcome(status, _MESSAGES[status].format(name=regular.name, old=old_name), changed)
