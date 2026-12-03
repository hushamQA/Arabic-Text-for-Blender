"""Append composite glyphs to a TrueType font (letter skeleton + positioned dots/marks)."""

import struct
from dataclasses import dataclass, field
from typing import Final

from .sfnt import SfntFont, u16, u32

_ARGS_ARE_WORDS: Final = 0x0001
_ARGS_ARE_XY: Final = 0x0002
_MORE_COMPONENTS: Final = 0x0020
_USE_MY_METRICS: Final = 0x0200
_BLOCKING_TABLES: Final = ("glyf", "loca", "hmtx", "hhea", "maxp", "head")
_UNSUPPORTED_TABLES: Final = ("CFF ", "CFF2")
# Tables indexed per glyph that cannot follow new glyphs. Blender always draws the default
# instance of a variable font, so dropping the variation tables keeps exactly what it shows.
_PER_GLYPH_TABLES: Final = (
    "hdmx",
    "LTSH",
    "vhea",
    "vmtx",
    "gvar",
    "fvar",
    "avar",
    "cvar",
    "HVAR",
    "VVAR",
    "MVAR",
)


def can_add_glyphs(font: SfntFont) -> bool:
    """Composite synthesis needs TrueType (glyf) outlines."""
    if any(tag in font.tables for tag in _UNSUPPORTED_TABLES):
        return False
    return all(tag in font.tables for tag in _BLOCKING_TABLES)


@dataclass(slots=True)
class GlyphTable:
    """Editable view of glyf/loca/hmtx; new glyphs are appended at the end."""

    glyphs: list[bytes]
    metrics: list[tuple[int, int]]
    added: dict[tuple[tuple[int, int, int], ...], int] = field(default_factory=dict)

    @classmethod
    def from_font(cls, font: SfntFont) -> "GlyphTable":
        count = u16(font.tables["maxp"], 4)
        long_loca = struct.unpack_from(">h", font.tables["head"], 50)[0] == 1
        loca = font.tables["loca"]
        if long_loca:
            offsets = [u32(loca, 4 * i) for i in range(count + 1)]
        else:
            offsets = [2 * u16(loca, 2 * i) for i in range(count + 1)]
        glyf = font.tables["glyf"]
        glyphs = [glyf[offsets[i] : offsets[i + 1]] for i in range(count)]
        return cls(glyphs, _read_metrics(font, count))

    def bbox(self, gid: int) -> tuple[int, int, int, int] | None:
        data = self.glyphs[gid]
        if len(data) < 10:
            return None
        return struct.unpack_from(">hhhh", data, 2)

    def add_composite(self, parts: tuple[tuple[int, int, int], ...], advance: int = -1) -> int:
        """parts = ((gid, dx, dy), ...); the first part gives the advance unless one is given."""
        key = (*parts, (-1, advance, 0)) if advance >= 0 else parts
        if key in self.added:
            return self.added[key]
        boxes = []
        for gid, dx, dy in parts:
            box = self.bbox(gid)
            if box is not None:
                boxes.append((box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy))
        if not boxes:
            boxes = [(0, 0, 0, 0)]
        x_min, y_min = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x_max, y_max = max(b[2] for b in boxes), max(b[3] for b in boxes)
        blob = struct.pack(">hhhhh", -1, x_min, y_min, x_max, y_max)
        for i, (gid, dx, dy) in enumerate(parts):
            flags = _ARGS_ARE_WORDS | _ARGS_ARE_XY
            flags |= _MORE_COMPONENTS if i < len(parts) - 1 else 0
            flags |= _USE_MY_METRICS if i == 0 and advance < 0 else 0
            blob += struct.pack(">HHhh", flags, gid, dx, dy)
        new_gid = len(self.glyphs)
        self.glyphs.append(blob)
        width = self.metrics[parts[0][0]][0] if advance < 0 else advance
        self.metrics.append((width, x_min))
        self.added[key] = new_gid
        return new_gid

    def write_into(self, font: SfntFont) -> None:
        if not self.added:
            return
        count = len(self.glyphs)
        glyf, offsets = bytearray(), []
        for blob in self.glyphs:
            offsets.append(len(glyf))
            glyf += blob + b"\0" * (-len(blob) % 4)
        offsets.append(len(glyf))
        font.tables["glyf"] = bytes(glyf)
        font.tables["loca"] = struct.pack(f">{count + 1}I", *offsets)
        font.tables["hmtx"] = b"".join(struct.pack(">Hh", a, b) for a, b in self.metrics)
        _set(font, "head", 50, ">h", 1)
        _set(font, "hhea", 34, ">H", count)
        _set(font, "maxp", 4, ">H", count)
        _update_maxp_components(font, max(len(p) for p in self.added))
        _post_without_names(font)
        for tag in _PER_GLYPH_TABLES:
            font.tables.pop(tag, None)


def _read_metrics(font: SfntFont, count: int) -> list[tuple[int, int]]:
    hmtx = font.tables["hmtx"]
    long_count = min(u16(font.tables["hhea"], 34), count)
    metrics = [struct.unpack_from(">Hh", hmtx, 4 * i) for i in range(long_count)]
    last = metrics[-1][0] if metrics else 0
    for i in range(count - long_count):
        at = 4 * long_count + 2 * i
        lsb = struct.unpack_from(">h", hmtx, at)[0] if at + 2 <= len(hmtx) else 0
        metrics.append((last, lsb))
    return metrics


def _set(font: SfntFont, tag: str, offset: int, fmt: str, value: int) -> None:
    blob = bytearray(font.tables[tag])
    struct.pack_into(fmt, blob, offset, value)
    font.tables[tag] = bytes(blob)


def _update_maxp_components(font: SfntFont, parts: int) -> None:
    maxp = font.tables["maxp"]
    if len(maxp) < 32 or u32(maxp, 0) != 0x00010000:
        return
    _set(font, "maxp", 28, ">H", max(u16(maxp, 28), parts))
    _set(font, "maxp", 30, ">H", max(u16(maxp, 30), 1) + 1)


def _post_without_names(font: SfntFont) -> None:
    """Glyph names would no longer match the glyph count: switch `post` to version 3."""
    post = font.tables.get("post")
    if post and len(post) >= 32 and u32(post, 0) == 0x00020000:
        font.tables["post"] = struct.pack(">I", 0x00030000) + post[4:32]
