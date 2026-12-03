"""Viewport badge and status-bar text that show the typing mode is active."""

import logging
import math

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from ..config import (
    OVERLAY_BG,
    OVERLAY_DOT,
    OVERLAY_FONT_SIZE,
    OVERLAY_HINT,
    OVERLAY_MARGIN,
    OVERLAY_PAD_X,
    OVERLAY_PAD_Y,
    OVERLAY_TEXT,
)

log = logging.getLogger(__name__)

_DOT_SEGMENTS = 16


class Overlay:
    """Owns the POST_PIXEL draw handler; draws only while typing is active."""

    handle = None
    title = ""
    hint = ""


def _circle(cx: float, cy: float, r: float) -> list[tuple[float, float]]:
    pts = []
    for i in range(_DOT_SEGMENTS):
        a0 = 2 * math.pi * i / _DOT_SEGMENTS
        a1 = 2 * math.pi * (i + 1) / _DOT_SEGMENTS
        pts += [(cx, cy), (cx + r * math.cos(a0), cy + r * math.sin(a0))]
        pts.append((cx + r * math.cos(a1), cy + r * math.sin(a1)))
    return pts


def _fill(shader, coords: list[tuple[float, float]], color) -> None:
    batch = batch_for_shader(shader, "TRIS", {"pos": coords})
    shader.uniform_float("color", color)
    batch.draw(shader)


def _draw() -> None:
    region = bpy.context.region
    if region is None or not Overlay.title:
        return
    scale = bpy.context.preferences.system.ui_scale
    font_id = 0
    blf.size(font_id, OVERLAY_FONT_SIZE * scale)
    text = f"{Overlay.title}    {Overlay.hint}"
    tw, th = blf.dimensions(font_id, text)
    dot = th * 0.9
    w = tw + dot + (OVERLAY_PAD_X * 3) * scale
    h = th + 2 * OVERLAY_PAD_Y * scale
    x = (region.width - w) / 2
    y = OVERLAY_MARGIN * scale
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    gpu.state.blend_set("ALPHA")
    _fill(
        shader, [(x, y), (x + w, y), (x + w, y + h), (x, y), (x + w, y + h), (x, y + h)], OVERLAY_BG
    )
    _fill(shader, _circle(x + OVERLAY_PAD_X * scale + dot / 2, y + h / 2, dot / 2), OVERLAY_DOT)
    gpu.state.blend_set("NONE")
    tx = x + 2 * OVERLAY_PAD_X * scale + dot
    ty = y + OVERLAY_PAD_Y * scale
    blf.position(font_id, tx, ty, 0)
    blf.color(font_id, *OVERLAY_TEXT)
    blf.draw(font_id, Overlay.title)
    title_w = blf.dimensions(font_id, Overlay.title + "    ")[0]
    blf.position(font_id, tx + title_w, ty, 0)
    blf.color(font_id, *OVERLAY_HINT)
    blf.draw(font_id, Overlay.hint)


def _safe_draw() -> None:
    try:
        _draw()
    except (ReferenceError, RuntimeError, ValueError):
        log.exception("overlay draw failed")


def tag_redraw() -> None:
    wm = bpy.context.window_manager
    for window in wm.windows if wm else ():
        for area in window.screen.areas:
            if area.type in {"VIEW_3D", "PROPERTIES"}:
                area.tag_redraw()


def enable(title: str, hint: str, draw_badge: bool) -> None:
    Overlay.title, Overlay.hint = title, hint
    if draw_badge and Overlay.handle is None:
        Overlay.handle = bpy.types.SpaceView3D.draw_handler_add(
            _safe_draw, (), "WINDOW", "POST_PIXEL"
        )
    tag_redraw()


def disable() -> None:
    if Overlay.handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(Overlay.handle, "WINDOW")
    Overlay.handle = None
    Overlay.title = Overlay.hint = ""
    tag_redraw()


def set_status(workspace_name: str, text: str | None) -> None:
    """Status-bar text of the workspace the session started in (None clears it)."""
    workspace = bpy.data.workspaces.get(workspace_name)
    if workspace is not None:
        try:
            workspace.status_text_set(text)
        except (RuntimeError, TypeError):
            log.debug("status text not available")
