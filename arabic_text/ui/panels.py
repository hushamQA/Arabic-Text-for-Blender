"""Sidebar panels (3D Viewport > N > Arabic): status, text, options, font, tools."""

import bpy

from ..config import (
    OP_CONVERT,
    OP_FIX_FONT,
    OP_PACK_FONTS,
    OP_TYPING,
    PREVIEW_MAX_CHARS,
    PREVIEW_MAX_LINES,
    SIDEBAR_CATEGORY,
)
from ..utils.session import SESSION

_FONT_ICONS = {
    "NATIVE": "CHECKMARK",
    "PATCHED": "CHECKMARK",
    "FALLBACK": "INFO",
    "PARTIAL": "ERROR",
    "ERROR": "CANCEL",
    "UNKNOWN": "QUESTION",
}
_TYPING_KEYS = (
    "Esc / Tab: finish",
    "Ctrl V / C: paste / copy",
    "Ctrl Z / Shift Z: undo / redo",
    "Ctrl ← →: word,  Ctrl Backspace: delete word",
)


def _text_object(context) -> bpy.types.Object | None:
    obj = context.active_object
    return obj if obj is not None and obj.type == "FONT" else None


class _SidebarPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = SIDEBAR_CATEGORY


class _ManagedSubPanel(_SidebarPanel):
    """Sub-panel shown only for text objects that the extension shapes."""

    bl_parent_id = "ARABIC_TEXT_PT_main"

    @classmethod
    def poll(cls, context) -> bool:
        obj = _text_object(context)
        return obj is not None and obj.data.arabic_text.enabled


def _draw_status(layout, obj) -> None:
    """Big on/off state of the typing mode and its toggle button."""
    typing_here = SESSION.active and SESSION.object_name == obj.name
    box = layout.box()
    row = box.row()
    row.alert = typing_here
    row.label(
        text="Typing: ON" if typing_here else "Typing: OFF",
        icon="RADIOBUT_ON" if typing_here else "RADIOBUT_OFF",
    )
    row.label(text="Arabic: linked" if obj.data.arabic_text.enabled else "Arabic: not set up")
    col = box.column()
    col.scale_y = 1.4
    col.alert = typing_here
    col.operator(
        OP_TYPING,
        text="Stop Typing  (Esc)" if typing_here else "Start Typing  (Ctrl F1)",
        icon="PAUSE" if typing_here else "PLAY",
        depress=typing_here,
    )


def _draw_preview(layout, curve) -> None:
    lines = curve.body.split("\n")
    col = layout.box().column(align=True)
    for line in lines[:PREVIEW_MAX_LINES]:
        shown = line if len(line) <= PREVIEW_MAX_CHARS else "…" + line[-PREVIEW_MAX_CHARS:]
        col.label(text=shown or " ")
    if len(lines) > PREVIEW_MAX_LINES:
        col.label(text=f"… {len(lines) - PREVIEW_MAX_LINES} more line(s)")


class ARABIC_TEXT_PT_main(_SidebarPanel, bpy.types.Panel):
    bl_idname = "ARABIC_TEXT_PT_main"
    bl_label = "Arabic Text"

    @classmethod
    def poll(cls, context) -> bool:
        return _text_object(context) is not None

    def draw(self, context) -> None:
        layout = self.layout
        obj = _text_object(context)
        _draw_status(layout, obj)
        props = obj.data.arabic_text
        if not props.enabled:
            layout.label(text="Start typing or convert the existing text", icon="INFO")
            layout.operator(OP_CONVERT, icon="FILE_REFRESH")
            return
        _draw_preview(layout, obj.data)
        layout.prop(props, "source", text="", icon="GREASEPENCIL")
        if any(box.width > 0 for box in obj.data.text_boxes):
            col = layout.column(align=True)
            col.label(text="Text box wrapping reverses RTL lines;", icon="ERROR")
            col.label(text="use Enter for line breaks instead")


class ARABIC_TEXT_PT_options(_ManagedSubPanel, bpy.types.Panel):
    bl_idname = "ARABIC_TEXT_PT_options"
    bl_label = "Options"

    def draw(self, context) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        props = _text_object(context).data.arabic_text
        for name in ("direction", "digits", "use_ligatures", "strip_marks"):
            layout.prop(props, name)


class ARABIC_TEXT_PT_font(_ManagedSubPanel, bpy.types.Panel):
    bl_idname = "ARABIC_TEXT_PT_font"
    bl_label = "Font"

    def draw(self, context) -> None:
        layout = self.layout
        curve = _text_object(context).data
        props = curve.arabic_text
        layout.template_ID(curve, "font", open="font.open", unlink="font.unlink")
        status = props.font_status
        row = layout.row()
        row.alert = status in {"PARTIAL", "ERROR"}
        label = props.font_message or props.bl_rna.properties["font_status"].enum_items[status].name
        row.label(text=label, icon=_FONT_ICONS.get(status, "QUESTION"))
        layout.prop(props, "same_style_fonts")
        row = layout.row(align=True)
        row.operator(OP_FIX_FONT, icon="FILE_REFRESH")
        row.operator(OP_PACK_FONTS, icon="PACKAGE")


class ARABIC_TEXT_PT_tools(_ManagedSubPanel, bpy.types.Panel):
    bl_idname = "ARABIC_TEXT_PT_tools"
    bl_label = "Tools"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, _context) -> None:
        col = self.layout.column()
        col.operator(OP_CONVERT, icon="FILE_REFRESH")
        col.separator()
        col.label(text="Keys while typing:")
        for text in _TYPING_KEYS:
            col.label(text=text, icon="DOT")


CLASSES = (ARABIC_TEXT_PT_main, ARABIC_TEXT_PT_options, ARABIC_TEXT_PT_font, ARABIC_TEXT_PT_tools)
