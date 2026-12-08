"""runs/ledger.jsonl: one line per search sent, and what this month has spent by it."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


class LedgerError(ValueError):
    pass


@dataclass(frozen=True)
class Entry:
    time: str  # UTC, ISO 8601
    target: str
    lang: str
    engine: str
    params: dict[str, str]  # as sent, without the key
    search_id: str | None
    http_status: int | None  # None: no HTTP response came back
    serpapi_status: str | None  # search_metadata.status
    cached: bool  # the response says it came from SerpApi's cache
    error: str | None

    def to_json(self) -> dict[str, object]:
        return asdict(self)


def read(path: Path) -> list[dict[str, object]]:
    if not path.is_file():
        return []
    records: list[dict[str, object]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise LedgerError(f"{path}:{number} is not JSON") from exc
        if not isinstance(record, dict) or not isinstance(record.get("time"), str):
            raise LedgerError(f"{path}:{number} has no time")
        records.append(record)
    return records


def month_count(path: Path, now: datetime) -> int:
    """Searches sent in now's calendar month (UTC). Every attempt counts, failed ones included,
    except a response marked as cached: SerpApi's docs say cached searches are free."""
    month = now.strftime("%Y-%m")
    return sum(
        1 for r in read(path) if str(r["time"]).startswith(month) and r.get("cached") is not True
    )
