"""Paths into a parsed result, written organic_results[0].title, and their list-blind form."""

from __future__ import annotations

import re
from collections.abc import Iterator

type Step = str | int
type Steps = tuple[Step, ...]

# SerpApi's own blocks: they describe the request, not the page.
SERPAPI_BLOCKS = frozenset({"search_metadata", "search_parameters"})
PAGINATION_BLOCKS = frozenset({"serpapi_pagination", "pagination"})
ANY_INDEX = "[]"

_STEP = re.compile(r"\[(\d+)\]|([^.\[\]]+)")


class BadPath(ValueError):
    pass


def walk(value: object, steps: Steps = ()) -> Iterator[tuple[Steps, object]]:
    """Every node with its path, containers included, depth first in document order."""
    yield steps, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, (*steps, str(key)))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from walk(child, (*steps, i))


def walk_result(data: object, skip: frozenset[str]) -> Iterator[tuple[Steps, object]]:
    """walk, leaving out the top-level blocks named in skip."""
    for steps, value in walk(data):
        if steps and steps[0] in skip:
            continue
        yield steps, value


def format_path(steps: Steps) -> str:
    out = ""
    for step in steps:
        if isinstance(step, int):
            out += f"[{step}]"
        elif step == ANY_INDEX:
            out += ANY_INDEX
        else:
            out += f".{step}" if out else step
    return out


def blind(steps: Steps) -> Steps:
    """The path with list indices replaced, so every item of a list shares one path."""
    return tuple(ANY_INDEX if isinstance(s, int) else s for s in steps)


def parse_path(text: str) -> Steps:
    steps: list[Step] = []
    at = 0
    while at < len(text):
        if text[at] == "." and steps:
            at += 1
        match = _STEP.match(text, at)
        if match is None:
            raise BadPath(f"cannot read the path {text!r} at character {at}")
        steps.append(int(match.group(1)) if match.group(1) is not None else match.group(2))
        at = match.end()
    if not steps:
        raise BadPath("the path is empty")
    return tuple(steps)


def get(data: object, steps: Steps) -> object:
    """The value at steps; raises KeyError when the path is not in the data."""
    value = data
    for step in steps:
        if isinstance(step, int) and isinstance(value, list) and 0 <= step < len(value):
            value = value[step]
            continue
        if isinstance(step, str) and isinstance(value, dict) and step in value:
            value = value[step]
            continue
        raise KeyError(format_path(steps))
    return value


def lookup(data: object, steps: Steps) -> tuple[bool, object]:
    try:
        return True, get(data, steps)
    except KeyError:
        return False, None


def kind(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__
