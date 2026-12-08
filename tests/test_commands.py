"""plan, check and show on synthetic stored data, through the command line entry point."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from synthetic import AR_PAGE, EN_PAGE, FAKE_KEY, ar_response, en_response

from rtlcheck.cli import main
from rtlcheck.secret import Redactor
from rtlcheck.store import Store

REPO = Path(__file__).resolve().parents[1]
TARGETS = """# synthetic target for the tests
[[target]]
id = "synthetic-weather"
engine = "google"
params = { q = "synthetic", gl = "sa" }
langs = { en = "en", ar = "ar" }
"""


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config" / "settings.toml", tmp_path / "config" / "settings.toml")
    (tmp_path / "targets.toml").write_text(TARGETS, encoding="utf-8")
    return tmp_path


def _stored(root: Path, english: bool = True) -> None:
    store = Store(root, Redactor(FAKE_KEY))
    store.save_response("synthetic-weather", "ar", ar_response())
    store.save_page("synthetic-weather", "ar", AR_PAGE)
    if english:
        store.save_response("synthetic-weather", "en", en_response())
        store.save_page("synthetic-weather", "en", EN_PAGE)


def test_plan_counts_stored_searches(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _stored(root, english=False)
    assert main(["--root", str(root), "plan"]) == 0
    out = capsys.readouterr().out
    assert "a full fetch needs 2 searches, 1 are stored, 1 to go" in out
    assert "0 searches in" in out and "cap of 240" in out


def test_check_finds_each_kind_once(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _stored(root)
    assert main(["--root", str(root), "check"]) == 0
    out = capsys.readouterr().out
    lines = (root / "findings" / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
    found = {(r["check"], r["kind"], r["path"]) for r in map(json.loads, lines)}
    assert found == {
        ("twin", "missing", "answer_box.precipitation"),
        ("twin", "type", "answer_box.humidity"),
        ("values", "type", "answer_box.humidity"),
        ("values", "number", "answer_box.rating"),
        ("marks", "edge", "answer_box.location"),
        ("digits", "factor", "answer_box.rating"),
        ("digits", "not_found", "videos[0].views"),
        ("words", "unscaled", "videos[0].views"),
        ("numerals", "string_number", "answer_box.humidity"),
        ("dates", "parsed_in_en", "news[0].date"),
    }
    assert "\\u200F" in out  # the mark is shown, not hidden
    marked = next(json.loads(line) for line in lines if '"marks"' in line)
    assert marked["value_shown"] == '"\\u200Fالرياض"'
    assert "10 candidates" in out and "candidate to confirm" in out


def test_check_without_the_english_twin_runs_the_page_checks(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _stored(root, english=False)
    assert main(["--root", str(root), "check"]) == 0
    out = capsys.readouterr().out
    assert "no en response stored; twin checks skipped" in out
    lines = (root / "findings" / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
    assert {json.loads(line)["check"] for line in lines} == {"marks", "digits", "words"}


def test_show_prints_the_value_and_the_page_around_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _stored(root)
    assert main(["--root", str(root), "show", "synthetic-weather", "ar", "news[0].date"]) == 0
    out = capsys.readouterr().out
    assert 'raw:     "قبل 3 أيام"' in out
    assert "escaped: " in out and "\\u0642" in out
    assert "> " in out and "قبل 3 أيام" in out.split("nearest match")[1]


def test_show_finds_a_number_written_in_arabic_indic_digits(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _stored(root)
    store = Store(root)
    data = store.response("synthetic-weather", "ar")
    assert data is not None
    data["answer_box"] = {"humidity": 40}
    store.save_response("synthetic-weather", "ar", data)
    store.save_page("synthetic-weather", "ar", AR_PAGE)
    assert (
        main(["--root", str(root), "show", "synthetic-weather", "ar", "answer_box.humidity"]) == 0
    )
    out = capsys.readouterr().out
    assert "nearest match for the number 40" in out and "٤٠٪" in out


def test_show_finds_the_page_form_of_a_candidate_number(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _stored(root)
    assert main(["--root", str(root), "show", "synthetic-weather", "ar", "videos[0].views"]) == 0
    out = capsys.readouterr().out
    # The span puts the word on its own line; it shows among the lines around the match.
    assert "nearest match for a form of 1 (the page writes '١٫٢')" in out and "ألف" in out
    assert main(["--root", str(root), "show", "synthetic-weather", "ar", "answer_box.rating"]) == 0
    assert "a factor of 45 (the page writes '٤٫٥')" in capsys.readouterr().out


def test_show_reports_a_path_that_is_not_there(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _stored(root)
    assert main(["--root", str(root), "show", "synthetic-weather", "ar", "nope[3]"]) == 1
    assert "is not in" in capsys.readouterr().err


def test_plan_and_check_take_a_single_language_target(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    single = '[[target]]\nid = "synthetic-single"\nengine = "google"\nlangs = { ar = "ar" }\n'
    (root / "targets.toml").write_text(TARGETS + single, encoding="utf-8")
    store = Store(root, Redactor(FAKE_KEY))
    store.save_response("synthetic-single", "ar", ar_response())
    store.save_page("synthetic-single", "ar", AR_PAGE)
    assert main(["--root", str(root), "plan"]) == 0
    out = capsys.readouterr().out
    assert "n/a" in out and "a full fetch needs 3 searches, 1 are stored, 2 to go" in out
    assert main(["--root", str(root), "check", "--only", "synthetic-single"]) == 0
    assert "twin checks skipped" not in capsys.readouterr().out
    lines = (root / "findings" / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
    assert {json.loads(line)["check"] for line in lines} == {"marks", "digits", "words"}


def test_fetch_needs_max_and_a_key(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--root", str(root), "fetch"])
    assert main(["--root", str(root), "fetch", "--max", "2"]) == 1
    assert "SERPAPI_API_KEY" in capsys.readouterr().err


def test_fetch_rejects_an_unknown_target(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--root", str(root), "fetch", "--max", "2", "--refetch", "nope"]) == 1
    assert "no target 'nope'" in capsys.readouterr().err
