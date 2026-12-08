"""Targets, the key, and the budget guard's pieces, on synthetic input."""

from __future__ import annotations

from pathlib import Path

import pytest
from synthetic import FAKE_KEY

from rtlcheck.budget import Guard, Refused, Stop, check_account, check_cap, select
from rtlcheck.config import ConfigError, load_settings, load_targets
from rtlcheck.secret import MissingKey, Redactor, drop_key_fields, load_key, strip_key_params

REPO = Path(__file__).resolve().parents[1]


def _targets(tmp_path: Path, body: str) -> None:
    (tmp_path / "targets.toml").write_text(body, encoding="utf-8")


def test_the_repo_settings_and_draft_targets_load() -> None:
    assert load_settings(REPO).monthly_cap == 240
    targets = load_targets(REPO)
    assert targets
    for t in targets:
        assert t.search_order[0] == t.rtl_lang
        assert t.search_order[1:] == (("en",) if t.is_twin else ())


def test_a_target_needs_english_and_one_rtl_language(tmp_path: Path) -> None:
    _targets(
        tmp_path, '[[target]]\nid = "x"\nengine = "google"\nlangs = { en = "en", fr = "fr" }\n'
    )
    with pytest.raises(ConfigError, match="langs"):
        load_targets(tmp_path)


def test_a_single_language_target_takes_one_search(tmp_path: Path) -> None:
    _targets(
        tmp_path,
        '[[target]]\nid = "x"\nengine = "google"\nlang_param = "lr"\n'
        'params = { q = "q", device = "mobile" }\nlangs = { he = "iw" }\n',
    )
    (single,) = load_targets(tmp_path)
    assert (single.is_twin, single.search_order) == (False, ("he",))
    assert single.search_params("he") == {"q": "q", "device": "mobile", "lr": "iw"}
    for langs, order in (('{ fa = "fa" }', ("fa",)), ('{ en = "en", ur = "ur" }', ("ur", "en"))):
        _targets(tmp_path, f'[[target]]\nid = "x"\nengine = "google"\nlangs = {langs}\n')
        assert load_targets(tmp_path)[0].search_order == order
    for langs in ('{ en = "en" }', '{ ar = "ar", fa = "fa" }', '{ fr = "fr" }', "{}"):
        _targets(tmp_path, f'[[target]]\nid = "x"\nengine = "google"\nlangs = {langs}\n')
        with pytest.raises(ConfigError, match="langs"):
            load_targets(tmp_path)


def test_a_target_may_not_set_the_key_or_the_language_in_params(tmp_path: Path) -> None:
    body = (
        '[[target]]\nid = "x"\nengine = "google"\n'
        'params = {{ {} = "v" }}\nlangs = {{ en = "en", ar = "ar" }}\n'
    )
    for name in ("api_key", "hl", "async"):
        _targets(tmp_path, body.format(name))
        with pytest.raises(ConfigError, match=name):
            load_targets(tmp_path)


def test_target_ids_are_unique(tmp_path: Path) -> None:
    one = '[[target]]\nid = "x"\nengine = "google"\nlangs = { en = "en", he = "iw" }\n'
    _targets(tmp_path, one + one)
    with pytest.raises(ConfigError, match="twice"):
        load_targets(tmp_path)


def test_the_key_comes_from_the_environment_then_env_file(tmp_path: Path) -> None:
    with pytest.raises(MissingKey):
        load_key(tmp_path, {})
    (tmp_path / ".env").write_text('# synthetic\nexport SERPAPI_API_KEY="from-file"\n')
    assert load_key(tmp_path, {}) == "from-file"
    assert load_key(tmp_path, {"SERPAPI_API_KEY": "from-env"}) == "from-env"


def test_key_params_are_stripped_from_links() -> None:
    k = FAKE_KEY
    assert strip_key_params(f"https://s/x.json?api_key={k}&q=1") == "https://s/x.json?q=1"
    assert strip_key_params(f"https://s/x.json?q=1&api_key={k}") == "https://s/x.json?q=1"
    assert strip_key_params(f"https://s/x.json?api_key={k}") == "https://s/x.json"
    assert strip_key_params(f'<a href="/s?q=1&amp;api_key={k}">') == '<a href="/s?q=1">'
    assert drop_key_fields({"api_key": k, "a": [f"/s?api_key={k}"]}) == {"a": ["/s"]}
    assert Redactor(k)(f"oops {k} and /s?api_key={k}") == "oops [redacted] and /s"


def test_select_takes_whole_targets_that_fit() -> None:
    pending = [("a", ["ar", "en"]), ("b", ["ar", "en"]), ("c", ["en"])]
    assert select(pending, 3) == [("a", ["ar", "en"]), ("c", ["en"])]
    assert select(pending, 1) == [("c", ["en"])]
    assert select(pending, 10) == pending


def test_cap_and_account_checks_refuse() -> None:
    check_cap(needed=2, month_used=238, cap=240)
    with pytest.raises(Refused, match="2 remain"):
        check_cap(needed=3, month_used=238, cap=240)
    check_account(needed=2, searches_left=2)
    with pytest.raises(Refused):
        check_account(needed=3, searches_left=2)


def test_guard_is_a_hard_stop_on_max_and_cap() -> None:
    guard = Guard(max_searches=2, month_used=0, cap=240)
    guard.before_search()
    guard.before_search()
    with pytest.raises(Stop, match="--max 2"):
        guard.before_search()
    near_cap = Guard(max_searches=10, month_used=239, cap=240)
    near_cap.before_search()
    with pytest.raises(Stop, match="cap"):
        near_cap.before_search()
