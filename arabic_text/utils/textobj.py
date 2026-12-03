"""Keep a text object's displayed body in sync with its logical Arabic source."""

import bpy

from ..config import DEFAULT_BODY
from ..core.layout import ShapeOptions, insert_cursor, looks_shaped, render, visual_to_logical
from .fonts import FontOutcome, ensure_fonts, supported_forms
from .prefs import PrefValues
from .session import SESSION


def settings(curve: bpy.types.TextCurve):
    return curve.arabic_text


def is_editable(obj: bpy.types.Object) -> bool:
    return obj.library is None and obj.data.library is None


def active_text_object(context) -> bpy.types.Object | None:
    obj = context.active_object
    return obj if obj is not None and obj.type == "FONT" else None


def options_for(curve: bpy.types.TextCurve) -> ShapeOptions:
    props = settings(curve)
    return ShapeOptions(
        supported=supported_forms(curve),
        ligatures=props.use_ligatures,
        strip_marks=props.strip_marks,
        digits=props.digits,
        direction=props.direction,
    )


def refresh(curve: bpy.types.TextCurve, with_cursor: bool = True) -> None:
    """Rewrite the body from the source (only when it actually changes)."""
    props = settings(curve)
    if not props.enabled or curve.library is not None:
        return
    caret, cursor = SESSION.caret_for(curve) if with_cursor else (-1, "")
    body = insert_cursor(render(props.source, options_for(curve), caret), cursor)
    if curve.body != body:
        curve.body = body


def logical_from_body(body: str) -> str:
    """Logical text from an existing body: placeholder, version 1.0 output or plain text."""
    if body == DEFAULT_BODY:
        return ""
    return visual_to_logical(body) if looks_shaped(body) else body


def _set_guarded(props, name: str, value) -> None:
    """Write a property without re-entering the update callback."""
    SESSION.guard = True
    try:
        if getattr(props, name) != value:
            setattr(props, name, value)
    finally:
        SESSION.guard = False


def write_source(curve: bpy.types.TextCurve, text: str) -> None:
    _set_guarded(settings(curve), "source", text)


def start_managing(curve: bpy.types.TextCurve) -> None:
    """Take over a text object: its current body becomes the logical source."""
    write_source(curve, logical_from_body(curve.body))
    _set_guarded(settings(curve), "enabled", True)


def fix_fonts(curve: bpy.types.TextCurve, prefs: PrefValues) -> FontOutcome:
    """Make the fonts show Arabic and remember the result for the panel."""
    outcome = ensure_fonts(curve, prefs)
    props = settings(curve)
    props.font_status = outcome.status
    props.font_message = outcome.message
    return outcome


def adopt_body_edits(curve: bpy.types.TextCurve) -> bool:
    """Keep edits made with Blender's own text editing (Edit Mode) in the logical source."""
    props = settings(curve)
    shown = render(props.source, options_for(curve)).text
    if curve.body == shown:
        return False
    write_source(curve, logical_from_body(curve.body))
    return True


def prepare(curve: bpy.types.TextCurve, prefs: PrefValues) -> FontOutcome:
    """Take over the object if needed, fix its fonts, align right-to-left text, reshape."""
    if not settings(curve).enabled:
        start_managing(curve)
    else:
        adopt_body_edits(curve)
    outcome = fix_fonts(curve, prefs)
    if prefs.auto_align and settings(curve).direction != "LTR":
        curve.align_x = "RIGHT"
    refresh(curve)
    return outcome
