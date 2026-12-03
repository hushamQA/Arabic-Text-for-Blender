"""Live Arabic typing into the active text object (modal operator in object mode, toggle)."""

import logging

import bpy

from ..config import KEYMAP_KEY, MODAL_TIMER_SECONDS, OP_SWITCH, OP_TYPING
from ..core.editing import TextBuffer
from ..utils import overlay
from ..utils.prefs import get_prefs
from ..utils.session import SESSION
from ..utils.textobj import (
    active_text_object,
    is_editable,
    prepare,
    refresh,
    settings,
    write_source,
)
from .common import report_outcome

log = logging.getLogger(__name__)

_FINISH_KEYS = frozenset({"ESC", "TAB"})
_TEXT_EVENT = "TEXTINPUT"
_HINT = "Esc / Tab: finish   Ctrl+V: paste   Ctrl+Z: undo   (mouse over the 3D view)"

# key -> (method of TextBuffer, args); arrows are resolved by text direction at run time.
_EDIT_KEYS = {
    "BACK_SPACE": ("backspace", ()),
    "DEL": ("delete", ()),
    "HOME": ("home", ()),
    "END": ("end", ()),
    "UP_ARROW": ("line", (-1,)),
    "DOWN_ARROW": ("line", (1,)),
    "RET": ("insert", ("\n",)),
    "NUMPAD_ENTER": ("insert", ("\n",)),
}
_CTRL_KEYS = {
    "Y": ("redo", ()),
    "BACK_SPACE": ("backspace", (True,)),
    "DEL": ("delete", (True,)),
}
_ARROWS = frozenset({"LEFT_ARROW", "RIGHT_ARROW"})


def _over_view3d(context, event) -> bool:
    """Keys are captured only while the mouse is over a 3D viewport; other editors keep theirs."""
    screen = context.window.screen if context.window else None
    for area in screen.areas if screen else ():
        inside_x = area.x <= event.mouse_x < area.x + area.width
        if inside_x and area.y <= event.mouse_y < area.y + area.height:
            return area.type == "VIEW_3D"
    return False


def _printable(text: str) -> bool:
    return bool(text) and all(ord(ch) >= 32 and ord(ch) != 127 for ch in text)


def _call(buffer: TextBuffer, action: tuple[str, tuple]) -> bool:
    name, args = action
    return getattr(buffer, name)(*args)


