"""Counts the page writes with a magnitude word where the JSON holds the unscaled number."""

from __future__ import annotations

from decimal import ROUND_HALF_UP

from rtlcheck.candidate import Candidate
from rtlcheck.checks.leaves import number_leaves
from rtlcheck.numbers import cut, page_numbers
from rtlcheck.pagetext import flat


def check_words(target: str, lang: str, data: object, page_text: str) -> list[Candidate]:
    """Page "1.2 ألف" with JSON 1.2 or 1 is a candidate; JSON 1200 is not."""
    scaled = [n for n in page_numbers(flat(page_text)) if n.scale > 1]
    if not scaled:
        return []
    leaves = list(number_leaves(data, strings=False))
    found: list[Candidate] = []
    seen: set[tuple[str, str]] = set()
    for number in scaled:
        unscaled = number.base | {cut(b, 0) for b in number.base}
        unscaled |= {cut(b, 0, ROUND_HALF_UP) for b in number.base}
        full = " or ".join(sorted(f"{v.normalize():f}" for v in number.scaled))
        for leaf in leaves:
            if not leaf.values & unscaled or leaf.values & number.scaled:
                continue
            if (leaf.path, number.text) in seen:
                continue
            seen.add((leaf.path, number.text))
            evidence = f"the page writes {number.text!r}, which is {full}"
            found.append(
                Candidate(target, lang, "words", "unscaled", leaf.path, leaf.raw, evidence)
            )
    return found
