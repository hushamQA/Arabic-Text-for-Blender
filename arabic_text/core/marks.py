"""Place Arabic marks (harakat) the way Blender can draw them.

Blender has no GPOS, but it handles zero-width marks itself: it centres one over the glyph
before it, decides from the mark's own height whether it belongs above or below, and moves it
clear of tall letters and descenders. Fonts built for an OpenType engine defeat that:

* marks with an advance width are not treated as marks, so they open gaps between letters;
* marks drawn at the baseline (placed only by GPOS anchors) are taken for the wrong side.

The fix reads what the font itself asks for: the median offset its `mark` anchors give a mark
on common short letters. Each mark becomes a zero-width copy drawn at that height, and Blender
does the rest. Marks the font gives no anchors keep their drawing (only their width is fixed).
"""

import struct
from dataclasses import dataclass
from statistics import median
from typing import Final

from . import otl
from .arabic_data import is_mark
from .sfnt import SfntFont, u16

MARK_RANGES: Final = ((0x0610, 0x061A), (0x064B, 0x065F), (0x0670, 0x0670), (0x06D6, 0x06ED))
# Letters a mark usually sits on: short shapes (Blender itself lifts marks over tall letters).
REFERENCE_LETTERS: Final = "بتثنيسشصضفقمهعغحجخ"
# Height difference (fraction of the em) too small to be worth a new glyph.
TOLERANCE_EM: Final = 0.02


@dataclass(frozen=True, slots=True)
class MarkFix:
    glyph: int
    dy: int  # font units to move the outline up (negative: down)
    advance: int  # the mark's current advance width (made 0)


def mark_codepoints(cmap: dict[int, int]) -> list[int]:
    return [
        cp
        for start, end in MARK_RANGES
        for cp in range(start, end + 1)
        if cp in cmap and is_mark(chr(cp))
    ]


def advance_of(font: SfntFont, gid: int) -> int:
    hmtx, hhea = font.tables.get("hmtx", b""), font.tables.get("hhea", b"")
    if len(hhea) < 36:
        return 0
    count = u16(hhea, 34)
    index = min(gid, count - 1)
    if count == 0 or 4 * index + 2 > len(hmtx):
        return 0
    return u16(hmtx, 4 * index)


def zero_advance(font: SfntFont, gid: int) -> bool:
    """Set a glyph's advance to 0 in hmtx; False when the advance is shared (no own entry)."""
    hmtx, count = bytearray(font.tables["hmtx"]), u16(font.tables["hhea"], 34)
    if gid >= count or 4 * gid + 2 > len(hmtx):
        return False
    struct.pack_into(">H", hmtx, 4 * gid, 0)
    font.tables["hmtx"] = bytes(hmtx)
    return True


def find_fixes(font: SfntFont, cmap: dict[int, int], refs: list[int]) -> dict[int, MarkFix]:
    """code point -> fix, for the marks Blender would draw badly.

    refs: glyphs of the reference letters as the font shapes them (see fontpatch).
    """
    head = font.tables.get("head", b"")
    units = u16(head, 18) if len(head) >= 20 else 1000
    anchors = otl.read_mark_attachment(font)
    fixes = {}
    for cp in mark_codepoints(cmap):
        glyph = cmap[cp]
        offsets = [otl.mark_offset(anchors, ref, glyph) for ref in refs]
        heights = [offset[1] for offset in offsets if offset is not None]
        dy = round(median(heights)) if heights else 0
        if abs(dy) < TOLERANCE_EM * units:
            dy = 0
        advance = advance_of(font, glyph)
        if dy or advance:
            fixes[cp] = MarkFix(glyph, dy, advance)
    return fixes