class ARABIC_TEXT_OT_typing(bpy.types.Operator):
    bl_idname = OP_TYPING
    bl_label = "Arabic Typing"
    bl_description = (
        "Start or stop typing Arabic into the active text object. "
        "Letters are joined and ordered right to left while you type"
    )
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context) -> bool:
        return SESSION.active or active_text_object(context) is not None

    # ------------------------------------------------------------------ start / stop

    def invoke(self, context, _event):
        if SESSION.active:
            SESSION.stop_requested = True  # the running session finishes on its next event
            overlay.tag_redraw()
            return {"CANCELLED"}
        obj = active_text_object(context)
        if obj is None or not is_editable(obj):
            self.report({"ERROR"}, "Select a local (not linked) text object")
            return {"CANCELLED"}
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        prefs = get_prefs()
        report_outcome(self, prepare(obj.data, prefs), quiet=True)
        workspace = context.workspace.name if context.workspace else ""
        SESSION.start(obj.name, settings(obj.data).source, prefs.cursor, workspace)
        refresh(obj.data)
        overlay.enable(f"ARABIC TYPING  ·  {obj.name}", _HINT, prefs.show_overlay)
        overlay.set_status(workspace, f"Arabic typing: {obj.name}  —  {_HINT}")
        wm = context.window_manager
        self._timer = wm.event_timer_add(MODAL_TIMER_SECONDS, window=context.window)
        wm.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _cleanup(self, context) -> None:
        obj = SESSION.target()
        workspace = SESSION.workspace_name
        SESSION.stop()
        if obj is not None and is_editable(obj):
            refresh(obj.data, with_cursor=False)
        timer = getattr(self, "_timer", None)
        if timer is not None:
            context.window_manager.event_timer_remove(timer)
            self._timer = None
        overlay.disable()
        overlay.set_status(workspace, None)

    def _finish(self, context):
        self._cleanup(context)
        return {"FINISHED"}

    def cancel(self, context) -> None:
        self._cleanup(context)

    # ------------------------------------------------------------------ events

    def modal(self, context, event):
        obj = SESSION.target()
        if (
            SESSION.stop_requested
            or obj is None
            or obj.mode != "OBJECT"
            or context.view_layer.objects.active != obj
        ):
            return self._finish(context)
        if event.type == "TIMER" or not _over_view3d(context, event):
            return {"PASS_THROUGH"}
        source = settings(obj.data).source
        if SESSION.buffer.text != source:  # changed outside the session (Edit > Undo, panel)
            SESSION.buffer.replace_all(source)
        try:
            return self._dispatch(context, event, obj.data)
        except (RuntimeError, ReferenceError, TypeError, ValueError):
            log.exception("typing event failed")
            self.report({"ERROR"}, "Arabic typing stopped after an error (see the console)")
            return self._finish(context)

    def _dispatch(self, context, event, curve):
        if event.type in _FINISH_KEYS or (event.type == KEYMAP_KEY and event.ctrl):
            return self._finish(context) if event.value == "PRESS" else {"RUNNING_MODAL"}
        if (event.ctrl or event.oskey) and not event.alt:  # Ctrl+Alt is AltGr: it types text
            return self._ctrl_key(context, event, curve)
        action = self._edit_action(event, curve)
        if action is not None:
            return self._apply(event, curve, action)
        if event.unicode and _printable(event.unicode):
            if event.value == "PRESS" or event.type == _TEXT_EVENT:
                self._changed(curve, SESSION.buffer.insert(event.unicode))
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    @staticmethod
    def _forward(event, curve) -> bool:
        """Left arrow moves forward in right-to-left text, backward in left-to-right text."""
        return (event.type == "LEFT_ARROW") == (settings(curve).direction != "LTR")

    def _edit_action(self, event, curve) -> tuple[str, tuple] | None:
        if event.type in _ARROWS:
            return ("move", (1 if self._forward(event, curve) else -1,))
        return _EDIT_KEYS.get(event.type)

    def _ctrl_key(self, context, event, curve):
        if event.type == "C":
            if event.value == "PRESS":
                context.window_manager.clipboard = SESSION.buffer.text
            return {"RUNNING_MODAL"}
        if event.type == "V":
            return self._apply(event, curve, ("insert", (context.window_manager.clipboard,)))
        if event.type == "Z":
            return self._apply(event, curve, ("redo", ()) if event.shift else ("undo", ()))
        if event.type in _ARROWS:
            return self._apply(event, curve, ("move_word", (self._forward(event, curve),)))
        action = _CTRL_KEYS.get(event.type)
        if action is None:
            return {"PASS_THROUGH"}  # Ctrl+S, Ctrl+O ... keep working
        return self._apply(event, curve, action)

    def _apply(self, event, curve, action: tuple[str, tuple]):
        if event.value == "PRESS":
            self._changed(curve, _call(SESSION.buffer, action))
        return {"RUNNING_MODAL"}

    def _changed(self, curve, text_changed: bool) -> None:
        """Push the buffer into the object; the caret may move even when the text does not."""
        if text_changed:
            write_source(curve, SESSION.buffer.text)
        refresh(curve)
        overlay.tag_redraw()


def stop_now() -> bpy.types.Object | None:
    """End the session at once (the modal handler then finishes on its next event)."""
    obj = SESSION.target()
    workspace = SESSION.workspace_name
    SESSION.stop()
    if obj is not None and is_editable(obj):
        refresh(obj.data, with_cursor=False)
    overlay.disable()
    overlay.set_status(workspace, None)
    return obj


class ARABIC_TEXT_OT_switch_language(bpy.types.Operator):
    bl_idname = OP_SWITCH
    bl_label = "Switch Typing Language"
    bl_description = (
        "Switch the active text object between Arabic typing (joined, right to left) "
        "and Blender's own text editing"
    )
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context) -> bool:
        if SESSION.active:
            return True
        obj = active_text_object(context)
        return obj is not None and is_editable(obj)

    def invoke(self, context, _event):
        return self.execute(context)

    def execute(self, context):
        if SESSION.active:
            obj = stop_now()
            if obj is not None and context.view_layer.objects.active == obj:
                bpy.ops.object.mode_set(mode="EDIT")
            return {"FINISHED"}
        if context.area is None or context.area.type != "VIEW_3D":
            self.report({"ERROR"}, "Use this from the 3D viewport")
            return {"CANCELLED"}
        return bpy.ops.arabic_text.typing("INVOKE_DEFAULT")


CLASSES = (ARABIC_TEXT_OT_typing, ARABIC_TEXT_OT_switch_language)
