"""The numbers in a result that a page should show: numeric values, and a few numeric strings."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

from rtlcheck.chars import ascii_digits, strip_marks
from rtlcheck.jsonpath import PAGINATION_BLOCKS, SERPAPI_BLOCKS, Steps, format_path, walk_result
from rtlcheck.numbers import as_decimal, page_numbers

# Keys whose numbers are SerpApi's own counting or coordinates, not something the page shows.
SKIP_KEYS = frozenset(
    {
        "position",
        "block_position",
        "rank",
        "index",
        "page",
        "start",
        "id",
        "latitude",
        "longitude",
        "lat",
        "lng",
        "zoom",
        "angle",
        "unix_time",
        "position_on_page",
        "reference_indexes",
        "total_results",
        "time_taken_displayed",
    }
)
# Blocks whose numbers are data behind a drawing, not text on the page.
SKIP_BLOCKS = frozenset({"chart"})
# Keys that hold a number written as a string, like "₪12.90" or "4.5".
STRING_NUMBER_KEYS = frozenset({"price", "rating", "reviews"})
# A string that is only digits, maybe signed, with a unit or currency sign: "2781°", "27 °C".
_DIGIT_STRING = re.compile(
    r"(?:[^\w\s]{1,2} ?)?[-\N{MINUS SIGN}]?(?P<digits>[0-9]{2,}) ?(?:[^\w\s]{1,2}[CF]?)?"
)
_SPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class NumberLeaf:
    steps: Steps
    values: frozenset[Decimal]  # one for a JSON number; every reading for a numeric string
    raw: object

    @property
    def path(self) -> str:
        return format_path(self.steps)


def _key(steps: Steps) -> str:
    """The key a value sits under; for a list item, the list's key."""
    for step in reversed(steps):
        if isinstance(step, str):
            return step
    return ""


def _kept(data: object) -> Iterator[tuple[Steps, str, object]]:
    """(path, key, value) for every value the digits checks read."""
    for steps, value in walk_result(data, SERPAPI_BLOCKS | PAGINATION_BLOCKS):
        key = _key(steps)
        if key in SKIP_KEYS or key.endswith("_id") or SKIP_BLOCKS.intersection(map(str, steps)):
            continue
        yield steps, key, value


def digit_strings(data: object) -> Iterator[tuple[Steps, str, str]]:
    """(path, value, its digits) for strings that are only a number with a sign around it,
    outside the keys number_leaves reads as numbers."""
    for steps, key, value in _kept(data):
        if not isinstance(value, str) or key in STRING_NUMBER_KEYS:
            continue
        plain = _SPACE.sub(" ", ascii_digits(strip_marks(value))).strip()
        if (match := _DIGIT_STRING.fullmatch(plain)) is not None:
            yield steps, value, match.group("digits")


def number_leaves(data: object, strings: bool) -> Iterator[NumberLeaf]:
    for steps, key, value in _kept(data):
        number = as_decimal(value)
        if number is not None:
            yield NumberLeaf(steps, frozenset({number}), value)
        elif strings and isinstance(value, str) and key in STRING_NUMBER_KEYS:
            found = page_numbers(value)
            if len(found) == 1:
                yield NumberLeaf(steps, found[0].readings, value)
