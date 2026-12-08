"""Where stored searches, the ledger and the findings live, and the one way text gets there."""

from __future__ import annotations

import json
from pathlib import Path

from rtlcheck.pagetext import visible_text
from rtlcheck.secret import Redactor, drop_key_fields

RESPONSE = "response.json"
PAGE_HTML = "page.html"
PAGE_TEXT = "page.txt"


class Store:
    def __init__(self, root: Path, redact: Redactor | None = None) -> None:
        self.root = root
        self.data = root / "data"
        self.ledger = root / "runs" / "ledger.jsonl"
        self.findings = root / "findings" / "candidates.jsonl"
        self._redact = redact or Redactor()

    def dir(self, target: str, lang: str) -> Path:
        return self.data / target / lang

    def _write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self._redact(text), encoding="utf-8", newline="\n")

    def has_response(self, target: str, lang: str) -> bool:
        return (self.dir(target, lang) / RESPONSE).is_file()

    def has_page(self, target: str, lang: str) -> bool:
        folder = self.dir(target, lang)
        return (folder / PAGE_HTML).is_file() and (folder / PAGE_TEXT).is_file()

    def save_response(self, target: str, lang: str, data: dict[str, object]) -> None:
        """Saves a new response; the page saved with an older one no longer belongs to it."""
        folder = self.dir(target, lang)
        for name in (PAGE_HTML, PAGE_TEXT):
            (folder / name).unlink(missing_ok=True)
        text = json.dumps(drop_key_fields(data), ensure_ascii=False, indent=2)
        self._write(folder / RESPONSE, text + "\n")

    def save_page(self, target: str, lang: str, html: str) -> None:
        folder = self.dir(target, lang)
        self._write(folder / PAGE_HTML, html)
        self._write(folder / PAGE_TEXT, visible_text(self._redact(html)))

    def response(self, target: str, lang: str) -> dict[str, object] | None:
        path = self.dir(target, lang) / RESPONSE
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None

    def page_text(self, target: str, lang: str) -> str | None:
        path = self.dir(target, lang) / PAGE_TEXT
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def append_ledger(self, record: dict[str, object]) -> None:
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        line = self._redact(json.dumps(drop_key_fields(record), ensure_ascii=False))
        with self.ledger.open("a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")

    def save_findings(self, records: list[dict[str, object]]) -> None:
        lines = (json.dumps(r, ensure_ascii=False) for r in records)
        self._write(self.findings, "".join(line + "\n" for line in lines))
