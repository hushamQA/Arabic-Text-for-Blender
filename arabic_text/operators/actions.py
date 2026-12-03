"""One-shot operators: add a text object, convert existing text, fix fonts, pack fonts."""

import bpy

from ..config import NEW_OBJECT_NAME, OP_ADD, OP_CONVERT, OP_FIX_FONT, OP_PACK_FONTS
from ..utils.fonts import STYLE_SLOTS, is_builtin
from ..utils.overlay import tag_redraw
from ..utils.prefs import get_prefs
from ..utils.session import SESSION
from ..utils.textobj import (
    active_text_object,
    fix_fonts,
    is_editable,
    logical_from_body,
    prepare,
    refresh,
    settings,
    start_managing,
    write_source,
)
from .common import report_outcome


def _editable_text(context) -> bpy.types.Object | None:
    obj = active_text_object(context)
    return obj if obj is not None and is_editable(obj) else None


class ARABIC_TEXT_OT_add_text(bpy.types.Operator):
    bl_idname = OP_ADD
    bl_label = "Arabic Text"
    bl_description = "Add a new text object at the 3D cursor and start typing Arabic into it"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context) -> bool:
        return context.mode == "OBJECT" and not SESSION.active

    def execute(self, context):
        curve = bpy.data.curves.new(NEW_OBJECT_NAME, "FONT")
        obj = bpy.data.objects.new(NEW_OBJECT_NAME, curve)
        context.collection.objects.link(obj)
        obj.location = context.scene.cursor.location
        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        curve.body = ""
        report_outcome(self, prepare(curve, get_prefs()), quiet=True)
        if context.area is not None and context.area.type == "VIEW_3D":
            bpy.ops.arabic_text.typing("INVOKE_DEFAULT")
        return {"FINISHED"}


class ARABIC_TEXT_OT_convert(bpy.types.Operator):
    bl_idname = OP_CONVERT
    bl_label = "Convert Existing Text"
    bl_description = (
        "Use the object's current text (plain Arabic, or text made by version 1.0) as the "
        "Arabic source and show it shaped. Replaces the stored source"
    )
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context) -> bool:
        return not SESSION.active and _editable_text(context) is not None

    def execute(self, context):
        obj = _editable_text(context)
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        curve = obj.data
        if settings(curve).enabled:
            write_source(curve, logical_from_body(curve.body))
        else:
            start_managing(curve)
        report_outcome(self, prepare(curve, get_prefs()), quiet=False)
        return {"FINISHED"}


class ARABIC_TEXT_OT_fix_font(bpy.types.Operator):
    bl_idname = OP_FIX_FONT
    bl_label = "Check / Fix Font"
    bl_description = (
        "Check the object's fonts for Arabic and switch to a fixed copy or a system Arabic "
        "font when needed, then reshape the text"
    )
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context) -> bool:
        obj = _editable_text(context)
        return obj is not None and settings(obj.data).enabled

    def execute(self, context):
        curve = _editable_text(context).data
        outcome = fix_fonts(curve, get_prefs())
        refresh(curve)
        tag_redraw()
        report_outcome(self, outcome, quiet=False)
        return {"CANCELLED"} if outcome.status == "ERROR" else {"FINISHED"}


class ARABIC_TEXT_OT_pack_fonts(bpy.types.Operator):
    bl_idname = OP_PACK_FONTS
    bl_label = "Pack Fonts"
    bl_description = "Store the object's fonts inside the .blend so it opens the same anywhere"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context) -> bool:
        return _editable_text(context) is not None

    def execute(self, context):
        curve = _editable_text(context).data
        fonts = {getattr(curve, slot) for slot in ("font", *STYLE_SLOTS)}
        packed = 0
        for font in fonts:
            if not is_builtin(font) and font.packed_file is None:
                font.pack()
                packed += 1
        self.report({"INFO"}, f"Packed {packed} font(s)" if packed else "Fonts are already packed")
        return {"FINISHED"}


CLASSES = (
    ARABIC_TEXT_OT_add_text,
    ARABIC_TEXT_OT_convert,
    ARABIC_TEXT_OT_fix_font,
    ARABIC_TEXT_OT_pack_fonts,
)
