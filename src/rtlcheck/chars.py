"""The characters the checks care about: direction and invisible marks, and non-Latin digits."""

from __future__ import annotations

import re

# Direction and invisible characters that should not be left inside a parsed value.
MARKS: dict[str, str] = {
    "\u200e": "LRM",
    "\u200f": "RLM",
    "\u061c": "ALM",
    "\u202a": "LRE",
    "\u202b": "RLE",
    "\u202c": "PDF",
    "\u202d": "LRO",
    "\u202e": "RLO",
    "\u2066": "LRI",
    "\u2067": "RLI",
    "\u2068": "FSI",
    "\u2069": "PDI",
    "\u200b": "ZWSP",
    "\u200c": "ZWNJ",
    "\u200d": "ZWJ",
    "\ufeff": "BOM",
}
# A no-break space is ordinary inside a value; only a leading or trailing one is flagged.
NBSP = "\u00a0"

_ARABIC_INDIC = {chr(0x0660 + i): str(i) for i in range(10)}
_PERSIAN = {chr(0x06F0 + i): str(i) for i in range(10)}
_EASTERN = _ARABIC_INDIC | _PERSIAN
EASTERN_DIGITS = frozenset(_EASTERN)
# Each character maps to exactly one character, so offsets in the result match the input.
_TO_ASCII = str.maketrans(_EASTERN | {"\u066b": ".", "\u066c": ","})
_MARK_RUN = re.compile("[" + "".join(MARKS) + "]+")
_SPACE = re.compile(r"\s+")


def ascii_digits(text: str) -> str:
    """Arabic-Indic and Persian digits as 0-9; the Arabic decimal and thousands marks as . and ,"""
    return text.translate(_TO_ASCII)


def has_eastern_digits(text: str) -> bool:
    return any(c in EASTERN_DIGITS for c in text)


def strip_marks(text: str) -> str:
    return _MARK_RUN.sub("", text)


def fold(text: str) -> str:
    """The form values and page lines are matched in: no marks, ASCII digits, casefolded."""
    return _SPACE.sub(" ", ascii_digits(strip_marks(text))).strip().casefold()


def escape_marks(text: str) -> str:
    """The text with every mark and no-break space written as \\uXXXX, the rest as it is."""
    return "".join(f"\\u{ord(c):04X}" if c in MARKS or c == NBSP else c for c in text)


def escape_non_ascii(text: str) -> str:
    return text.encode("ascii", "backslashreplace").decode("ascii")
