"""Strings that are only a number in Arabic-Indic or Persian digits, where English parsed one."""

from __future__ import annotations

import re

from rtlcheck.candidate import Candidate
from rtlcheck.chars import ascii_digits, has_eastern_digits, strip_marks
from rtlcheck.checks.twin import Shape
from rtlcheck.jsonpath import SERPAPI_BLOCKS, blind, format_path, kind, lookup, walk_result

# A currency or unit: up to two short runs with no digit, like "ر.س", "°C" or "درجة مئوية".
_UNIT = r"[^\s0-9]{1,8}(?: [^\s0-9]{1,8})?"
_NUMBER = r"[0-9]+(?:[.,' ][0-9]+)*"
_NUMBER_ONLY = re.compile(rf"(?:{_UNIT} ?)?{_NUMBER}(?: ?{_UNIT})?")
_SPACE = re.compile(r"\s+")


def number_only(value: str) -> bool:
    if not has_eastern_digits(value):
        return False
    plain = _SPACE.sub(" ", ascii_digits(strip_marks(value))).strip()
    return _NUMBER_ONLY.fullmatch(plain) is not None


def check_numerals(target: str, lang: str, en: object, rtl: object) -> list[Candidate]:
    en_shape = Shape.of(en)
    found: list[Candidate] = []
    for steps, value in walk_result(rtl, SERPAPI_BLOCKS):
        if not isinstance(value, str) or not number_only(value):
            continue
        present, en_value = lookup(en, steps)
        if present and kind(en_value) == "number":
            evidence = f"en has the number {en_value!r} at this path"
        elif "number" in en_shape.kinds.get(blind(steps), set()):
            evidence = f"en has numbers at {format_path(blind(steps))}"
        else:
            continue
        path = format_path(steps)
        found.append(Candidate(target, lang, "numerals", "string_number", path, value, evidence))
    return found
