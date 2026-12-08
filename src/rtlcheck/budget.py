"""The budget guard: what a run may search, checked before the first call and before each one."""

from __future__ import annotations

from collections.abc import Sequence


class Refused(Exception):
    """The run does not start."""


class Stop(Exception):
    """The run stops before the next search."""


def select[T](
    pending: Sequence[tuple[T, Sequence[str]]], max_searches: int
) -> list[tuple[T, Sequence[str]]]:
    """Whole targets, in order, as many as fit in max_searches: a run never spends one search of
    a twin it cannot finish. A target that does not fit is passed over for a smaller one."""
    room = max_searches
    chosen: list[tuple[T, Sequence[str]]] = []
    for target, langs in pending:
        if langs and len(langs) <= room:
            chosen.append((target, langs))
            room -= len(langs)
    return chosen


def check_cap(needed: int, month_used: int, cap: int) -> None:
    """Refuses a run that would pass the monthly cap. Checked before any network call."""
    if month_used + needed > cap:
        raise Refused(
            f"this run needs {needed} searches; the ledger has {month_used} this month "
            f"against a cap of {cap}, so {max(0, cap - month_used)} remain"
        )


def check_account(needed: int, searches_left: int) -> None:
    """Refuses a run that needs more searches than the account has left."""
    if searches_left < needed:
        raise Refused(f"this run needs {needed} searches; the account has {searches_left} left")


class Guard:
    """The hard stop, checked before every search whatever the selection did."""

    def __init__(self, max_searches: int, month_used: int, cap: int) -> None:
        self.max_searches, self.month_used, self.cap = max_searches, month_used, cap
        self.made = 0

    def before_search(self) -> None:
        if self.made >= self.max_searches:
            raise Stop(f"--max {self.max_searches} reached")
        if self.month_used + self.made >= self.cap:
            raise Stop(f"the monthly cap of {self.cap} reached")
        self.made += 1
