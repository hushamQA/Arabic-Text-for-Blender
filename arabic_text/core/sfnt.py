"""Minimal sfnt container reader/writer and cmap codec (TTF, OTF, TTC, WOFF)."""

import struct
import zlib
from dataclasses import dataclass, field
from typing import Final

from .errors import FontFormatError

_SFNT_FLAVORS: Final = (b"\x00\x01\x00\x00", b"OTTO", b"true")
_CMAP_PREFERENCE: Final = ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0))
_DROP_TABLES: Final = ("DSIG",)
_CHECKSUM_MAGIC: Final = 0xB1B0AFBA


def u16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">H", data, offset)[0]


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from(">I", data, offset)[0]


def u16s(data: bytes, offset: int, count: int) -> tuple[int, ...]:
    return struct.unpack_from(f">{count}H", data, offset)


# ----------------------------------------------------------------------------- container


@dataclass(slots=True)
class SfntFont:
    flavor: bytes
    tables: dict[str, bytes] = field(default_factory=dict)


def _read_directory(data: bytes, offset: int) -> SfntFont:
    flavor = data[offset : offset + 4]
    if flavor not in _SFNT_FLAVORS:
        raise FontFormatError("Unsupported font format")
    count = u16(data, offset + 4)
    font = SfntFont(flavor)
    for i in range(count):
        rec = offset + 12 + 16 * i
        tag = data[rec : rec + 4].decode("latin-1")
        start, length = u32(data, rec + 8), u32(data, rec + 12)
        if start + length > len(data):
            raise FontFormatError(f"Table '{tag}' lies outside the file")
        font.tables[tag] = data[start : start + length]
    return font


def _read_woff(data: bytes) -> SfntFont:
    font = SfntFont(data[4:8])
    if font.flavor not in _SFNT_FLAVORS:
        raise FontFormatError("Unsupported WOFF flavor")
    for i in range(u16(data, 12)):
        rec = 44 + 20 * i
        tag = data[rec : rec + 4].decode("latin-1")
        start, comp_len, orig_len = u32(data, rec + 4), u32(data, rec + 8), u32(data, rec + 12)
        raw = data[start : start + comp_len]
        try:
            font.tables[tag] = zlib.decompress(raw) if comp_len < orig_len else raw
        except zlib.error as exc:
            raise FontFormatError(f"Damaged WOFF table '{tag}'") from exc
    return font


def read_font(data: bytes, index: int = 0) -> SfntFont:
    """Parse a TTF/OTF/TTC/WOFF file (WOFF2 needs Brotli and is rejected)."""
    try:
        signature = data[:4]
        if signature == b"ttcf":
            if index >= u32(data, 8):
                raise FontFormatError("Font index outside the collection")
            return _read_directory(data, u32(data, 12 + 4 * index))
        if signature == b"wOFF":
            return _read_woff(data)
        if signature == b"wOF2":
            raise FontFormatError("WOFF2 fonts are not supported, use the TTF/OTF version")
        return _read_directory(data, 0)
    except struct.error as exc:
        raise FontFormatError("Damaged font file") from exc


def _checksum(data: bytes) -> int:
    padded = data + b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(padded) // 4}I", padded)) & 0xFFFFFFFF


def write_font(font: SfntFont) -> bytes:
    """Serialize tables into a single sfnt file with valid checksums."""
    tags = sorted(t for t in font.tables if t not in _DROP_TABLES)
    count = len(tags)
    selector = max(count.bit_length() - 1, 0)
    search = (1 << selector) * 16
    header = font.flavor + struct.pack(">HHHH", count, search, selector, count * 16 - search)
    offset = 12 + 16 * count
    records, blobs, head_offset = [], [], -1
    for tag in tags:
        blob = font.tables[tag]
        if tag == "head":
            blob = blob[:8] + b"\0\0\0\0" + blob[12:]
            head_offset = offset
        records.append(
            struct.pack(">4sIII", tag.encode("latin-1"), _checksum(blob), offset, len(blob))
        )
        padded = blob + b"\0" * (-len(blob) % 4)
        blobs.append(padded)
        offset += len(padded)
    out = bytearray(header + b"".join(records) + b"".join(blobs))
    if head_offset >= 0:
        adjust = (_CHECKSUM_MAGIC - _checksum(bytes(out))) & 0xFFFFFFFF
        struct.pack_into(">I", out, head_offset + 8, adjust)
    return bytes(out)


# ----------------------------------------------------------------------------- cmap


def _cmap_format4(data: bytes, off: int) -> dict[int, int]:
    seg2 = u16(data, off + 6)
    segs = seg2 // 2
    ends = u16s(data, off + 14, segs)
    starts = u16s(data, off + 16 + seg2, segs)
    deltas = u16s(data, off + 16 + 2 * seg2, segs)
    range_base = off + 16 + 3 * seg2
    ranges = u16s(data, range_base, segs)
    out: dict[int, int] = {}
    for s in range(segs):
        for code in range(starts[s], min(ends[s], 0xFFFE) + 1):
            if ranges[s] == 0:
                gid = (code + deltas[s]) & 0xFFFF
            else:
                at = range_base + 2 * s + ranges[s] + 2 * (code - starts[s])
                if at + 2 > len(data):
                    continue
                gid = u16(data, at)
                gid = (gid + deltas[s]) & 0xFFFF if gid else 0
            if gid:
                out[code] = gid
    return out


