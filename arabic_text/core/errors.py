"""Typed errors raised by the pure-Python core."""


class AddonError(Exception):
    """Base error reported to the user at the operator boundary."""


class FontFormatError(AddonError):
    """The font file is damaged or in a format that cannot be patched."""
