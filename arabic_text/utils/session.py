"""Runtime state of the single live typing session (never saved in the .blend)."""

import bpy

from ..core.editing import TextBuffer


class TypingSession:
    """One owner for everything the modal typing operator keeps between events."""

    def __init__(self) -> None:
        self.buffer = TextBuffer()
        self.active = False
        self.object_name = ""
        self.workspace_name = ""
        self.cursor = ""
        self.stop_requested = False
        self.guard = False  # True while the session itself writes the source property

    def start(self, object_name: str, text: str, cursor: str, workspace_name: str) -> None:
        self.buffer.reset(text)
        self.active = True
        self.object_name = object_name
        self.workspace_name = workspace_name
        self.cursor = cursor
        self.stop_requested = False
        self.guard = False

    def stop(self) -> None:
        self.active = False
        self.object_name = ""
        self.stop_requested = False
        self.guard = False
        self.buffer.reset("")

    def target(self) -> bpy.types.Object | None:
        """The object being typed into, re-fetched by name (never a stored reference)."""
        if not self.active:
            return None
        obj = bpy.data.objects.get(self.object_name)
        return obj if obj is not None and obj.type == "FONT" else None

    def owns(self, curve: bpy.types.TextCurve) -> bool:
        obj = self.target()
        return obj is not None and obj.data == curve

    def caret_for(self, curve: bpy.types.TextCurve) -> tuple[int, str]:
        """(caret, cursor glyph) when this curve is being typed into, else (-1, '')."""
        if self.owns(curve):
            return self.buffer.caret, self.cursor
        return -1, ""


SESSION = TypingSession()
