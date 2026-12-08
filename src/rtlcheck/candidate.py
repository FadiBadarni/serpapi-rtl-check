"""One hit of one check: a candidate for a person to confirm against the stored page."""

from __future__ import annotations

import json
from dataclasses import dataclass

from rtlcheck.chars import escape_marks


@dataclass(frozen=True)
class Candidate:
    target: str
    lang: str  # the Arabic or Hebrew side: every check reads that result
    check: str  # twin, marks, digits, words, numerals, dates
    kind: str  # what the check saw, e.g. missing, type, edge, factor, not_found
    path: str
    value: object  # the JSON value as stored
    evidence: str  # what the English twin or the page text holds

    def shown_value(self) -> str:
        """The value as JSON text with marks and no-break spaces written as backslash-u."""
        return (
            "" if self.value is None else escape_marks(json.dumps(self.value, ensure_ascii=False))
        )

    def to_json(self) -> dict[str, object]:
        return {
            "target": self.target,
            "lang": self.lang,
            "check": self.check,
            "kind": self.kind,
            "path": self.path,
            "value": self.value,
            "value_shown": self.shown_value(),
            "evidence": self.evidence,
        }
