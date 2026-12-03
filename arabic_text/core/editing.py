"""Logical text buffer with caret, word moves and grouped undo (no bpy)."""

from dataclasses import dataclass, field

from .arabic_data import is_mark

_UNDO_LIMIT = 400


def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or is_mark(ch) or ch == "ـ"


def normalize_input(text: str) -> str:
    """Line breaks to '\\n', tabs to spaces, other control characters dropped."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    return "".join(ch for ch in text if ch == "\n" or (ord(ch) >= 32 and ord(ch) != 127))


@dataclass(slots=True)
class TextBuffer:
    text: str = ""
    caret: int = 0
    limit: int = _UNDO_LIMIT
    undo_stack: list[tuple[str, int]] = field(default_factory=list)
    redo_stack: list[tuple[str, int]] = field(default_factory=list)
    last_kind: str = ""

    def reset(self, text: str) -> None:
        self.text, self.caret = text, len(text)
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.last_kind = ""

    def _snapshot(self, kind: str) -> None:
        """Consecutive edits of the same kind form one undo step (one word, one deletion run)."""
        if kind != self.last_kind or kind == "other":
            self.undo_stack.append((self.text, self.caret))
            del self.undo_stack[: -self.limit]
        self.redo_stack.clear()
        self.last_kind = kind

    # ------------------------------------------------------------------ edits

    def insert(self, text: str) -> bool:
        text = normalize_input(text)
        if not text:
            return False
        grouped = len(text) == 1 and not text.isspace()
        self._snapshot("insert" if grouped else "other")
        self.text = self.text[: self.caret] + text + self.text[self.caret :]
        self.caret += len(text)
        return True

    def backspace(self, word: bool = False) -> bool:
        if self.caret == 0:
            return False
        start = self._word_left() if word else self.caret - 1
        self._snapshot("other" if word else "backspace")
        self.text = self.text[:start] + self.text[self.caret :]
        self.caret = start
        return True

    def delete(self, word: bool = False) -> bool:
        if self.caret >= len(self.text):
            return False
        end = self._word_right() if word else self.caret + 1
        self._snapshot("other" if word else "delete")
        self.text = self.text[: self.caret] + self.text[end:]
        return True

    def replace_all(self, text: str) -> bool:
        if text == self.text:
            return False
        self._snapshot("other")
        self.text, self.caret = text, min(self.caret, len(text))
        return True

    # ------------------------------------------------------------------ caret

    def _moved(self, caret: int) -> bool:
        caret = max(0, min(caret, len(self.text)))
        changed = caret != self.caret
        self.caret = caret
        self.last_kind = ""
        return changed

    def move(self, delta: int) -> bool:
        return self._moved(self.caret + delta)

    def _word_left(self) -> int:
        i = self.caret
        while i > 0 and not _is_word_char(self.text[i - 1]):
            i -= 1
        while i > 0 and _is_word_char(self.text[i - 1]):
            i -= 1
        return i

    def _word_right(self) -> int:
        i, count = self.caret, len(self.text)
        while i < count and not _is_word_char(self.text[i]):
            i += 1
        while i < count and _is_word_char(self.text[i]):
            i += 1
        return i

    def move_word(self, forward: bool) -> bool:
        return self._moved(self._word_right() if forward else self._word_left())

    def _line_start(self, index: int) -> int:
        return self.text.rfind("\n", 0, index) + 1

    def _line_end(self, index: int) -> int:
        end = self.text.find("\n", index)
        return len(self.text) if end < 0 else end

    def home(self) -> bool:
        return self._moved(self._line_start(self.caret))

    def end(self) -> bool:
        return self._moved(self._line_end(self.caret))

    def line(self, step: int) -> bool:
        """Move to the previous (-1) or next (+1) line, keeping the column."""
        start = self._line_start(self.caret)
        column = self.caret - start
        if step < 0:
            if start == 0:
                return False
            target = self._line_start(start - 1)
        else:
            end = self._line_end(self.caret)
            if end >= len(self.text):
                return False
            target = end + 1
        return self._moved(min(target + column, self._line_end(target)))

    # ------------------------------------------------------------------ history

    def undo(self) -> bool:
        if not self.undo_stack:
            return False
        self.redo_stack.append((self.text, self.caret))
        self.text, self.caret = self.undo_stack.pop()
        self.last_kind = ""
        return True

    def redo(self) -> bool:
        if not self.redo_stack:
            return False
        self.undo_stack.append((self.text, self.caret))
        self.text, self.caret = self.redo_stack.pop()
        self.last_kind = ""
        return True
