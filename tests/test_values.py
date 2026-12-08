"""The values check on small synthetic twins written by hand for these tests."""

from __future__ import annotations

from rtlcheck.checks.values import check_values, match_items, normal_link


def _found(en: object, rtl: object) -> set[tuple[str, str]]:
    return {(c.kind, c.path) for c in check_values("t", "he", en, rtl)}


def test_normal_link_drops_language_and_tracking_parameters() -> None:
    a = normal_link("https://shop.example/x?hl=en&gl=us&ved=1&sa=X&usg=u&opi=2&pp=3&id=7")
    b = normal_link("https://shop.example/x?id=7&hl=iw&ved=9")
    assert a == b == "https://shop.example/x?id=7"


def test_items_pair_by_id_before_link_before_title() -> None:
    en: list[object] = [
        {"product_id": "p1", "title": "A"},
        {"link": "https://e/x?hl=en"},
        {"title": "T"},
    ]
    rtl: list[object] = [
        {"title": "t"},
        {"link": "https://e/x?hl=iw"},
        {"product_id": "p1", "title": "T"},
    ]
    assert match_items(en, rtl) == [(2, 0, "title"), (1, 1, "link"), (0, 2, "product_id")]


def test_values_reports_paired_items_that_differ() -> None:
    en = {
        "shopping_results": [
            {
                "product_id": "p1",
                "title": "Headphones",
                "extracted_price": 421.33,
                "thumbnail": "https://t/1",
                "position": 1,
                "alternative_price": {"currency": "US$", "extracted_price": 100},
            },
            {"link": "https://shop.example/x?hl=en&ved=a&id=7", "rating": 4.5},
            {"title": "Same title", "reviews": 120},
            {"title": "Only in English", "rating": 3.0},
        ]
    }
    rtl = {
        "shopping_results": [
            {"title": "same title", "reviews": "١٢٠"},
            {
                "product_id": "p1",
                "title": "אוזניות",
                "extracted_price": 421.47,  # drift between two fetches: not a candidate
                "thumbnail": "https://t/2",
                "position": 2,
                # the shape seen on a live Hebrew page: a lone mark where English has "US$"
                "alternative_price": {"currency": "\u200f", "extracted_price": 1000},
            },
            {"link": "https://shop.example/x?hl=iw&ved=b&id=7"},
        ]
    }
    assert _found(en, rtl) == {
        ("type", "shopping_results[0].reviews"),
        ("blank", "shopping_results[1].alternative_price.currency"),
        ("number", "shopping_results[1].alternative_price.extracted_price"),
        ("missing", "shopping_results[2].rating"),
    }


def test_values_ignores_small_drift_and_reads_both_directions() -> None:
    en = {"video_results": [{"video_id": "v", "views": 435484, "length": "3:01"}]}
    rtl = {"video_results": [{"video_id": "v", "views": 435607, "likes": 12, "length": ""}]}
    assert _found(en, rtl) == {
        ("missing", "video_results[0].likes"),
        ("blank", "video_results[0].length"),
    }


def test_values_compares_blocks_outside_lists_by_key() -> None:
    en = {"search_metadata": {"total_time_taken": 1.0}, "answer_box": {"temperature": 21, "low": 0}}
    rtl = {
        "search_metadata": {"total_time_taken": 5.0},
        "answer_box": {"temperature": "٢١", "low": 3},
    }
    assert _found(en, rtl) == {("type", "answer_box.temperature"), ("number", "answer_box.low")}


def test_values_leaves_unpaired_items_alone() -> None:
    en = {"organic_results": [{"title": "English", "rating": 4.0}]}
    rtl = {"organic_results": [{"title": "עברית"}]}
    assert _found(en, rtl) == set()
