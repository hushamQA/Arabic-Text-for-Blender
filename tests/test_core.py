"""Pure-Python tests of the shaping, bidi, editing and font-patching core (no Blender needed).

Run: python -m pytest tests   (from the Arabic_Text folder)
"""

import sys
from pathlib import Path

import pytest

ADDON = Path(__file__).resolve().parent.parent / "arabic_text"
sys.path.insert(0, str(ADDON))

from core import fontpatch, sfnt  # noqa: E402
from core.editing import TextBuffer  # noqa: E402
from core.layout import ShapeOptions, insert_cursor, render, visual_to_logical  # noqa: E402
from core.shaper import shape  # noqa: E402

WIN_FONTS = Path("C:/Windows/Fonts")


def shaped(text, **kw):
    return "".join(ch for ch, _ in shape(text, **kw))


def test_joining_forms():
    # ب initial, ي medial, ت final  (بيت)
    assert shaped("بيت") == "\ufe91\ufef4\ufe96"
    # dal never joins the next letter: dar -> all isolated; in bab the alef is final
    assert shaped("دار") == "ﺩﺍﺭ"
    assert shaped("باب") == "ﺑﺎﺏ"


def test_lam_alef_ligature_and_marks_are_transparent():
    assert shaped("لا") == "\ufefb"
    assert shaped("سلا") == "\ufeb3\ufefc"
    assert shaped("لا", ligatures=False) == "\ufedf\ufe8e"
    # a fatha between two letters does not break the joining
    assert shaped("بَب")[0] == "\ufe91"


def test_persian_letters_and_fallback_when_form_missing():
    assert shaped("پی") == "\ufb58\ufbfd"
    # the font lacks the initial form of beh: isolated form is used instead of a missing glyph
    assert shaped("بت", supported=frozenset({0xFE8F, 0xFE96})) == "\ufe8f\ufe96"
    # nothing supported: plain letters, never an undrawable code point
    assert shaped("بت", supported=frozenset()) == "بت"


def test_bidi_numbers_latin_and_mirroring():
    opts = ShapeOptions()
    vis = render("عدد 123", opts).text
    assert vis.startswith("123 ")
    assert render("(ب)", opts).text == "(\ufe8f)"
    vis = render("كلمة Blender هنا", opts).text
    assert "Blender" in vis


def test_multiline_keeps_line_order():
    vis = render("ب\nت", ShapeOptions()).text
    assert vis == "\ufe8f\n\ufe95"


def test_caret_mapping_rtl():
    opts = ShapeOptions()
    # caret at the logical end of an RTL word is at the visual left
    assert render("بيت", opts, caret=3).caret == 0
    assert render("بيت", opts, caret=0).caret == 3
    assert insert_cursor(render("بيت", opts, caret=3), "|").startswith("|")


def test_visual_to_logical_roundtrip():
    for text in ("السلام عليكم", "لا إله", "عدد 42", "سطر\nثاني", "السلامُ عليكمْ", "بِسْمِ اللَّهِ"):
        assert visual_to_logical(render(text, ShapeOptions()).text) == text


def test_digits_conversion():
    assert render("123", ShapeOptions(digits="ARABIC")).text == "١٢٣"


def test_text_buffer_editing_and_undo():
    buf = TextBuffer()
    for ch in "سلام":
        buf.insert(ch)
    buf.insert(" ")
    for ch in "عليكم":
        buf.insert(ch)
    assert buf.text == "سلام عليكم"
    buf.backspace(word=True)
    assert buf.text == "سلام "
    buf.undo()
    assert buf.text == "سلام عليكم"
    buf.undo()
    assert buf.text == "سلام "
    buf.redo()
    assert buf.text == "سلام عليكم"
    buf.home()
    assert buf.caret == 0
    buf.insert("a\r\nb")
    assert buf.text.startswith("a\nb")


def test_cmap_roundtrip_formats():
    mapping = {c: c - 0x20 for c in range(0x20, 0x7F)}
    mapping.update({0xFE91: 300, 0xFE92: 302, 0x1F600: 400})
    blob = sfnt.build_cmap(mapping)
    font = sfnt.SfntFont(b"\x00\x01\x00\x00", {"cmap": blob})
    assert sfnt.read_cmap(font) == {c: g for c, g in mapping.items() if g}


@pytest.mark.skipif(not (WIN_FONTS / "ReemKufi.ttf").exists(), reason="font not installed")
@pytest.mark.parametrize("name", ["ReemKufi.ttf", "aldhabi.ttf", "simpo.ttf", "arial.ttf"])
def test_patch_any_font(name):
    data = (WIN_FONTS / name).read_bytes()
    before = fontpatch.analyze_bytes(data)
    result = fontpatch.patch_font(data)
    after = fontpatch.analyze_bytes(result.data)
    assert after.has_arabic
    # every letter form now has a glyph, except lam-alef ligatures the font does not define
    assert all(0xFEF5 <= cp <= 0xFEFC for cp in after.missing)
    assert len(after.present) >= len(before.present)
    # the original character map is untouched, except marks moved to fixed copies
    old = sfnt.read_cmap(sfnt.read_font(data))
    new = sfnt.read_cmap(sfnt.read_font(result.data))
    assert all(new[c] == g for c, g in old.items() if c not in before.misplaced_marks)


def test_caret_never_splits_a_letter_from_its_mark():
    for caret in range(4):
        out = insert_cursor(render("بَت", ShapeOptions(), caret=caret), "|")
        assert "|\u064e" not in out
        assert out.count("|") == 1


@pytest.mark.skipif(not (WIN_FONTS / "simpo.ttf").exists(), reason="font not installed")
@pytest.mark.parametrize("name", ["simpo.ttf", "majalla.ttf", "ReemKufi.ttf", "arial.ttf"])
def test_marks_get_zero_width_and_fix_is_stable(name):
    data = (WIN_FONTS / name).read_bytes()
    result = fontpatch.patch_font(data)
    font = sfnt.read_font(result.data)
    cmap = sfnt.read_cmap(font)
    for cp in (0x064E, 0x0650, 0x0651, 0x0652):
        assert fontpatch.marks.advance_of(font, cmap[cp]) == 0
    # a fixed copy needs no further fixing
    assert not fontpatch.analyze_bytes(result.data).misplaced_marks


@pytest.mark.skipif(not (WIN_FONTS / "majalla.ttf").exists(), reason="font not installed")
def test_baseline_marks_are_lifted_above_letters():
    data = (WIN_FONTS / "majalla.ttf").read_bytes()
    before = fontpatch.analyze_bytes(data)
    assert 0x064E in before.misplaced_marks
    font = sfnt.read_font(fontpatch.patch_font(data).data)
    table = fontpatch.glyf.GlyphTable.from_font(font)
    fatha = table.bbox(sfnt.read_cmap(font)[0x064E])
    assert fatha[1] > 0  # drawn above the baseline, no longer under the letter
