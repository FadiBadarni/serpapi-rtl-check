"""Numbers in the JSON that the page text does not show as they are."""

from __future__ import annotations

import re
from decimal import Decimal
from itertools import pairwise

from rtlcheck.candidate import Candidate
from rtlcheck.chars import MARKS, ascii_digits
from rtlcheck.checks.leaves import digit_strings, number_leaves
from rtlcheck.jsonpath import format_path
from rtlcheck.numbers import PageNumber, page_numbers, shorter_forms
from rtlcheck.pagetext import flat

_FACTORS = (10, 100, 1000)
_ONLY_SPACE = re.compile("[\\s" + "".join(MARKS) + "]*")

type Joined = dict[str, tuple[PageNumber, PageNumber]]


def _joined(numbers: list[PageNumber], text: str) -> Joined:
    """Two plain page numbers with only space or marks between them, keyed by their digits run
    together: a hidden second value (Fahrenheit next to Celsius) can end up in one string."""
    out: Joined = {}
    for a, b in pairwise(numbers):
        left, right = ascii_digits(a.text), ascii_digits(b.text)
        if left.isdigit() and right.isdigit() and _ONLY_SPACE.fullmatch(text, a.end, b.start):
            out.setdefault(left + right, (a, b))
    return out


def _side_by_side(pair: tuple[PageNumber, PageNumber], digits: str) -> str:
    a, b = pair
    return f"the page writes {a.text!r} and {b.text!r} side by side, not {digits}"


def _factor(values: frozenset[Decimal], on_page: dict[Decimal, PageNumber]) -> str | None:
    for value in sorted(values):
        if not value:
            continue
        for f in _FACTORS:
            if (hit := on_page.get(value * f)) is not None:
                return f"the page writes {hit.text!r}: the value times {f}"
            if (hit := on_page.get(value / f)) is not None:
                return f"the page writes {hit.text!r}: the value divided by {f}"
    return None


def check_digits(target: str, lang: str, data: object, page_text: str) -> list[Candidate]:
    """A value not on the page is a candidate; the evidence says whether the page has it with
    more digits, times or divided by 10, 100 or 1000, or as two numbers side by side (joined).
    A string that is only digits and a sign is a candidate only when it is joined. A number
    written with a magnitude word counts at its full value here; the words check reads those."""
    text = flat(page_text)
    numbers = page_numbers(text)
    joined = _joined(numbers, text)
    on_page: dict[Decimal, PageNumber] = {}
    fewer: dict[Decimal, PageNumber] = {}
    for number in numbers:
        for reading in number.readings:
            on_page.setdefault(reading, number)
        if number.scale == 1:
            for form in shorter_forms(number):
                fewer.setdefault(form, number)

    found: list[Candidate] = []
    for leaf in number_leaves(data, strings=True):
        if any(v in on_page for v in leaf.values):
            continue
        longer = next((fewer[v] for v in sorted(leaf.values) if v in fewer), None)
        if longer is not None:
            kind, evidence = "fewer_digits", f"the page writes {longer.text!r}"
        elif (factor := _factor(leaf.values, on_page)) is not None:
            kind, evidence = "factor", factor
        elif (run := next((f"{v:f}" for v in leaf.values if f"{v:f}" in joined), None)) is not None:
            kind, evidence = "joined", _side_by_side(joined[run], run)
        else:
            kind, evidence = "not_found", "no number in the page text reads as this value"
        found.append(Candidate(target, lang, "digits", kind, leaf.path, leaf.raw, evidence))
    for steps, value, digits in digit_strings(data):
        if Decimal(digits) not in on_page and digits in joined:
            evidence = _side_by_side(joined[digits], digits)
            found.append(
                Candidate(target, lang, "digits", "joined", format_path(steps), value, evidence)
            )
    return found
