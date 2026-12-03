"""Unicode Bidirectional Algorithm for one line (rules P2-P3, W1-W7, N1-N2, I1-I2, L1-L2, L4).

Explicit embeddings and isolates are treated as boundary neutrals; that is enough for typed
text and keeps the implementation small and predictable.
"""

import unicodedata
from collections.abc import Sequence
from typing import Final

_EXPLICIT: Final = frozenset(("LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"))
_NEUTRAL: Final = frozenset(("B", "S", "WS", "ON", "BN"))
_TRAILING: Final = frozenset(("WS", "S", "B", "BN", "LRI", "RLI", "FSI", "PDI"))

_MIRROR_PAIRS: Final = (
    "()",
    "[]",
    "{}",
    "<>",
    "«»",
    "‹›",
    "⁅⁆",
    "⁽⁾",
    "₍₎",
    "≤≥",
    "≦≧",
    "≪≫",
    "⊂⊃",
    "⊆⊇",
    "⌈⌉",
    "⌊⌋",
    "〈〉",
    "《》",
    "「」",
    "『』",
    "【】",
    "〔〕",
    "〖〗",
    "〘〙",
    "〚〛",
    "﴾﴿",
    "⟨⟩",
    "⟦⟧",
    "⦃⦄",
    "⦅⦆",
    "∈∋",
    "∉∌",
    "⊏⊐",
    "⊑⊒",
    "⊢⊣",
    "⋖⋗",
)
MIRROR: Final = {a: b for a, b in _MIRROR_PAIRS} | {b: a for a, b in _MIRROR_PAIRS}


def bidi_class(ch: str) -> str:
    cls = unicodedata.bidirectional(ch) or "L"
    return "BN" if cls in _EXPLICIT else cls


def paragraph_level(text: str, direction: str) -> int:
    """0 for left-to-right, 1 for right-to-left; AUTO uses the first strong letter."""
    if direction == "LTR":
        return 0
    if direction == "RTL":
        return 1
    for ch in text:
        cls = bidi_class(ch)
        if cls == "L":
            return 0
        if cls in ("R", "AL"):
            return 1
    return 1


def _weak_types(types: list[str], sos: str) -> None:
    """Rules W1-W7 (weak types), in place."""
    _nonspacing_and_arabic(types, sos)
    _separators_and_terminators(types)
    last = sos
    for i, t in enumerate(types):  # W7
        if t in ("L", "R"):
            last = t
        elif t == "EN" and last == "L":
            types[i] = "L"


def _nonspacing_and_arabic(types: list[str], sos: str) -> None:
    """W1-W3."""
    prev = sos
    for i, t in enumerate(types):  # W1
        if t == "NSM":
            types[i] = prev
        elif t != "BN":
            prev = t
    last = sos
    for i, t in enumerate(types):  # W2, W3
        if t in ("L", "R", "AL"):
            last = t
        if t == "EN" and last == "AL":
            types[i] = "AN"
    for i, t in enumerate(types):
        if t == "AL":
            types[i] = "R"


def _separators_and_terminators(types: list[str]) -> None:
    """W4-W6."""
    for i in range(1, len(types) - 1):  # W4
        a, t, b = types[i - 1], types[i], types[i + 1]
        if (t == "ES" and a == b == "EN") or (t == "CS" and a == b and a in ("EN", "AN")):
            types[i] = a
    _european_terminators(types)  # W5
    for i, t in enumerate(types):  # W6
        if t in ("ES", "ET", "CS"):
            types[i] = "ON"


def _european_terminators(types: list[str]) -> None:
    i, count = 0, len(types)
    while i < count:
        if types[i] != "ET":
            i += 1
            continue
        j = i
        while j < count and types[j] in ("ET", "BN"):
            j += 1
        if (i > 0 and types[i - 1] == "EN") or (j < count and types[j] == "EN"):
            for k in range(i, j):
                types[k] = "EN"
        i = j


def _strong(t: str) -> str:
    return "L" if t == "L" else "R"


def _neutral_types(types: list[str], sos: str, eos: str, embedding: str) -> None:
    i, count = 0, len(types)
    while i < count:
        if types[i] not in _NEUTRAL:
            i += 1
            continue
        j = i
        while j < count and types[j] in _NEUTRAL:
            j += 1
        before = sos if i == 0 else _strong(types[i - 1])
        after = eos if j == count else _strong(types[j])
        resolved = before if before == after else embedding
        for k in range(i, j):
            types[k] = resolved
        i = j


def resolve_levels(chars: Sequence[str], base_level: int) -> list[int]:
    """Embedding level of every character of one line."""
    original = [bidi_class(ch) for ch in chars]
    types = list(original)
    sos = eos = "R" if base_level % 2 else "L"
    _weak_types(types, sos)
    _neutral_types(types, sos, eos, sos)
    levels = []
    for t in types:  # I1, I2
        if base_level % 2 == 0:
            levels.append(base_level + (1 if t == "R" else 2 if t in ("AN", "EN") else 0))
        else:
            levels.append(base_level + (1 if t in ("L", "EN", "AN") else 0))
    for i in range(len(original) - 1, -1, -1):  # L1: trailing whitespace
        if original[i] not in _TRAILING:
            break
        levels[i] = base_level
    for i, t in enumerate(original):  # L1: segment separators and the whitespace before them
        if t in ("S", "B"):
            levels[i] = base_level
            k = i - 1
            while k >= 0 and original[k] in _TRAILING:
                levels[k] = base_level
                k -= 1
    return levels


def visual_order(levels: Sequence[int]) -> list[int]:
    """L2: logical indices in visual (left-to-right) order."""
    order = list(range(len(levels)))
    if not levels:
        return order
    odd = [lv for lv in levels if lv % 2]
    if not odd:
        return order
    current = list(levels)
    for level in range(max(levels), min(odd) - 1, -1):
        i = 0
        while i < len(order):
            if current[i] < level:
                i += 1
                continue
            j = i
            while j < len(order) and current[j] >= level:
                j += 1
            order[i:j] = order[i:j][::-1]
            current[i:j] = current[i:j][::-1]
            i = j
    return order