def _cmap_format12(data: bytes, off: int) -> dict[int, int]:
    out: dict[int, int] = {}
    for g in range(u32(data, off + 12)):
        start, end, gid = struct.unpack_from(">III", data, off + 16 + 12 * g)
        for code in range(start, min(end, 0x10FFFF) + 1):
            out[code] = gid + code - start
    return out


def _cmap_simple(data: bytes, off: int, fmt: int) -> dict[int, int]:
    if fmt == 0:
        return {c: g for c, g in enumerate(data[off + 6 : off + 262]) if g}
    first, count = u16(data, off + 6), u16(data, off + 8)
    return {first + i: g for i, g in enumerate(u16s(data, off + 10, count)) if g}


_CMAP_READERS: Final = {4: _cmap_format4, 12: _cmap_format12}


def _cmap_records(data: bytes) -> list[tuple[int, int, int]]:
    return [struct.unpack_from(">HHI", data, 4 + 8 * i) for i in range(u16(data, 2))]


def read_cmap(font: SfntFont) -> dict[int, int]:
    """Best Unicode character map of the font: code point -> glyph id."""
    data = font.tables.get("cmap")
    if not data:
        return {}
    try:
        by_key = {(p, e): off for p, e, off in _cmap_records(data)}
        for key in _CMAP_PREFERENCE:
            off = by_key.get(key)
            if off is None:
                continue
            fmt = u16(data, off)
            if fmt in _CMAP_READERS:
                return _CMAP_READERS[fmt](data, off)
            if fmt in (0, 6):
                return _cmap_simple(data, off, fmt)
    except struct.error as exc:
        raise FontFormatError("Damaged cmap table") from exc
    return {}


def variation_subtable(font: SfntFont) -> bytes | None:
    data = font.tables.get("cmap", b"")
    for pid, eid, off in _cmap_records(data) if data else ():
        if (pid, eid) == (0, 5) and u16(data, off) == 14:
            return data[off : off + u32(data, off + 2)]
    return None


def _segments(pairs: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    runs: list[list[tuple[int, int]]] = []
    for code, gid in pairs:
        if runs and runs[-1][-1][0] + 1 == code:
            runs[-1].append((code, gid))
        else:
            runs.append([(code, gid)])
    return runs


def _build_format4(pairs: list[tuple[int, int]]) -> bytes | None:
    runs = _segments([p for p in pairs if p[0] < 0xFFFF])
    runs.append([(0xFFFF, 0)])
    count = len(runs)
    ends, starts, deltas, offsets, glyphs = [], [], [], [], []
    for s, run in enumerate(runs):
        first = run[0][0]
        starts.append(first)
        ends.append(run[-1][0])
        delta = (run[0][1] - first) & 0xFFFF
        if s == count - 1:
            deltas.append(1)
            offsets.append(0)
        elif all(((g - c) & 0xFFFF) == delta for c, g in run):
            deltas.append(delta)
            offsets.append(0)
        else:
            deltas.append(0)
            offsets.append(2 * (count - s) + 2 * len(glyphs))
            glyphs.extend(g for _, g in run)
    length = 16 + 8 * count + 2 * len(glyphs)
    if length > 0xFFFF:
        return None
    selector = max(count.bit_length() - 1, 0)
    search = 2 * (1 << selector)
    head = struct.pack(">7H", 4, length, 0, 2 * count, search, selector, 2 * count - search)
    body = struct.pack(f">{count}H", *ends) + b"\0\0" + struct.pack(f">{count}H", *starts)
    body += struct.pack(f">{count}H", *deltas) + struct.pack(f">{count}H", *offsets)
    return head + body + struct.pack(f">{len(glyphs)}H", *glyphs)


def _build_format12(pairs: list[tuple[int, int]]) -> bytes:
    groups: list[list[int]] = []
    for code, gid in pairs:
        last = groups[-1] if groups else None
        if last and last[1] + 1 == code and last[2] + code - last[0] == gid:
            last[1] = code
        else:
            groups.append([code, code, gid])
    head = struct.pack(">HHIII", 12, 0, 16 + 12 * len(groups), 0, len(groups))
    return head + b"".join(struct.pack(">III", *g) for g in groups)


def build_cmap(mapping: dict[int, int], variations: bytes | None = None) -> bytes:
    """New cmap table (format 4 for the BMP, format 12 when needed, format 14 kept)."""
    pairs = sorted((c, g) for c, g in mapping.items() if g and 0 <= c <= 0x10FFFF)
    fmt4 = _build_format4([p for p in pairs if p[0] <= 0xFFFF])
    subtables: list[tuple[int, int, bytes]] = []
    if fmt4 is not None:
        subtables += [(0, 3, fmt4), (3, 1, fmt4)]
    if fmt4 is None or any(c > 0xFFFF for c, _ in pairs):
        fmt12 = _build_format12(pairs)
        subtables += [(0, 4, fmt12), (3, 10, fmt12)]
    if variations:
        subtables.append((0, 5, variations))
    subtables.sort(key=lambda s: (s[0], s[1]))
    offset = 4 + 8 * len(subtables)
    records, blobs, placed = [], [], {}
    for pid, eid, blob in subtables:
        if id(blob) not in placed:
            placed[id(blob)] = offset
            blobs.append(blob)
            offset += len(blob)
        records.append(struct.pack(">HHI", pid, eid, placed[id(blob)]))
    return struct.pack(">HH", 0, len(subtables)) + b"".join(records) + b"".join(blobs)
