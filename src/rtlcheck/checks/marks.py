"""Direction and invisible characters left inside the string values of a result."""

from __future__ import annotations

from rtlcheck.candidate import Candidate
from rtlcheck.chars import MARKS, NBSP
from rtlcheck.jsonpath import SERPAPI_BLOCKS, format_path, walk_result

# What a value's edge is made of: a mark at index 0 behind a space is still at the edge.
_EDGE = "".join(MARKS) + NBSP + " \t\r\n\u202f"


def _marks(value: str) -> list[tuple[str, str]]:
    """(where, description) for each mark: where is start, end or inside."""
    lead = len(value) - len(value.lstrip(_EDGE))
    trail = len(value.rstrip(_EDGE))
    out: list[tuple[str, str]] = []
    for i, c in enumerate(value):
        where = "start" if i < lead else "end" if i >= trail else "inside"
        if c in MARKS:
            out.append((where, f"U+{ord(c):04X} {MARKS[c]} at {where}"))
        elif c == NBSP and where != "inside":
            out.append((where, f"U+00A0 NBSP at {where}"))
    return out


def check_marks(target: str, lang: str, data: object) -> list[Candidate]:
    found: list[Candidate] = []
    for steps, value in walk_result(data, SERPAPI_BLOCKS):
        if not isinstance(value, str):
            continue
        marks = _marks(value)
        if not marks:
            continue
        places = {"inside" if where == "inside" else "edge" for where, _ in marks}
        kind = "+".join(sorted(places))
        evidence = "; ".join(dict.fromkeys(text for _, text in marks))
        found.append(Candidate(target, lang, "marks", kind, format_path(steps), value, evidence))
    return found
