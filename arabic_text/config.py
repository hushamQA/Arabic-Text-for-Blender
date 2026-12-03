"""Fixed constants and identifiers of the extension (no bpy)."""

from typing import Final

PREFIX: Final = "arabic_text"

# Operator identifiers: the only place these strings are written.
OP_TYPING: Final = f"{PREFIX}.typing"
OP_ADD: Final = f"{PREFIX}.add_text"
OP_CONVERT: Final = f"{PREFIX}.convert"
OP_FIX_FONT: Final = f"{PREFIX}.fix_font"
OP_PACK_FONTS: Final = f"{PREFIX}.pack_fonts"
OP_SWITCH: Final = f"{PREFIX}.switch_language"

# Fixed font copies live in the extension's user folder, never inside the package.
FONT_CACHE_DIRNAME: Final = "fonts"
PATCH_VERSION: Final = 2  # bump when fixed copies change: old ones are rebuilt
PATCHED_SUFFIX: Final = " (Arabic)"
FONT_REPORT_CACHE_SIZE: Final = 64

# Blender's placeholder body for a freshly added text object.
DEFAULT_BODY: Final = "Text"
NEW_OBJECT_NAME: Final = "Arabic Text"

DEFAULT_CURSOR: Final = "|"
MODAL_TIMER_SECONDS: Final = 0.5
FONT_CHECK_DELAY: Final = 0.05

# Keymap: Ctrl+F1 in the 3D viewport.
KEYMAP_NAME: Final = "3D View"
KEYMAP_SPACE: Final = "VIEW_3D"
KEYMAP_KEY: Final = "F1"

# Viewport badge (pixels at UI scale 1.0, RGBA colors).
OVERLAY_FONT_SIZE: Final = 13
OVERLAY_MARGIN: Final = 18
OVERLAY_PAD_X: Final = 12
OVERLAY_PAD_Y: Final = 7
OVERLAY_BG: Final = (0.06, 0.06, 0.06, 0.78)
OVERLAY_DOT: Final = (0.25, 0.85, 0.35, 1.0)
OVERLAY_TEXT: Final = (1.0, 1.0, 1.0, 0.95)
OVERLAY_HINT: Final = (0.75, 0.75, 0.75, 0.9)

PREVIEW_MAX_LINES: Final = 4
PREVIEW_MAX_CHARS: Final = 48

SIDEBAR_CATEGORY: Final = "Arabic"

DIRECTION_ITEMS: Final = (
    ("RTL", "Right to Left", "Paragraphs are Arabic (right to left)"),
    ("AUTO", "Auto", "Direction of each line follows its first strong letter"),
    ("LTR", "Left to Right", "Paragraphs are left to right with embedded Arabic"),
)

DIGIT_ITEMS: Final = (
    ("KEEP", "As Typed", "Show digits exactly as typed"),
    ("ARABIC", "Arabic-Indic", "Show digits as ٠١٢٣٤٥٦٧٨٩"),
    ("PERSIAN", "Persian", "Show digits as ۰۱۲۳۴۵۶۷۸۹"),
    ("WESTERN", "Western", "Show digits as 0123456789"),
)

FONT_STATUS_ITEMS: Final = (
    ("UNKNOWN", "Not Checked", "The font has not been checked yet"),
    ("NATIVE", "Native", "The font already contains every Arabic form it needs"),
    ("PATCHED", "Fixed Copy", "A fixed copy of the font with Arabic forms is in use"),
    ("FALLBACK", "Fallback", "The font had no Arabic letters, a system Arabic font is in use"),
    ("PARTIAL", "Partial", "Some Arabic forms are missing; letters may not connect"),
    ("ERROR", "Error", "No usable Arabic font was found"),
)
