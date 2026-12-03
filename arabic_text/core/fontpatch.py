"""Make any Arabic font usable by Blender: add the presentation forms it lacks to its cmap.

Blender draws characters, not OpenType substitutions. Many modern fonts keep their initial,
medial and final shapes only behind GSUB features, so the presentation-form code points used by
the shaper do not exist in them. The patch maps every missing code point to the glyph chosen by
the font's own `init/medi/fina/isol` (+`ccmp`) and `rlig/liga` lookups. Fonts that draw a letter
as a dotless skeleton plus separate dots get composite glyphs placed with their GPOS anchors.
Marks (harakat) that Blender would draw badly are given zero width and the height the font's
own anchors ask for (see `marks`).
"""

import struct
from dataclasses import dataclass
from typing import Final

from . import glyf, marks, otl, sfnt
from .arabic_data import FINA, INIT, ISOL, LAM, MEDI, tables
from .errors import FontFormatError

_FORM_FEATURES: Final = {ISOL: "isol", FINA: "fina", INIT: "init", MEDI: "medi"}
_LIGATURE_FEATURES: Final = ("rlig", "liga", "ccmp", "calt")
_MAX_GLYPHS: Final = 0xFFFE
_REQUIRED_LETTERS: Final = "ابل"


@dataclass(frozen=True, slots=True)
class FontReport:
    """Arabic coverage of a font: letters present, presentation forms present/missing."""

    has_arabic: bool
    present: frozenset[int]
    missing: frozenset[int]
    misplaced_marks: frozenset[int] = frozenset()

    @property
    def needs_fix(self) -> bool:
        return bool(self.missing or self.misplaced_marks)


@dataclass(frozen=True, slots=True)
class PatchResult:
    data: bytes
    added: int
    composites: int
    fallbacks: int
    marks: int = 0


Gsub = dict[str, list[otl.SubstLookup]]


def _reference_glyphs(cmap: dict[int, int], gsub: Gsub) -> list[int]:
    """Glyphs of the letters marks usually sit on, as the font's own rules shape them."""
    forms = tables().forms
    glyphs = []
    for letter in marks.REFERENCE_LETTERS:
        base = cmap.get(ord(letter))
        if base is None:
            continue
        glyphs.append(base)
        slots = forms.get(letter, (None,) * 4)
        for form in (INIT, MEDI):
            if slots[form] in cmap:
                glyphs.append(cmap[slots[form]])
            glyphs.extend(seq[0] for seq in form_candidates(base, form, gsub) if seq)
    return list(dict.fromkeys(glyphs))


def _mark_fixes(font: sfnt.SfntFont, cmap: dict[int, int], gsub: Gsub) -> dict:
    try:
        return marks.find_fixes(font, cmap, _reference_glyphs(cmap, gsub))
    except (FontFormatError, struct.error):
        return {}  # damaged GPOS/hmtx: keep the font's own drawing


def analyze_bytes(data: bytes) -> FontReport:
    """Check of a font's Arabic coverage (cmap) and of how its marks would be drawn."""
    font = sfnt.read_font(data)
    cmap = sfnt.read_cmap(font)
    t = tables()
    present, missing = set(), set()
    for cp, (base, _) in t.form_base.items():
        if ord(base) in cmap:
            (present if cp in cmap else missing).add(cp)
    for cp, (alef, _) in t.lig_base.items():
        if ord(alef) in cmap and ord(LAM) in cmap:
            (present if cp in cmap else missing).add(cp)
    has_arabic = all(ord(ch) in cmap for ch in _REQUIRED_LETTERS)
    misplaced: frozenset[int] = frozenset()
    if has_arabic:
        try:
            gsub = otl.read_gsub(font)
        except FontFormatError:
            gsub = {}
        misplaced = frozenset(_mark_fixes(font, cmap, gsub))
    return FontReport(has_arabic, frozenset(present), frozenset(missing), misplaced)


def _apply(glyphs: otl.Sequence, lookups: list[otl.SubstLookup]) -> otl.Sequence:
    for lookup in lookups:
        glyphs = lookup.apply(glyphs)
    return glyphs


def form_candidates(base_glyph: int, form: int, gsub: Gsub) -> list[otl.Sequence]:
    """Glyph sequences for a letter in a joining form, most faithful first.

    A shaping engine applies `ccmp` before the joining features, so that result comes first;
    the plain substitution of the base glyph is kept as a fallback for fonts whose `ccmp`
    output cannot be turned into one glyph (CFF outlines without anchors).
    """
    lookups = gsub.get(_FORM_FEATURES[form], [])
    direct = _apply((base_glyph,), lookups)
    decomposed = _apply((base_glyph,), gsub.get("ccmp", []))
    candidates = []
    if decomposed != (base_glyph,):
        shaped = _apply(decomposed, lookups)
        if shaped != decomposed or form == ISOL:
            candidates.append(shaped)
    if direct != (base_glyph,) or not candidates:
        candidates.append(direct)
    return list(dict.fromkeys(candidates))


def _find_ligature(first: int, second: int, gsub: Gsub) -> int | None:
    for tag in _LIGATURE_FEATURES:
        for lookup in gsub.get(tag, ()):
            for comps, lig in lookup.ligature.get(first, ()):
                if comps == (second,):
                    return lig
    return None


