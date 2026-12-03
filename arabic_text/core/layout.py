"""Logical text -> visual string that Blender can display left to right, plus caret mapping."""

import unicodedata
from bisect import bisect_left
from dataclasses import dataclass
from typing import Final, NamedTuple

from .arabic_data import INVISIBLE, is_mark, is_presentation_form
from .bidi import MIRROR, paragraph_level, resolve_levels, visual_order
from .shaper import shape

_DIGITS: Final = {
    "ARABIC": "٠١٢٣٤٥٦٧٨٩",
    "PERSIAN": "۰۱۲۳۴۵۶۷۸۹",
    "WESTERN": "0123456789",
}
_ALL_DIGITS: Final = "0123456789٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹"


@dataclass(frozen=True, slots=True)
class ShapeOptions:
    """How a text is displayed; `supported` lists presentation forms the font can draw."""

    supported: frozenset[int] | None = None
    ligatures: bool = True
    strip_marks: bool = False
    digits: str = "KEEP"
    direction: str = "RTL"


class Glyph(NamedTuple):
    char: str
    source: int
    level: int


class VisualText(NamedTuple):
    text: str
    caret: int  # index in `text` where the caret sits, -1 when not requested


def convert_digits(text: str, mode: str) -> str:
    target = _DIGITS.get(mode)
    if target is None:
        return text
    table = {ord(d): target[i % 10] for i, d in enumerate(_ALL_DIGITS)}
    return text.translate(table)


def _fix_mark_clusters(glyphs: list[Glyph]) -> list[Glyph]:
    """Inside right-to-left runs keep each base letter before its marks (L3)."""
    out: list[Glyph] = []
    i = 0
    while i < len(glyphs):
        g = glyphs[i]
        if not (g.level % 2 and is_mark(g.char)):
            out.append(g)
            i += 1
            continue
        j = i
        while j < len(glyphs) and glyphs[j].level % 2 and is_mark(glyphs[j].char):
            j += 1
        marks = glyphs[i:j]
        if j < len(glyphs) and glyphs[j].level % 2:
            out.append(glyphs[j])
            out.extend(reversed(marks))
            i = j + 1
        else:
            out.extend(marks)
            i = j
    return out


def _visual_glyphs(line: str, opts: ShapeOptions) -> tuple[list[Glyph], int]:
    text = convert_digits(line, opts.digits)
    shaped = shape(text, opts.supported, opts.ligatures)
    if opts.strip_marks:
        shaped = [(ch, src) for ch, src in shaped if not is_mark(ch)]
    base = paragraph_level(text, opts.direction)
    chars = [ch for ch, _ in shaped]
    levels = resolve_levels(chars, base)
    glyphs = []
    for k in visual_order(levels):
        ch = chars[k]
        if levels[k] % 2:
            ch = MIRROR.get(ch, ch)
        glyphs.append(Glyph(ch, shaped[k][1], levels[k]))
    glyphs = _fix_mark_clusters(glyphs)
    return [g for g in glyphs if g.char not in INVISIBLE], base


def _visual_caret(glyphs: list[Glyph], base: int, caret: int) -> int:
    """Visual index of a logical caret: after the glyph of the previous logical character."""
    position: dict[int, int] = {}
    for v, g in enumerate(glyphs):
        position.setdefault(g.source, v)
    sources = sorted(position)
    k = bisect_left(sources, caret)  # sources[:k] lie before the caret
    while k > 0:  # inside right-to-left runs a caret after a mark belongs after its base
        g = glyphs[position[sources[k - 1]]]
        if not (g.level % 2 and is_mark(g.char)) or k == 1:
            break
        k -= 1
    if k > 0:
        v = position[sources[k - 1]]
        return v if glyphs[v].level % 2 else _after_cluster(glyphs, v)
    if not sources:
        return len(glyphs) if base % 2 else 0
    v = position[sources[0]]
    return _after_cluster(glyphs, v) if glyphs[v].level % 2 else v


def _after_cluster(glyphs: list[Glyph], v: int) -> int:
    """Visual index right after glyph `v` and the marks drawn on it."""
    v += 1
    while v < len(glyphs) and is_mark(glyphs[v].char):
        v += 1
    return v


def render_line(line: str, opts: ShapeOptions, caret: int = -1) -> VisualText:
    """Shape and reorder one line; `caret` is a logical index (0..len) or -1."""
    glyphs, base = _visual_glyphs(line, opts)
    text = "".join(g.char for g in glyphs)
    if caret < 0:
        return VisualText(text, -1)
    return VisualText(text, _visual_caret(glyphs, base, caret))


def render(source: str, opts: ShapeOptions, caret: int = -1) -> VisualText:
    """Shape a multi-line logical text; the caret is mapped to the visual string."""
    lines = source.split("\n")
    out: list[str] = []
    visual_caret = -1
    offset = 0
    start = 0
    for line in lines:
        local = caret - start if start <= caret <= start + len(line) else -1
        if visual_caret >= 0:
            local = -1
        result = render_line(line, opts, local)
        if result.caret >= 0:
            visual_caret = offset + result.caret
        out.append(result.text)
        offset += len(result.text) + 1
        start += len(line) + 1
    return VisualText("\n".join(out), visual_caret)


def insert_cursor(visual: VisualText, cursor: str) -> str:
    if visual.caret < 0 or not cursor:
        return visual.text
    return visual.text[: visual.caret] + cursor + visual.text[visual.caret :]


def _unshape_char(ch: str) -> str:
    if is_presentation_form(ch):
        return unicodedata.normalize("NFKC", ch)
    return ch


def visual_to_logical(text: str) -> str:
    """Best-effort recovery of logical text from already shaped visual text (version 1.0)."""
    lines = []
    for line in text.split("\n"):
        levels = resolve_levels(line, 1)
        order = visual_order(levels)
        chars = []
        i = 0
        while i < len(order):
            k = order[i]
            rtl = levels[k] % 2 == 1
            j = i
            while rtl and j < len(order) and is_mark(line[order[j]]):
                j += 1
            if j > i and j < len(order) and levels[order[j]] % 2 == 1:
                # shaped right-to-left text keeps marks after their letter: put them back after it
                chars.append(_unshape_char(line[order[j]]))
                chars.extend(line[order[m]] for m in reversed(range(i, j)))
                i = j + 1
                continue
            ch = MIRROR.get(line[k], line[k]) if rtl else line[k]
            chars.append(_unshape_char(ch))
            i += 1
        lines.append("".join(chars))
    return "\n".join(lines)


def looks_shaped(text: str) -> bool:
    """True when the text already holds presentation forms (shaped by an older version)."""
    return any(is_presentation_form(ch) for ch in text)
