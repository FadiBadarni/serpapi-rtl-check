"""Numbers in the JSON that the page text does not show as they are."""

from __future__ import annotations

from decimal import Decimal

from rtlcheck.candidate import Candidate
from rtlcheck.checks.leaves import number_leaves
from rtlcheck.numbers import PageNumber, page_numbers, shorter_forms
from rtlcheck.pagetext import flat

_FACTORS = (10, 100, 1000)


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
    more digits, or times or divided by 10, 100 or 1000. A number written with a magnitude word
    counts at its full value here; the words check looks at those."""
    on_page: dict[Decimal, PageNumber] = {}
    fewer: dict[Decimal, PageNumber] = {}
    for number in page_numbers(flat(page_text)):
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
        else:
            kind, evidence = "not_found", "no number in the page text reads as this value"
        found.append(Candidate(target, lang, "digits", kind, leaf.path, leaf.raw, evidence))
    return found
