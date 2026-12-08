"""`show`: one JSON value, raw and escaped, and the page text around its nearest match."""

from __future__ import annotations

import json
from decimal import Decimal

from rtlcheck.chars import escape_marks, escape_non_ascii, fold
from rtlcheck.jsonpath import get, parse_path, walk
from rtlcheck.numbers import PageNumber, as_decimal, cut, page_numbers, shorter_forms
from rtlcheck.store import PAGE_TEXT, Store

_SHORTEST = 4
_FACTORS = (10, 100, 1000)


class ShowError(Exception):
    pass


def _needle(value: object) -> str:
    """The text to look for: the value itself, or the first string inside a list or object."""
    if isinstance(value, dict | list):
        value = next((v for _, v in walk(value) if isinstance(v, str) and v.strip()), "")
    return fold(str(value)) if value is not None else ""


def _number_tiers(number: PageNumber) -> list[tuple[str, frozenset[Decimal]]]:
    """What a page number can stand for, closest first: the number itself; the number with
    fewer digits or without its magnitude word; the number times or divided by 10, 100, 1000."""
    near = shorter_forms(number) | number.base | {cut(b, 0) for b in number.base}
    scaled = frozenset(r * f for r in number.readings for f in _FACTORS)
    scaled |= frozenset(r / f for r in number.readings for f in _FACTORS)
    return [("the number", number.readings), ("a form of", near), ("a factor of", scaled)]


def _number_line(lines: list[str], value: object) -> tuple[int, str] | None:
    """The first line with the value as a number, else with a near form or a factor of it."""
    target = as_decimal(value)
    if target is None:
        return None
    numbers = [(i, n) for i, line in enumerate(lines) for n in page_numbers(line)]
    for tier in range(3):
        for i, n in numbers:
            label, values = _number_tiers(n)[tier]
            if target in values:
                return i, f"{label} {value} (the page writes {n.text!r})"
    return None


def _text_line(lines: list[str], needle: str) -> tuple[int, str] | None:
    """The first line holding the needle, or else its longest leading part that is found."""
    folded = [fold(line) for line in lines]
    for size in range(len(needle), min(_SHORTEST, len(needle)) - 1, -1):
        part = needle[:size]
        for i, line in enumerate(folded):
            if part in line:
                return i, part
    return None


def show(store: Store, target: str, lang: str, path: str, context: int = 3) -> str:
    data = store.response(target, lang)
    if data is None:
        raise ShowError(f"no {lang} response stored for {target}")
    try:
        value = get(data, parse_path(path))
    except KeyError:
        raise ShowError(f"{path} is not in {target}/{lang}") from None
    raw = json.dumps(value, ensure_ascii=False)
    out = [f"{target}/{lang} {path}", f"raw:     {raw}", f"escaped: {escape_non_ascii(raw)}"]

    page = store.page_text(target, lang)
    where = f"data/{target}/{lang}/{PAGE_TEXT}"
    if page is None:
        return "\n".join([*out, f"{where} is not stored"])
    lines = page.splitlines()
    hit = _number_line(lines, value)
    if hit is None and (text_hit := _text_line(lines, _needle(value))) is not None:
        at, part = text_hit
        hit = at, repr(part) if part == _needle(value) else f"the leading part {part!r}"
    if hit is None:
        return "\n".join([*out, f"{where}: no match found"])
    at, found = hit
    out.append(f"{where}, line {at + 1}, nearest match for {found}:")
    for i in range(max(0, at - context), min(len(lines), at + context + 1)):
        out.append(f"{'>' if i == at else ' '} {i + 1:6}  {escape_marks(lines[i])}")
    return "\n".join(out)
