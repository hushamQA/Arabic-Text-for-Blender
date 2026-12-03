"""Per text-object Arabic settings stored in the .blend (TextCurve.arabic_text)."""

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty

from .config import DIGIT_ITEMS, DIRECTION_ITEMS, FONT_STATUS_ITEMS
from .utils.registration import register_classes, unregister_classes
from .utils.session import SESSION
from .utils.textobj import refresh


def _on_change(self, _context) -> None:
    if SESSION.guard or not self.enabled:
        return
    curve = self.id_data
    if SESSION.owns(curve) and SESSION.buffer.text != self.source:
        SESSION.buffer.replace_all(self.source)
    refresh(curve)


class ARABIC_TEXT_PG_settings(bpy.types.PropertyGroup):
    enabled: BoolProperty(
        name="Managed",
        description="This text object is shaped by the Arabic Text add-on",
        default=False,
        options={"HIDDEN"},
    )
    source: StringProperty(
        name="Text",
        description="Logical (typed) text; the object shows its shaped right-to-left form",
        default="",
        update=_on_change,
    )
    direction: EnumProperty(
        name="Direction", items=DIRECTION_ITEMS, default="RTL", update=_on_change
    )
    digits: EnumProperty(name="Digits", items=DIGIT_ITEMS, default="KEEP", update=_on_change)
    use_ligatures: BoolProperty(
        name="Lam-Alef Ligature",
        description="Join Lam and Alef into one ligature (لا) when the font has it",
        default=True,
        update=_on_change,
    )
    strip_marks: BoolProperty(
        name="Hide Diacritics",
        description="Hide harakat (tashkeel) for fonts that draw them badly",
        default=False,
        update=_on_change,
    )
    same_style_fonts: BoolProperty(
        name="Bold/Italic Use Same Font",
        description="Bold and italic characters use the regular Arabic font",
        default=True,
    )
    font_status: EnumProperty(name="Font Status", items=FONT_STATUS_ITEMS, default="UNKNOWN")
    font_message: StringProperty(name="Font Message", default="")


CLASSES = (ARABIC_TEXT_PG_settings,)


def register() -> None:
    register_classes(CLASSES)
    bpy.types.TextCurve.arabic_text = PointerProperty(type=ARABIC_TEXT_PG_settings)


def unregister() -> None:
    if hasattr(bpy.types.TextCurve, "arabic_text"):
        del bpy.types.TextCurve.arabic_text
    unregister_classes(CLASSES)
