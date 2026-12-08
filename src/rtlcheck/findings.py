"""`check`: run the checks on stored data, write findings/candidates.jsonl, print a table."""

from __future__ import annotations

import json
from collections.abc import Sequence

from rtlcheck.candidate import Candidate
from rtlcheck.chars import escape_marks
from rtlcheck.checks import CHECKS, run_checks
from rtlcheck.config import ENGLISH, Target
from rtlcheck.store import Store

_COLUMNS = (("target", 24), ("check", 8), ("path", 36), ("value", 28), ("page or twin", 0))


def collect(targets: Sequence[Target], store: Store) -> tuple[list[Candidate], list[str]]:
    """The candidates, and a note for each target whose stored data limits the checks."""
    found: list[Candidate] = []
    notes: list[str] = []
    for target in targets:
        lang = target.rtl_lang
        rtl = store.response(target.id, lang)
        if rtl is None:
            notes.append(f"{target.id}: no {lang} response stored; not checked")
            continue
        en = store.response(target.id, ENGLISH)
        page = store.page_text(target.id, lang)
        if en is None:
            notes.append(f"{target.id}: no en response stored; twin checks skipped")
        if page is None:
            notes.append(f"{target.id}: no {lang} page stored; digits and words skipped")
        found += run_checks(target.id, lang, rtl, page, en)
    found.sort(key=lambda c: (c.target, CHECKS.index(c.check)))  # stable: document order stays
    return found, notes


def _cell(text: str, width: int) -> str:
    text = escape_marks(text).replace("\n", " ")
    if not width:
        return text
    return text.ljust(width) if len(text) <= width else text[: width - 3] + "..."


def table(candidates: Sequence[Candidate]) -> str:
    rows = [tuple(_cell(name, width) for name, width in _COLUMNS)]
    for c in candidates:
        value = "" if c.value is None else json.dumps(c.value, ensure_ascii=False)
        cells = (c.target, c.check, c.path, value, c.evidence)
        rows.append(tuple(_cell(text, w) for text, (_, w) in zip(cells, _COLUMNS, strict=True)))
    return "\n".join("  ".join(row).rstrip() for row in rows)


def run_check(targets: Sequence[Target], store: Store) -> str:
    found, notes = collect(targets, store)
    store.save_findings([c.to_json() for c in found])
    counts = ", ".join(f"{name} {sum(c.check == name for c in found)}" for name in CHECKS)
    lines = [*notes, table(found)] if found else [*notes]
    lines += [
        f"{len(found)} candidates ({counts}), written to {store.findings.relative_to(store.root)}",
        "Each is a candidate to confirm by eye against the stored page: rtlcheck show ID LANG PATH",
    ]
    return "\n".join(lines)
