"""`plan`: the targets, what a full fetch needs, what is stored, and this month's ledger count."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from rtlcheck import ledger
from rtlcheck.config import Settings, Target
from rtlcheck.store import Store


def _mark(store: Store, target: Target, lang: str) -> str:
    if lang not in target.langs:
        return "n/a"
    if not store.has_response(target.id, lang):
        return "-"
    return "json+page" if store.has_page(target.id, lang) else "json"


def plan(targets: Sequence[Target], settings: Settings, store: Store, now: datetime) -> str:
    lines = [f"{'target':32} {'engine':16} {'rtl':4} {'rtl stored':11} en stored"]
    total = stored = 0
    for t in targets:
        lang = t.rtl_lang
        lines.append(
            f"{t.id:32} {t.engine:16} {lang:4} {_mark(store, t, lang):11} {_mark(store, t, 'en')}"
        )
        for each in t.search_order:
            total += 1
            stored += store.has_response(t.id, each)
    used = ledger.month_count(store.ledger, now)
    month = now.strftime("%Y-%m")
    lines += [
        f"{len(targets)} targets: a full fetch needs {total} searches, {stored} are stored, "
        f"{total - stored} to go",
        f"ledger: {used} searches in {month} (UTC) against a monthly cap of "
        f"{settings.monthly_cap}; {max(0, settings.monthly_cap - used)} left under the cap",
    ]
    return "\n".join(lines)
