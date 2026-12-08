"""Relative dates left as text where the English twin parsed a date."""

from __future__ import annotations

import re

from rtlcheck.candidate import Candidate
from rtlcheck.chars import ascii_digits, strip_marks
from rtlcheck.jsonpath import SERPAPI_BLOCKS, Steps, format_path, lookup, walk_result

_RELATIVE = re.compile(
    r"(?:قبل|منذ) \S+(?: \S+){0,2}|أمس|الأمس"  # قبل 3 أيام, منذ ساعتين, أمس
    r"|לפני \S+(?: \S+){0,2}|אתמול"  # לפני 3 ימים, לפני שעה, אתמול
)
_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
# A date the parser produced: ISO, "Dec 5, 2026" or "5 Dec 2026". "3 days ago" is the page's
# own wording, not a parsed date, so it does not count.
_PARSED_DATE = re.compile(
    rf"\b\d{{4}}-\d{{2}}-\d{{2}}"
    rf"|\b(?:{_MONTHS})[a-z]*\.? \d{{1,2}}(?:, \d{{4}})?\b"
    rf"|\b\d{{1,2}} (?:{_MONTHS})[a-z]*\.?(?: \d{{4}})?\b",
    re.IGNORECASE,
)
_SPACE = re.compile(r"\s+")


def relative_date(value: str) -> bool:
    plain = _SPACE.sub(" ", ascii_digits(strip_marks(value))).strip()
    return _RELATIVE.fullmatch(plain) is not None


def _holder(data: object, steps: Steps) -> Steps | None:
    """The path of the nearest object that holds the value."""
    for end in range(len(steps) - 1, -1, -1):
        present, value = lookup(data, steps[:end])
        if present and isinstance(value, dict):
            return steps[:end]
    return None


def _lost_extensions(en: object, rtl: object, steps: Steps) -> str | None:
    holder = _holder(rtl, steps)
    if holder is None:
        return None
    _, en_obj = lookup(en, holder)
    _, rtl_obj = lookup(rtl, holder)
    en_ext = en_obj.get("detected_extensions") if isinstance(en_obj, dict) else None
    rtl_ext = rtl_obj.get("detected_extensions") if isinstance(rtl_obj, dict) else None
    if not isinstance(en_ext, dict) or not en_ext:
        return None
    lost = sorted(set(en_ext) - set(rtl_ext if isinstance(rtl_ext, dict) else {}))
    if not lost:
        return None
    where = format_path((*holder, "detected_extensions"))
    shown = ", ".join(f"{k}={en_ext[k]!r}" for k in lost)
    return f"en has {where} with {shown}; this result has not"


def check_dates(target: str, lang: str, en: object, rtl: object) -> list[Candidate]:
    found: list[Candidate] = []
    for steps, value in walk_result(rtl, SERPAPI_BLOCKS):
        if not isinstance(value, str) or not relative_date(value):
            continue
        present, en_value = lookup(en, steps)
        if present and isinstance(en_value, str) and _PARSED_DATE.search(en_value):
            kind, evidence = "parsed_in_en", f"en has the date {en_value!r} at this path"
        elif (lost := _lost_extensions(en, rtl, steps)) is not None:
            kind, evidence = "detected_in_en", lost
        else:
            continue
        found.append(Candidate(target, lang, "dates", kind, format_path(steps), value, evidence))
    return found
