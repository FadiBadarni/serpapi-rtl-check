"""Number reading, paths and page text, on small synthetic strings written for these tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from rtlcheck.chars import ascii_digits, escape_marks, fold
from rtlcheck.jsonpath import BadPath, format_path, get, parse_path, walk
from rtlcheck.numbers import page_numbers, shorter_forms
from rtlcheck.pagetext import flat, visible_text


def _readings(text: str) -> list[set[Decimal]]:
    return [set(n.readings) for n in page_numbers(text)]


def test_ascii_digits_maps_eastern_digits_and_marks_one_for_one() -> None:
    text = "١٬٢٣٤٫٥ و ۱۲"
    assert ascii_digits(text) == "1,234.5 و 12"
    assert len(ascii_digits(text)) == len(text)


def test_fold_and_escape_marks() -> None:
    assert fold("\u200f٢١\u00a0 °C ") == "21 °c"
    assert escape_marks("\u200fx\u00a0") == "\\u200Fx\\u00A0"


def test_page_numbers_read_grouping_and_decimals() -> None:
    assert _readings("4.5") == [{Decimal("4.5")}]
    assert _readings("1,234") == [{Decimal(1234), Decimal("1.234")}]
    assert _readings("1.234,56") == [{Decimal("1234.56")}]
    assert _readings("12'345") == [{Decimal(12345)}]


def test_page_numbers_read_space_groups_and_their_pieces() -> None:
    assert _readings("1\u00a0234") == [{Decimal(1234), Decimal(1), Decimal(234)}]
    assert _readings("2026 12") == [{Decimal(2026)}, {Decimal(12)}]


def test_page_numbers_read_a_dotted_date_as_its_parts() -> None:
    assert _readings("08.12.2026") == [{Decimal(8), Decimal(12), Decimal(2026)}]


def test_page_numbers_keep_the_page_form_and_scale() -> None:
    (number,) = page_numbers("نحو ١٫٢ ألف مشاهدة")
    assert number.text == "١٫٢ ألف"
    assert number.scale == 1000
    assert number.scaled == {Decimal("1200.0")}


def test_shorter_forms_cut_decimals_and_keep_the_first_group() -> None:
    (price,) = page_numbers("12.99")
    assert shorter_forms(price) == {Decimal(12), Decimal(13), Decimal("12.9"), Decimal("13.0")}
    (count,) = page_numbers("1,500")
    assert Decimal(1) in shorter_forms(count)


def test_paths_round_trip() -> None:
    data = {"a": [{"b": 1}, {"b": 2}]}
    steps = parse_path("a[1].b")
    assert steps == ("a", 1, "b")
    assert format_path(steps) == "a[1].b"
    assert get(data, steps) == 2
    with pytest.raises(KeyError):
        get(data, parse_path("a[2].b"))
    with pytest.raises(BadPath):
        parse_path("a..b")
    assert [format_path(s) for s, _ in walk(data)] == ["", "a", "a[0]", "a[0].b", "a[1]", "a[1].b"]


def test_visible_text_drops_scripts_and_keeps_text_nodes_as_lines() -> None:
    html = (
        "<html><head><title>x</title></head><body><p>الطقس <b>٢١°</b></p>"
        "<script>var a = 1;</script><div>  ١٫٢\n  <span>ألف</span></div></body></html>"
    )
    text = visible_text(html)
    assert text == "الطقس\n٢١°\n١٫٢\nألف\n"
    assert flat(text) == "الطقس ٢١° ١٫٢ ألف "
