"""`fetch`: search what is not stored yet, inside the budget guard, and store what comes back."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from rtlcheck import ledger
from rtlcheck.budget import Guard, Stop, check_account, check_cap, select
from rtlcheck.client import Api, ApiError, SearchReply
from rtlcheck.config import Settings, Target
from rtlcheck.store import Store

Say = Callable[[str], None]


@dataclass(frozen=True)
class FetchRequest:
    max_searches: int
    only: str | None = None
    refetch: frozenset[str] = frozenset()


def utc_now() -> datetime:
    return datetime.now(UTC)


def pending(
    targets: Sequence[Target], store: Store, request: FetchRequest
) -> list[tuple[Target, Sequence[str]]]:
    """Per target, the languages still to search, Arabic or Hebrew first. A target named by
    --refetch is searched again in full; --only limits the rest to one target."""
    out: list[tuple[Target, Sequence[str]]] = []
    for target in targets:
        again = target.id in request.refetch
        if not again and request.only is not None and target.id != request.only:
            continue
        langs = [
            lang for lang in target.search_order if again or not store.has_response(target.id, lang)
        ]
        if langs:
            out.append((target, langs))
    return out


def _entry(target: Target, lang: str, reply: SearchReply, now: datetime) -> ledger.Entry:
    return ledger.Entry(
        time=now.isoformat(timespec="seconds"),
        target=target.id,
        lang=lang,
        engine=target.engine,
        params=target.search_params(lang),
        search_id=reply.search_id,
        http_status=reply.http_status,
        serpapi_status=reply.status,
        cached=reply.cached,
        error=reply.error,
    )


def _save_page(api: Api, store: Store, target: Target, lang: str, say: Say) -> None:
    response = store.response(target.id, lang) or {}
    meta = response.get("search_metadata")
    url = meta.get("raw_html_file") if isinstance(meta, dict) else None
    try:
        if not isinstance(url, str) or not url:
            raise ApiError("the response has no search_metadata.raw_html_file")
        store.save_page(target.id, lang, api.page(url))
    except ApiError as exc:
        say(
            f"{target.id}/{lang}: page not stored ({exc}); the next fetch tries it without a search"
        )


def run_fetch(
    targets: Sequence[Target],
    settings: Settings,
    store: Store,
    api: Api,
    request: FetchRequest,
    say: Say,
    now: Callable[[], datetime] = utc_now,
) -> int:
    """Raises Refused before any search when the cap or the account cannot cover the run.
    Returns 0 when every search it sent succeeded, 1 when one failed or the run stopped."""
    waiting = pending(targets, store, request)
    todo = select(waiting, request.max_searches)
    for target, langs in waiting:
        if all(target is not chosen for chosen, _ in todo):
            say(f"{target.id}: {len(langs)} searches do not fit --max {request.max_searches}")
    searching = {target.id for target, _ in todo}
    pages = [
        (target, lang)
        for target in targets
        if target.id not in searching and request.only in (None, target.id)
        for lang in target.search_order
        if store.has_response(target.id, lang) and not store.has_page(target.id, lang)
    ]
    needed = sum(len(langs) for _, langs in todo)
    if not needed and not pages:
        say("nothing to fetch")
        return 0

    month_used = ledger.month_count(store.ledger, now())
    if needed:
        check_cap(needed, month_used, settings.monthly_cap)
        check_account(needed, api.searches_left())
        say(f"searching {needed}: {month_used} used this month, cap {settings.monthly_cap}")

    guard = Guard(request.max_searches, month_used, settings.monthly_cap)
    code = 0
    try:
        for target, langs in todo:
            for lang in langs:
                guard.before_search()
                reply = api.search(target.engine, target.search_params(lang))
                store.append_ledger(_entry(target, lang, reply, now()).to_json())
                if (reason := reply.stop_reason) is not None:
                    say(f"{target.id}/{lang}: stopping the run: {reason} ({reply.error})")
                    return 1
                if not reply.ok or reply.data is None:
                    say(f"{target.id}/{lang}: failed ({reply.error}); the rest of it is skipped")
                    code = 1
                    break
                store.save_response(target.id, lang, reply.data)
                note = f"; SerpApi says: {reply.error}" if reply.error else ""
                say(f"{target.id}/{lang}: stored search {reply.search_id}{note}")
                _save_page(api, store, target, lang, say)
    except Stop as exc:
        say(f"stopping the run: {exc}")
        return 1
    for target, lang in pages:
        _save_page(api, store, target, lang, say)
    return code