def _lam_alef_glyph(alef: str, form: int, cmap: dict[int, int], gsub: Gsub) -> int | None:
    lam_g, alef_g = cmap.get(ord(LAM)), cmap.get(ord(alef))
    if lam_g is None or alef_g is None:
        return None
    lam_forms = [*form_candidates(lam_g, INIT if form == ISOL else MEDI, gsub), (lam_g,)]
    alef_forms = [*form_candidates(alef_g, FINA, gsub), (alef_g,)]
    firsts = [g[0] for g in lam_forms if len(g) == 1]
    seconds = [g[0] for g in alef_forms if len(g) == 1]
    for first in dict.fromkeys(firsts):
        for second in dict.fromkeys(seconds):
            lig = _find_ligature(first, second, gsub)
            if lig is not None:
                return lig
    return None


class _Composer:
    """Turns multi-glyph sequences into single composite glyphs when the font allows it."""

    def __init__(self, font: sfnt.SfntFont) -> None:
        self.enabled = glyf.can_add_glyphs(font)
        self.table = glyf.GlyphTable.from_font(font) if self.enabled else None
        self.marks = otl.read_mark_attachment(font) if self.enabled else []

    def first_glyph(self, candidates: list[otl.Sequence]) -> int | None:
        for seq in candidates:
            glyph = self.glyph_for(seq)
            if glyph is not None:
                return glyph
        return None

    def glyph_for(self, seq: otl.Sequence) -> int | None:
        if len(seq) == 1:
            return seq[0]
        if self.table is None or len(self.table.glyphs) >= _MAX_GLYPHS:
            return None
        base = seq[0]
        parts = [(base, 0, 0)]
        for mark in seq[1:]:
            offset = otl.mark_offset(self.marks, base, mark)
            if offset is None:
                return None
            parts.append((mark, offset[0], offset[1]))
        return self.table.add_composite(tuple(parts))


def _letter_forms(cmap: dict[int, int], gsub: Gsub, composer: _Composer) -> tuple[dict, int]:
    added: dict[int, int] = {}
    fallbacks = 0
    for base, slots in tables().forms.items():
        base_glyph = cmap.get(ord(base))
        if base_glyph is None:
            continue
        for form, cp in enumerate(slots):
            if cp is None or cp in cmap:
                continue
            glyph = composer.first_glyph(form_candidates(base_glyph, form, gsub))
            if glyph is None:
                glyph, fallbacks = base_glyph, fallbacks + 1
            added[cp] = glyph
    return added, fallbacks


def _fix_marks(font: sfnt.SfntFont, cmap: dict, gsub: Gsub, composer: _Composer) -> dict:
    """Zero-width marks at the font's own height: new glyphs (TrueType) or hmtx (CFF)."""
    remapped = {}
    for cp, fix in _mark_fixes(font, cmap, gsub).items():
        if composer.table is not None and len(composer.table.glyphs) < _MAX_GLYPHS:
            remapped[cp] = composer.table.add_composite(((fix.glyph, 0, fix.dy),), advance=0)
        elif fix.advance and marks.zero_advance(font, fix.glyph):
            remapped[cp] = fix.glyph
    return remapped


def _patch_mapping(font: sfnt.SfntFont, cmap: dict[int, int]) -> tuple[dict, dict, int, int]:
    gsub = otl.read_gsub(font)
    composer = _Composer(font)
    added, fallbacks = _letter_forms(cmap, gsub, composer)
    for cp, (alef, form) in tables().lig_base.items():
        if cp not in cmap:
            lig = _lam_alef_glyph(alef, form, cmap, gsub)
            if lig is not None:
                added[cp] = lig
    fixed_marks = _fix_marks(font, cmap, gsub, composer)
    composites = 0
    if composer.table is not None:
        composites = len(composer.table.added)
        composer.table.write_into(font)
    return added, fixed_marks, composites, fallbacks


def _update_os2(font: sfnt.SfntFont, mapping: dict[int, int]) -> None:
    os2 = font.tables.get("OS/2")
    bmp = [c for c in mapping if c <= 0xFFFF]
    if os2 and len(os2) >= 68 and bmp:
        blob = bytearray(os2)
        blob[64:68] = min(bmp).to_bytes(2, "big") + max(bmp).to_bytes(2, "big")
        font.tables["OS/2"] = bytes(blob)


def patch_font(data: bytes) -> PatchResult:
    """Return a fixed copy of the font (unchanged bytes when nothing is missing)."""
    font = sfnt.read_font(data)
    cmap = sfnt.read_cmap(font)
    if not cmap:
        raise FontFormatError("The font has no Unicode character map")
    variations = sfnt.variation_subtable(font)
    added, fixed_marks, composites, fallbacks = _patch_mapping(font, cmap)
    if not added and not fixed_marks:
        return PatchResult(data, 0, 0, 0)
    mapping = {**cmap, **added, **fixed_marks}
    font.tables["cmap"] = sfnt.build_cmap(mapping, variations)
    _update_os2(font, mapping)
    data = sfnt.write_font(font)
    return PatchResult(data, len(added), composites, fallbacks, len(fixed_marks))
