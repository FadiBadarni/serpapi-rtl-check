"""`show`: one JSON value, raw and escaped, and the page text around its nearest match."""

from __future__ import annotations

import json

from rtlcheck.chars import escape_marks, escape_non_ascii, fold
from rtlcheck.jsonpath import get, parse_path, walk
from rtlcheck.numbers import as_decimal, page_numbers
from rtlcheck.store import PAGE_TEXT, Store

_SHORTEST = 4


class ShowError(Exception):
    pass


def _needle(value: object) -> str:
    """The text to look for: the value itself, or the first string inside a list or object."""
    if isinstance(value, dict | list):
        value = next((v for _, v in walk(value) if isinstance(v, str) and v.strip()), "")
    return fold(str(value)) if value is not None else ""


def _number_line(lines: list[str], value: object) -> int | None:
    number = as_decimal(value)
    if number is None:
        return None
    for i, line in enumerate(lines):
        if any(number in n.readings for n in page_numbers(line)):
            return i
    return None


def _text_line(lines: list[str], needle: str) -> tuple[int, str] | None:
    """The first line holding the needle, or else its longest leading part that is found."""
    folded = [fold(line) for line in lines]
    for size in range(len(needle), _SHORTEST - 1, -1):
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
    at = _number_line(lines, value)
    found = f"the number {raw}" if at is not None else ""
    if at is None and (hit := _text_line(lines, _needle(value))) is not None:
        at, part = hit
        found = repr(part) if part == _needle(value) else f"the leading part {part!r}"
    if at is None:
        return "\n".join([*out, f"{where}: no match found"])
    out.append(f"{where}, line {at + 1}, nearest match for {found}:")
    for i in range(max(0, at - context), min(len(lines), at + context + 1)):
        out.append(f"{'>' if i == at else ' '} {i + 1:6}  {escape_marks(lines[i])}")
    return "\n".join(out)
