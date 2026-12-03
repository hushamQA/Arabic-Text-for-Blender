"""Global settings (Edit > Preferences > Add-ons > Arabic Text)."""

import bpy
import rna_keymap_ui
from bpy.props import BoolProperty, StringProperty

from .config import DEFAULT_CURSOR
from .utils.keymaps import find_keymap_items
from .utils.registration import register_classes, unregister_classes


class ARABIC_TEXT_AP_preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    auto_fix_fonts: BoolProperty(
        name="Fix Fonts Automatically",
        description=(
            "When a font keeps its Arabic letter forms only in OpenType features, use a fixed "
            "copy (saved in Blender's user folder) that Blender can display"
        ),
        default=True,
    )
    fallback_font: StringProperty(
        name="Fallback Font",
        description=(
            "Font used when the object's font has no Arabic letters. Empty: Tahoma/Arial on "
            "Windows, Arial on macOS, Noto Naskh/DejaVu on Linux"
        ),
        subtype="FILE_PATH",
        default="",
    )
    cursor_char: StringProperty(
        name="Cursor Character",
        description="Character shown at the typing position while typing",
        default=DEFAULT_CURSOR,
        maxlen=2,
    )
    show_overlay: BoolProperty(
        name="Show Viewport Badge",
        description="Show a badge in the 3D viewport while Arabic typing is active",
        default=True,
    )
    auto_align_right: BoolProperty(
        name="Align Right",
        description="Align right-to-left text objects to the right when typing starts",
        default=True,
    )

    def draw(self, context) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.prop(self, "auto_fix_fonts")
        col.prop(self, "fallback_font")
        col.separator()
        col.prop(self, "cursor_char")
        col.prop(self, "show_overlay")
        col.prop(self, "auto_align_right")
        self._draw_keymap(context, layout)

    def _draw_keymap(self, context, layout) -> None:
        items = find_keymap_items(context)
        if not items:
            return
        box = layout.box()
        box.label(text="Shortcut", icon="KEYINGSET")
        for km, kmi in items:
            rna_keymap_ui.draw_kmi([], context.window_manager.keyconfigs.user, km, kmi, box, 0)


CLASSES = (ARABIC_TEXT_AP_preferences,)


def register() -> None:
    register_classes(CLASSES)


def unregister() -> None:
    unregister_classes(CLASSES)
