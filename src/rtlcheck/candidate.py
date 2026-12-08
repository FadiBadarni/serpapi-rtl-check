"""One hit of one check: a candidate for a person to confirm against the stored page."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    target: str
    lang: str  # the Arabic or Hebrew side: every check reads that result
    check: str  # twin, marks, digits, words, numerals, dates
    kind: str  # what the check saw, e.g. missing, type, edge, factor, not_found
    path: str
    value: object  # the JSON value as stored
    evidence: str  # what the English twin or the page text holds

    def to_json(self) -> dict[str, object]:
        return {
            "target": self.target,
            "lang": self.lang,
            "check": self.check,
            "kind": self.kind,
            "path": self.path,
            "value": self.value,
            "evidence": self.evidence,
        }
