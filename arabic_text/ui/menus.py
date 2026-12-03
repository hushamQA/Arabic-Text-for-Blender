"""Header indicator (Arabic ON/OFF), right-click language switch, Add > Arabic Text."""

import bpy

from ..config import OP_ADD, OP_SWITCH, OP_TYPING
from ..utils.session import SESSION


def draw_header(self, context) -> None:
    """Always-visible state: red 'Arabic: ON' while typing, a toggle for text objects."""
    obj = context.active_object
    if not SESSION.active and (obj is None or obj.type != "FONT"):
        return
    row = self.layout.row(align=True)
    row.alert = SESSION.active
    row.operator(
        OP_TYPING,
        text="Arabic: ON" if SESSION.active else "Arabic",
        icon="REC" if SESSION.active else "FONT_DATA",
        depress=SESSION.active,
    )


def draw_context(self, context) -> None:
    """Right-click menu of a text object: switch between Arabic and Blender's own typing."""
    obj = context.active_object
    if obj is None or obj.type != "FONT":
        return
    layout = self.layout
    layout.separator()
    if SESSION.active:
        layout.operator(OP_SWITCH, text="Switch to Blender Typing", icon="FILE_TEXT")
    else:
        layout.operator(OP_SWITCH, text="Switch to Arabic Typing", icon="FONT_DATA")


def draw_add(self, _context) -> None:
    self.layout.operator(OP_ADD, icon="FONT_DATA")


_HOOKS = (
    (bpy.types.VIEW3D_HT_header, draw_header),
    (bpy.types.VIEW3D_MT_add, draw_add),
    (bpy.types.VIEW3D_MT_edit_font_context_menu, draw_context),
    (bpy.types.VIEW3D_MT_object_context_menu, draw_context),
)


class MenuState:
    installed = False


def register() -> None:
    if MenuState.installed:
        return
    for menu, fn in _HOOKS:
        menu.append(fn)
    MenuState.installed = True


def unregister() -> None:
    if not MenuState.installed:
        return
    for menu, fn in reversed(_HOOKS):
        menu.remove(fn)
    MenuState.installed = False
