"""OpenType Layout reading: the GSUB/GPOS pieces needed to resolve Arabic letter forms."""

import struct
from dataclasses import dataclass, field
from typing import Final

from .errors import FontFormatError
from .sfnt import SfntFont, u16, u16s, u32

GSUB_FEATURES: Final = ("ccmp", "isol", "fina", "init", "medi", "rlig", "liga", "calt")
GPOS_FEATURES: Final = ("mark",)
_SCRIPT_PREFERENCE: Final = (b"arab", b"DFLT")

Sequence = tuple[int, ...]
Anchor = tuple[int, int]


@dataclass(slots=True)
class SubstLookup:
    single: dict[int, int] = field(default_factory=dict)
    multiple: dict[int, Sequence] = field(default_factory=dict)
    ligature: dict[int, list[tuple[Sequence, int]]] = field(default_factory=dict)

    def apply(self, glyphs: Sequence) -> Sequence:
        """Apply single and multiple substitutions to every glyph of a sequence."""
        out: list[int] = []
        for g in glyphs:
            if g in self.single:
                out.append(self.single[g])
            elif g in self.multiple:
                out.extend(self.multiple[g])
            else:
                out.append(g)
        return tuple(out)


@dataclass(slots=True)
class MarkBaseTable:
    marks: dict[int, tuple[int, Anchor]] = field(default_factory=dict)
    bases: dict[int, tuple[Anchor | None, ...]] = field(default_factory=dict)


# ----------------------------------------------------------------------------- shared


def coverage(data: bytes, off: int) -> list[int]:
    fmt = u16(data, off)
    if fmt == 1:
        return list(u16s(data, off + 4, u16(data, off + 2)))
    if fmt == 2:
        glyphs: list[int] = []
        for r in range(u16(data, off + 2)):
            start, end, _ = u16s(data, off + 4 + 6 * r, 3)
            glyphs.extend(range(start, end + 1))
        return glyphs
    return []


def _script_tables(data: bytes) -> list[int]:
    script_list = u16(data, 4)
    scripts = {}
    for i in range(u16(data, script_list)):
        rec = script_list + 2 + 6 * i
        scripts[data[rec : rec + 4]] = script_list + u16(data, rec + 4)
    preferred = [scripts[t] for t in _SCRIPT_PREFERENCE if t in scripts]
    return preferred[:1] or list(scripts.values())


def _feature_indices(data: bytes) -> set[int]:
    """Feature indices of the Arabic script (else DFLT, else every script)."""
    indices: set[int] = set()
    for script in _script_tables(data):
        default = u16(data, script)
        lang_offsets = [default] if default else []
        for k in range(u16(data, script + 2)):
            lang_offsets.append(u16(data, script + 4 + 6 * k + 4))
        for lang in lang_offsets:
            at = script + lang
            required = u16(data, at + 2)
            if required != 0xFFFF:
                indices.add(required)
            indices.update(u16s(data, at + 6, u16(data, at + 4)))
    return indices


def feature_lookups(data: bytes, wanted: tuple[str, ...]) -> dict[str, list[int]]:
    """Lookup indices of each wanted feature, in LookupList order."""
    feature_list = u16(data, 6)
    count = u16(data, feature_list)
    per_tag: dict[str, set[int]] = {}
    for index in _feature_indices(data):
        if index >= count:
            continue
        rec = feature_list + 2 + 6 * index
        tag = data[rec : rec + 4].decode("latin-1")
        if tag in wanted:
            feat = feature_list + u16(data, rec + 4)
            per_tag.setdefault(tag, set()).update(u16s(data, feat + 4, u16(data, feat + 2)))
    return {tag: sorted(indices) for tag, indices in per_tag.items()}


def _lookup_subtables(data: bytes, index: int) -> tuple[int, list[int]]:
    lookup_list = u16(data, 8)
    if index >= u16(data, lookup_list):
        return 0, []
    off = lookup_list + u16(data, lookup_list + 2 + 2 * index)
    kind = u16(data, off)
    return kind, [off + s for s in u16s(data, off + 6, u16(data, off + 4))]


# ----------------------------------------------------------------------------- GSUB


def _read_single(data: bytes, off: int, lookup: SubstLookup) -> None:
    fmt = u16(data, off)
    glyphs = coverage(data, off + u16(data, off + 2))
    if fmt == 1:
        delta = u16(data, off + 4)
        for g in glyphs:
            lookup.single.setdefault(g, (g + delta) & 0xFFFF)
    elif fmt == 2:
        for g, s in zip(glyphs, u16s(data, off + 6, u16(data, off + 4)), strict=False):
            lookup.single.setdefault(g, s)


