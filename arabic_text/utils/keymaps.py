"""Ctrl+F1 in the 3D viewport toggles Arabic typing (editable in the add-on preferences)."""

import logging

import bpy

from ..config import KEYMAP_KEY, KEYMAP_NAME, KEYMAP_SPACE, OP_TYPING

log = logging.getLogger(__name__)


class KeymapState:
    items: list = []


def find_keymap_items(context) -> list:
    """User-editable copies of our keymap items (for the preferences UI)."""
    user = context.window_manager.keyconfigs.user
    km = user.keymaps.get(KEYMAP_NAME) if user else None
    if km is None:
        return []
    return [(km, kmi) for kmi in km.keymap_items if kmi.idname == OP_TYPING]


def register() -> None:
    if KeymapState.items:
        return
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc is None:  # background mode
        return
    km = kc.keymaps.new(name=KEYMAP_NAME, space_type=KEYMAP_SPACE)
    kmi = km.keymap_items.new(OP_TYPING, KEYMAP_KEY, "PRESS", ctrl=True)
    KeymapState.items.append((km, kmi))


def unregister() -> None:
    for km, kmi in reversed(KeymapState.items):
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            log.debug("keymap item already freed")
    KeymapState.items.clear()
