"""Read add-on preferences as plain values (defaults when the add-on is not enabled by name)."""

from dataclasses import dataclass

import bpy

from ..config import DEFAULT_CURSOR

ROOT_PACKAGE = __package__.rpartition(".")[0]


@dataclass(frozen=True, slots=True)
class PrefValues:
    auto_fix: bool = True
    fallback_font: str = ""
    cursor: str = DEFAULT_CURSOR
    show_overlay: bool = True
    auto_align: bool = True


def get_prefs() -> PrefValues:
    """Current preferences, or defaults when they are not available."""
    addon = bpy.context.preferences.addons.get(ROOT_PACKAGE)
    prefs = getattr(addon, "preferences", None)
    if prefs is None:
        return PrefValues()
    return PrefValues(
        auto_fix=prefs.auto_fix_fonts,
        fallback_font=prefs.fallback_font,
        cursor=prefs.cursor_char,
        show_overlay=prefs.show_overlay,
        auto_align=prefs.auto_align_right,
    )
