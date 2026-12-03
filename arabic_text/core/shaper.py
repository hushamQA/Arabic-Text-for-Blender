"""Contextual Arabic shaping: logical text -> presentation forms (still in logical order)."""

from collections.abc import Sequence

from .arabic_data import (
    FINA,
    INIT,
    ISOL,
    JT_C,
    JT_D,
    JT_R,
    JT_T,
    LAM,
    MEDI,
    joining_type,
    tables,
)

# One output glyph and the logical index of the character it came from.
Shaped = list[tuple[str, int]]


def _neighbours(types: Sequence[str]) -> tuple[list[int], list[int]]:
    """Index of the previous and next non-transparent character (-1 when none)."""
    count = len(types)
    prev_idx, next_idx = [-1] * count, [-1] * count
    last = -1
    for i, t in enumerate(types):
        prev_idx[i] = last
        if t != JT_T:
            last = i
    last = -1
    for i in range(count - 1, -1, -1):
        next_idx[i] = last
        if types[i] != JT_T:
            last = i
    return prev_idx, next_idx


def _available(cp: int | None, supported: frozenset[int] | None) -> bool:
    return cp is not None and (supported is None or cp in supported)


def _pick_form(ch: str, form: int, supported: frozenset[int] | None) -> str:
    """Wanted form, else the isolated form, else the plain letter (never a missing glyph)."""
    slots = tables().forms.get(ch)
    if slots is None:
        return ch
    for candidate in (form, ISOL):
        cp = slots[candidate]
        if _available(cp, supported):
            return chr(cp)
    return ch


def _form_of(joins_prev: bool, joins_next: bool) -> int:
    if joins_prev and joins_next:
        return MEDI
    if joins_prev:
        return FINA
    if joins_next:
        return INIT
    return ISOL


def shape(text: str, supported: frozenset[int] | None = None, ligatures: bool = True) -> Shaped:
    """Replace every Arabic letter by its contextual form; Lam+Alef become one ligature."""
    types = [joining_type(ch) for ch in text]
    prev_idx, next_idx = _neighbours(types)
    lam_alef = tables().lam_alef
    out: Shaped = []
    consumed: set[int] = set()
    for i, ch in enumerate(text):
        if i in consumed:
            continue
        kind = types[i]
        if kind not in (JT_R, JT_D):
            out.append((ch, i))
            continue
        p, q = prev_idx[i], next_idx[i]
        joins_prev = p >= 0 and types[p] in (JT_D, JT_C)
        joins_next = kind == JT_D and q >= 0 and types[q] in (JT_R, JT_D, JT_C)
        if ligatures and ch == LAM and q >= 0 and text[q] in lam_alef:
            lig = lam_alef[text[q]][FINA if joins_prev else ISOL]
            if _available(lig, supported):
                out.append((chr(lig), i))
                consumed.add(q)
                continue
        out.append((_pick_form(ch, _form_of(joins_prev, joins_next), supported), i))
    return out