def _read_multiple(data: bytes, off: int, lookup: SubstLookup) -> None:
    glyphs = coverage(data, off + u16(data, off + 2))
    for g, seq_off in zip(glyphs, u16s(data, off + 6, u16(data, off + 4)), strict=False):
        at = off + seq_off
        seq = u16s(data, at + 2, u16(data, at))
        if len(seq) == 1:
            lookup.single.setdefault(g, seq[0])
        elif seq:
            lookup.multiple.setdefault(g, seq)


def _read_ligature(data: bytes, off: int, lookup: SubstLookup) -> None:
    glyphs = coverage(data, off + u16(data, off + 2))
    for first, set_off in zip(glyphs, u16s(data, off + 6, u16(data, off + 4)), strict=False):
        base = off + set_off
        for lig_off in u16s(data, base + 2, u16(data, base)):
            at = base + lig_off
            lig_glyph, comp_count = u16(data, at), u16(data, at + 2)
            comps = u16s(data, at + 4, comp_count - 1) if comp_count > 1 else ()
            lookup.ligature.setdefault(first, []).append((tuple(comps), lig_glyph))


_SUBST_READERS: Final = {1: _read_single, 2: _read_multiple, 4: _read_ligature}


def _read_subst(data: bytes, off: int, kind: int, lookup: SubstLookup) -> None:
    if kind == 7:  # extension: unwrap to the real lookup type
        _read_subst(data, off + u32(data, off + 4), u16(data, off + 2), lookup)
    elif kind in _SUBST_READERS:
        _SUBST_READERS[kind](data, off, lookup)


def read_gsub(font: SfntFont) -> dict[str, list[SubstLookup]]:
    """Substitution lookups of the Arabic joining features, per feature tag."""
    data = font.tables.get("GSUB")
    if not data or len(data) < 10:
        return {}
    try:
        cache: dict[int, SubstLookup] = {}
        result: dict[str, list[SubstLookup]] = {}
        for tag, indices in feature_lookups(data, GSUB_FEATURES).items():
            for index in indices:
                if index not in cache:
                    kind, subtables = _lookup_subtables(data, index)
                    lookup = SubstLookup()
                    for sub in subtables:
                        try:
                            _read_subst(data, sub, kind, lookup)
                        except struct.error:
                            continue  # one damaged subtable must not hide the others
                    cache[index] = lookup
                result.setdefault(tag, []).append(cache[index])
        return result
    except struct.error as exc:
        raise FontFormatError("Damaged GSUB table") from exc


# ----------------------------------------------------------------------------- GPOS


def _anchor(data: bytes, off: int) -> Anchor:
    x, y = struct.unpack_from(">hh", data, off + 2)
    return x, y


def _read_mark_base(data: bytes, off: int) -> MarkBaseTable | None:
    if u16(data, off) != 1:
        return None
    marks = coverage(data, off + u16(data, off + 2))
    bases = coverage(data, off + u16(data, off + 4))
    classes = u16(data, off + 6)
    mark_array, base_array = off + u16(data, off + 8), off + u16(data, off + 10)
    table = MarkBaseTable()
    for i, glyph in enumerate(marks[: u16(data, mark_array)]):
        cls, anchor_off = u16s(data, mark_array + 2 + 4 * i, 2)
        table.marks[glyph] = (cls, _anchor(data, mark_array + anchor_off))
    for i, glyph in enumerate(bases[: u16(data, base_array)]):
        offsets = u16s(data, base_array + 2 + 2 * classes * i, classes)
        table.bases[glyph] = tuple(_anchor(data, base_array + o) if o else None for o in offsets)
    return table


def _mark_tables(data: bytes, off: int, kind: int) -> list[MarkBaseTable]:
    if kind == 9:
        return _mark_tables(data, off + u32(data, off + 4), u16(data, off + 2))
    if kind == 4:
        table = _read_mark_base(data, off)
        return [table] if table else []
    return []


def read_mark_attachment(font: SfntFont) -> list[MarkBaseTable]:
    """Mark-to-base anchors of the `mark` feature (used to place dots on letter skeletons)."""
    data = font.tables.get("GPOS")
    if not data or len(data) < 10:
        return []
    try:
        result: list[MarkBaseTable] = []
        for indices in feature_lookups(data, GPOS_FEATURES).values():
            for index in indices:
                kind, subtables = _lookup_subtables(data, index)
                for sub in subtables:
                    try:
                        result.extend(_mark_tables(data, sub, kind))
                    except struct.error:
                        continue
        return result
    except struct.error as exc:
        raise FontFormatError("Damaged GPOS table") from exc


def mark_offset(tables: list[MarkBaseTable], base: int, mark: int) -> Anchor | None:
    """Offset that puts `mark` on `base`, or None when the font defines no anchor pair."""
    for table in tables:
        entry = table.marks.get(mark)
        anchors = table.bases.get(base)
        if entry is None or anchors is None or entry[0] >= len(anchors):
            continue
        base_anchor = anchors[entry[0]]
        if base_anchor is not None:
            return base_anchor[0] - entry[1][0], base_anchor[1] - entry[1][1]
    return None
