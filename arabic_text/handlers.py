"""App handlers: cursor kept out of saved files, typing stopped on load, font changes followed."""

import bpy
from bpy.app.handlers import persistent

from .config import FONT_CHECK_DELAY
from .utils import overlay
from .utils.fonts import FontCache
from .utils.prefs import get_prefs
from .utils.session import SESSION
from .utils.textobj import fix_fonts, refresh, settings


class MsgbusOwner:
    """Owner token of the font-change subscription (renewed after every file load)."""


def _session_curve():
    obj = SESSION.target()
    return obj.data if obj is not None else None


@persistent
def _save_pre(*_args) -> None:
    curve = _session_curve()
    if curve is not None:
        refresh(curve, with_cursor=False)


@persistent
def _save_post(*_args) -> None:
    curve = _session_curve()
    if curve is not None:
        refresh(curve)


@persistent
def _load_pre(*_args) -> None:
    if SESSION.active:
        overlay.set_status(SESSION.workspace_name, None)
        SESSION.stop()
    overlay.disable()
    FontCache.clear()


@persistent
def _load_post(*_args) -> None:
    _subscribe()


def _deferred_font_check() -> None:
    """After the user picks another font, fix it if needed and reshape (one shot)."""
    obj = getattr(bpy.context, "active_object", None)
    if obj is None or obj.type != "FONT" or obj.library is not None:
        return None
    curve = obj.data
    if not settings(curve).enabled or curve.library is not None:
        return None
    prefs = get_prefs()
    if prefs.auto_fix:
        fix_fonts(curve, prefs)
    refresh(curve)
    return None


def _on_font_changed(*_args) -> None:
    if not bpy.app.timers.is_registered(_deferred_font_check):
        bpy.app.timers.register(_deferred_font_check, first_interval=FONT_CHECK_DELAY)


def _subscribe() -> None:
    bpy.msgbus.clear_by_owner(MsgbusOwner)
    for prop in ("font", "font_bold", "font_italic", "font_bold_italic"):
        bpy.msgbus.subscribe_rna(
            key=(bpy.types.TextCurve, prop), owner=MsgbusOwner, args=(), notify=_on_font_changed
        )


_HANDLERS = (
    (bpy.app.handlers.save_pre, _save_pre),
    (bpy.app.handlers.save_post, _save_post),
    (bpy.app.handlers.load_pre, _load_pre),
    (bpy.app.handlers.load_post, _load_post),
)


def register() -> None:
    for handlers, fn in _HANDLERS:
        if fn not in handlers:
            handlers.append(fn)
    _subscribe()


def unregister() -> None:
    bpy.msgbus.clear_by_owner(MsgbusOwner)
    if bpy.app.timers.is_registered(_deferred_font_check):
        bpy.app.timers.unregister(_deferred_font_check)
    for handlers, fn in reversed(_HANDLERS):
        if fn in handlers:
            handlers.remove(fn)
    if SESSION.active:
        SESSION.stop_requested = True
        overlay.set_status(SESSION.workspace_name, None)
    overlay.disable()
    FontCache.clear()
