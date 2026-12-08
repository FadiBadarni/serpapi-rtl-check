"""The numbers in a result that a page should show: numeric values, and a few numeric strings."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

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
    }
)
# Keys that hold a number written as a string, like "₪12.90" or "4.5".
STRING_NUMBER_KEYS = frozenset({"price", "rating", "reviews"})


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


def number_leaves(data: object, strings: bool) -> Iterator[NumberLeaf]:
    for steps, value in walk_result(data, SERPAPI_BLOCKS | PAGINATION_BLOCKS):
        key = _key(steps)
        if key in SKIP_KEYS or key.endswith("_id"):
            continue
        number = as_decimal(value)
        if number is not None:
            yield NumberLeaf(steps, frozenset({number}), value)
        elif strings and isinstance(value, str) and key in STRING_NUMBER_KEYS:
            found = page_numbers(value)
            if len(found) == 1:
                yield NumberLeaf(steps, found[0].readings, value)
