"""Arabic-script tables derived from the Unicode database at first use.

Every letter that has presentation forms (Arabic, Persian, Urdu, Kurdish, Pashto, Sindhi, ...)
is covered automatically, instead of a hand-written list of 40 letters.
"""

import unicodedata
from functools import cache, lru_cache
from typing import Final, NamedTuple

ISOL: Final = 0
FINA: Final = 1
INIT: Final = 2
MEDI: Final = 3

_FORM_TAGS: Final = {"<isolated>": ISOL, "<final>": FINA, "<initial>": INIT, "<medial>": MEDI}
PRESENTATION_RANGES: Final = ((0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
_LAM_ALEF_FIRST: Final = 0xFEF5
_LAM_ALEF_LAST: Final = 0xFEFC

LAM: Final = "ل"
TATWEEL: Final = "ـ"
ZWJ: Final = "‍"
ZWNJ: Final = "‌"

# Joining types (Unicode ArabicShaping): T transparent, U none, R right, D dual, C causing.
JT_T: Final = "T"
JT_U: Final = "U"
JT_R: Final = "R"
JT_D: Final = "D"
JT_C: Final = "C"

# Invisible format characters that steer bidi/joining but must not reach the font.
INVISIBLE: Final = frozenset(
    chr(cp)
    for cp in (
        0x200B,
        0x200C,
        0x200D,
        0x200E,
        0x200F,
        0x061C,
        0x202A,
        0x202B,
        0x202C,
        0x202D,
        0x202E,
        0x2066,
        0x2067,
        0x2068,
        0x2069,
        0xFEFF,
    )
)


class ArabicTables(NamedTuple):
    forms: dict[str, tuple[int | None, int | None, int | None, int | None]]
    lam_alef: dict[str, tuple[int | None, int | None]]
    form_base: dict[int, tuple[str, int]]
    lig_base: dict[int, tuple[str, int]]


def _iter_presentation() -> list[tuple[int, int, str]]:
    found = []
    for start, end in PRESENTATION_RANGES:
        for cp in range(start, end + 1):
            parts = unicodedata.decomposition(chr(cp)).split()
            if len(parts) < 2 or parts[0] not in _FORM_TAGS:
                continue
            text = "".join(chr(int(code, 16)) for code in parts[1:])
            found.append((cp, _FORM_TAGS[parts[0]], text))
    return found


@cache
def tables() -> ArabicTables:
    """Presentation-form tables built once from unicodedata."""
    forms: dict[str, list[int | None]] = {}
    lam_alef: dict[str, list[int | None]] = {}
    form_base: dict[int, tuple[str, int]] = {}
    lig_base: dict[int, tuple[str, int]] = {}
    for cp, form, text in _iter_presentation():
        if len(text) == 1 and unicodedata.category(text) == "Lo":
            slots = forms.setdefault(text, [None] * 4)
            if slots[form] is None:
                slots[form] = cp
                form_base[cp] = (text, form)
        elif _LAM_ALEF_FIRST <= cp <= _LAM_ALEF_LAST and len(text) == 2 and text[0] == LAM:
            slots = lam_alef.setdefault(text[1], [None, None])
            if slots[form] is None:
                slots[form] = cp
                lig_base[cp] = (text[1], form)
    return ArabicTables(
        {k: tuple(v) for k, v in forms.items()},
        {k: tuple(v) for k, v in lam_alef.items()},
        form_base,
        lig_base,
    )


@lru_cache(maxsize=4096)
def joining_type(ch: str) -> str:
    """Joining type of one character, as used by the shaper."""
    if ch in (TATWEEL, ZWJ):
        return JT_C
    slots = tables().forms.get(ch)
    if slots is not None:
        if slots[INIT] is not None or slots[MEDI] is not None:
            return JT_D
        return JT_R if slots[FINA] is not None else JT_U
    transparent = ch != ZWNJ and unicodedata.category(ch) in ("Mn", "Me", "Cf")
    return JT_T if transparent else JT_U


def is_mark(ch: str) -> bool:
    """True for combining marks (harakat, shadda, small high letters)."""
    return unicodedata.category(ch) in ("Mn", "Me")


def is_presentation_form(ch: str) -> bool:
    cp = ord(ch)
    return any(start <= cp <= end for start, end in PRESENTATION_RANGES)
