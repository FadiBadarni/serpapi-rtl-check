"""The language twin: what the English result has that the Arabic or Hebrew one lacks."""

from __future__ import annotations

from dataclasses import dataclass, field

from rtlcheck.candidate import Candidate
from rtlcheck.jsonpath import SERPAPI_BLOCKS, Steps, blind, format_path, kind, walk_result

_BRIEF = 40


@dataclass
class Shape:
    """Each list-blind path of a result, the kinds of value found there, and one example each."""

    kinds: dict[Steps, set[str]] = field(default_factory=dict)
    examples: dict[tuple[Steps, str], object] = field(default_factory=dict)

    @classmethod
    def of(cls, data: object) -> Shape:
        shape = cls()
        for steps, value in walk_result(data, SERPAPI_BLOCKS):
            if not steps:
                continue
            path, k = blind(steps), kind(value)
            shape.kinds.setdefault(path, set()).add(k)
            shape.examples.setdefault((path, k), value)
        return shape

    def example(self, path: Steps, k: str) -> object:
        return self.examples[(path, k)]


def brief(value: object) -> str:
    if isinstance(value, dict):
        return f"{{{len(value)} keys}}"
    if isinstance(value, list):
        return f"[{len(value)} items]"
    text = repr(value)
    return text if len(text) <= _BRIEF else text[: _BRIEF - 3] + "..."


def _described(shape: Shape, path: Steps) -> str:
    return ", ".join(
        f"{k} (e.g. {brief(shape.example(path, k))})" for k in sorted(shape.kinds[path])
    )


def check_twin(target: str, lang: str, en: object, rtl: object) -> list[Candidate]:
    """Paths English has and the other lacks (the shallowest one only), and kinds of value
    English has at a path where the other has only different kinds. A null in English that the
    other fills is not a loss, so null is left out of the comparison."""
    en_shape, rtl_shape = Shape.of(en), Shape.of(rtl)
    found: list[Candidate] = []
    for path, en_kinds in en_shape.kinds.items():
        rtl_kinds = rtl_shape.kinds.get(path)
        if rtl_kinds is None:
            if len(path) == 1 or path[:-1] in rtl_shape.kinds:
                evidence = f"en has {_described(en_shape, path)}; {lang} has nothing here"
                found.append(
                    Candidate(target, lang, "twin", "missing", format_path(path), None, evidence)
                )
            continue
        lost = en_kinds - rtl_kinds - {"null"}
        if lost:
            evidence = (
                f"en has {_described(en_shape, path)}; {lang} has {_described(rtl_shape, path)}"
            )
            value = rtl_shape.example(path, sorted(rtl_kinds)[0])
            found.append(
                Candidate(target, lang, "twin", "type", format_path(path), value, evidence)
            )
    return found
