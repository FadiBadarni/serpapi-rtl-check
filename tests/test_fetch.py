"""fetch against FakeSerpApi on httpx.MockTransport: the budget guard, storing, and the key."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from synthetic import FAKE_KEY, NOW, SETTINGS, FakeSerpApi, api, ar_response, target

from rtlcheck import ledger
from rtlcheck.budget import Refused
from rtlcheck.fetch import FetchRequest, run_fetch
from rtlcheck.secret import Redactor
from rtlcheck.store import Store


def _store(root: Path) -> Store:
    return Store(root, Redactor(FAKE_KEY))


def _fetch(
    root: Path, fake: FakeSerpApi, request: FetchRequest, targets: int = 1
) -> tuple[int, list[str]]:
    said: list[str] = []
    found = [target(f"synthetic-{i}") for i in range(targets)]
    code = run_fetch(found, SETTINGS, _store(root), api(fake), request, said.append, lambda: NOW)
    return code, said


def _no_key_anywhere(root: Path, said: list[str]) -> None:
    for path in root.rglob("*"):
        if path.is_file():
            assert FAKE_KEY not in path.read_text(encoding="utf-8"), path
            assert "api_key" not in path.read_text(encoding="utf-8"), path
    assert not any(FAKE_KEY in line for line in said)


def test_fetch_stores_both_languages_and_keeps_the_key_out(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    code, said = _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    assert code == 0
    assert fake.count("/account.json") == 1
    hls = [r.url.params["hl"] for r in fake.requests if r.url.path == "/search.json"]
    assert hls == ["ar", "en"]  # Arabic first
    for lang in ("ar", "en"):
        folder = tmp_path / "data" / "synthetic-0" / lang
        assert {p.name for p in folder.iterdir()} == {"response.json", "page.html", "page.txt"}
    page = (tmp_path / "data" / "synthetic-0" / "ar" / "page.txt").read_text(encoding="utf-8")
    assert "ألف" in page and "<div>" not in page
    lines = ledger.read(tmp_path / "runs" / "ledger.jsonl")
    assert [(r["lang"], r["http_status"], r["serpapi_status"]) for r in lines] == [
        ("ar", 200, "Success"),
        ("en", 200, "Success"),
    ]
    assert lines[0]["params"] == {"q": "synthetic", "gl": "sa", "hl": "ar"}
    _no_key_anywhere(tmp_path, said)


def test_a_stored_search_is_not_fetched_again(tmp_path: Path) -> None:
    _fetch(tmp_path, FakeSerpApi(), FetchRequest(max_searches=2))
    fake = FakeSerpApi()
    code, said = _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    assert (code, said, fake.requests) == (0, ["nothing to fetch"], [])


def test_refetch_searches_a_stored_target_again(tmp_path: Path) -> None:
    _fetch(tmp_path, FakeSerpApi(), FetchRequest(max_searches=2))
    fake = FakeSerpApi()
    code, _ = _fetch(
        tmp_path, fake, FetchRequest(max_searches=2, refetch=frozenset({"synthetic-0"}))
    )
    assert code == 0
    assert fake.count("/search.json") == 2
    assert len(ledger.read(tmp_path / "runs" / "ledger.jsonl")) == 4


def test_max_takes_whole_targets_only(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    code, said = _fetch(tmp_path, fake, FetchRequest(max_searches=3), targets=2)
    assert code == 0
    assert fake.count("/search.json") == 2
    assert any("synthetic-1: 2 searches do not fit --max 3" in line for line in said)


def test_max_too_small_for_a_twin_sends_nothing(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    code, said = _fetch(tmp_path, fake, FetchRequest(max_searches=1))
    assert (code, fake.requests) == (0, [])
    assert said[-1] == "nothing to fetch"


def test_the_monthly_cap_refuses_before_any_network_call(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for _ in range(239):
        store.append_ledger({"time": NOW.isoformat(), "cached": False})
    fake = FakeSerpApi()
    with pytest.raises(Refused, match="cap of 240"):
        _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    assert fake.requests == []


def test_cached_and_last_month_searches_do_not_count_against_the_cap(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for _ in range(300):
        store.append_ledger({"time": "2026-11-30T23:59:59+00:00", "cached": False})
        store.append_ledger({"time": NOW.isoformat(), "cached": True})
    assert ledger.month_count(store.ledger, NOW) == 0


def test_too_few_searches_left_on_the_account_refuses(tmp_path: Path) -> None:
    fake = FakeSerpApi(searches_left=1)
    with pytest.raises(Refused, match="1 left"):
        _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    assert fake.count("/account.json") == 1
    assert fake.count("/search.json") == 0


def test_a_rate_limit_stops_the_run(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    fake.replies = [httpx.Response(429, json={"error": "Your account has run out of searches."})]
    code, said = _fetch(tmp_path, fake, FetchRequest(max_searches=4), targets=2)
    assert code == 1
    assert fake.count("/search.json") == 1
    assert "stopping the run" in said[-1]
    (line,) = ledger.read(tmp_path / "runs" / "ledger.jsonl")
    assert line["http_status"] == 429
    _no_key_anywhere(tmp_path, said)


def test_a_failed_search_skips_the_rest_of_its_target_only(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    error = {"search_metadata": {"id": "x", "status": "Error"}, "error": "proxy timeout"}
    fake.replies = [httpx.Response(503, json=error)]
    code, _ = _fetch(tmp_path, fake, FetchRequest(max_searches=4), targets=2)
    assert code == 1
    assert fake.count("/search.json") == 3  # synthetic-0/en skipped, synthetic-1 fetched
    assert not (tmp_path / "data" / "synthetic-0").exists()
    assert (tmp_path / "data" / "synthetic-1" / "en" / "response.json").is_file()


def test_no_response_stops_the_run(tmp_path: Path) -> None:
    fake = FakeSerpApi(unreachable=True)
    code, said = _fetch(tmp_path, fake, FetchRequest(max_searches=4), targets=2)
    assert code == 1
    assert fake.count("/search.json") == 1
    (line,) = ledger.read(tmp_path / "runs" / "ledger.jsonl")
    assert line["http_status"] is None
    _no_key_anywhere(tmp_path, said)


def test_a_page_that_needs_the_key_is_stored_without_it(tmp_path: Path) -> None:
    fake = FakeSerpApi(page_needs_key=True)
    code, said = _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    assert code == 0
    pages = [r for r in fake.requests if r.url.path.endswith(".html")]
    assert ["api_key" in r.url.params for r in pages] == [False, True, False, True]
    assert (tmp_path / "data" / "synthetic-0" / "ar" / "page.html").is_file()
    _no_key_anywhere(tmp_path, said)


def test_a_redirected_page_is_followed(tmp_path: Path) -> None:
    fake = FakeSerpApi(page_moved=True)
    code, _ = _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    assert code == 0
    assert {r.url.host for r in fake.requests if r.url.path.endswith(".html")} == {
        "serpapi.com",
        "files.example",
    }
    assert (tmp_path / "data" / "synthetic-0" / "ar" / "page.txt").is_file()


def test_a_missing_page_is_fetched_later_without_a_search(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    (tmp_path / "data" / "synthetic-0" / "ar" / "page.html").unlink()
    fake = FakeSerpApi()
    code, _ = _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    assert code == 0
    assert fake.count("/search.json") == fake.count("/account.json") == 0
    assert (tmp_path / "data" / "synthetic-0" / "ar" / "page.html").is_file()


def test_a_cached_reply_is_marked_in_the_ledger(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    fake.replies = [httpx.Response(200, json=ar_response(status="Cached"))]
    _fetch(tmp_path, fake, FetchRequest(max_searches=2))
    first = ledger.read(tmp_path / "runs" / "ledger.jsonl")[0]
    assert (first["serpapi_status"], first["cached"]) == ("Cached", True)


def test_a_single_language_target_takes_one_search(tmp_path: Path) -> None:
    fake = FakeSerpApi()
    found = [target("twin"), target("single", twin=False)]
    said: list[str] = []
    request = FetchRequest(max_searches=1)
    code = run_fetch(
        found, SETTINGS, _store(tmp_path), api(fake), request, said.append, lambda: NOW
    )
    assert code == 0
    assert [r.url.params["hl"] for r in fake.requests if r.url.path == "/search.json"] == ["ar"]
    assert (tmp_path / "data" / "single" / "ar" / "page.txt").is_file()
    assert not (tmp_path / "data" / "single" / "en").exists()
    assert any("twin: 2 searches do not fit --max 1" in line for line in said)


def test_stored_response_drops_the_key_from_links(tmp_path: Path) -> None:
    _fetch(tmp_path, FakeSerpApi(), FetchRequest(max_searches=2))
    stored = json.loads(
        (tmp_path / "data" / "synthetic-0" / "ar" / "response.json").read_text(encoding="utf-8")
    )
    assert (
        stored["serpapi_pagination"]["next"] == "https://serpapi.com/search.json?engine=google&q=x"
    )
