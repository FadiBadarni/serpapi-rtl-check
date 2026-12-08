"""The checks on small synthetic results and page texts, written by hand for these tests."""

from __future__ import annotations

from rtlcheck.candidate import Candidate
from rtlcheck.checks import run_checks
from rtlcheck.checks.dates import check_dates, relative_date
from rtlcheck.checks.digits import check_digits
from rtlcheck.checks.marks import check_marks
from rtlcheck.checks.numerals import check_numerals, number_only
from rtlcheck.checks.twin import check_twin
from rtlcheck.checks.words import check_words
from rtlcheck.pagetext import visible_text

# The markup shape seen on a live Arabic weather page; the numbers here are made up.
WEATHER_HTML = (
    '<html><body><div>العليا</div><span dir="ltr">'
    '<span class="wob_t" style="display:inline">27</span>'
    '<span class="wob_t" style="display:none">81</span>°</span></body></html>'
)


def _by_path(found: list[Candidate]) -> dict[str, Candidate]:
    return {c.path: c for c in found}


# --- twin -----------------------------------------------------------------------------------


def test_twin_reports_the_shallowest_missing_path() -> None:
    en = {"answer_box": {"temperature": 21, "unit": "C"}, "organic_results": [{"title": "a"}]}
    rtl = {"organic_results": [{"title": "b"}]}
    found = check_twin("t", "ar", en, rtl)
    assert [(c.kind, c.path) for c in found] == [("missing", "answer_box")]


def test_twin_reports_a_key_missing_from_every_list_item() -> None:
    en = {"news": [{"title": "a", "date": "Dec 5, 2026"}, {"title": "b"}]}
    rtl = {"news": [{"title": "c"}, {"title": "d"}]}
    found = check_twin("t", "ar", en, rtl)
    assert [(c.kind, c.path) for c in found] == [("missing", "news[].date")]


def test_twin_reports_an_empty_list_as_missing_items() -> None:
    found = check_twin("t", "he", {"jobs": [{"title": "a"}]}, {"jobs": []})
    assert [(c.kind, c.path) for c in found] == [("missing", "jobs[]")]


def test_twin_reports_a_number_that_became_a_string() -> None:
    en = {"answer_box": {"temperature": 21}}
    rtl = {"answer_box": {"temperature": "٢١"}}
    found = check_twin("t", "ar", en, rtl)
    assert len(found) == 1
    assert (found[0].kind, found[0].path, found[0].value) == (
        "type",
        "answer_box.temperature",
        "٢١",
    )
    assert "number" in found[0].evidence and "string" in found[0].evidence


def test_twin_ignores_null_in_english_and_serpapi_blocks() -> None:
    en = {"search_metadata": {"id": "x"}, "kg": {"born": None}}
    rtl = {"kg": {"born": "1950"}}
    assert check_twin("t", "ar", en, rtl) == []


# --- marks ----------------------------------------------------------------------------------


def test_marks_reports_edge_and_inside_marks() -> None:
    data = {
        "a": "\u200fمرحبا",
        "b": "مر\u200eحبا",
        "c": "ok",
        "d": "\u00a0x",
        "e": "x\u00a0y",
        "search_parameters": {"q": "\u200fq"},
    }
    found = _by_path(check_marks("t", "ar", data))
    assert set(found) == {"a", "b", "d"}
    assert found["a"].kind == "edge"
    assert "U+200F RLM at start" in found["a"].evidence
    assert found["b"].kind == "inside"
    assert found["d"].kind == "edge"


def test_marks_reports_both_places_in_one_value() -> None:
    found = check_marks("t", "he", {"v": "\u2067שלום\u200b עולם\u2069"})
    assert found[0].kind == "edge+inside"
    assert "U+2067 RLI at start" in found[0].evidence
    assert "U+200B ZWSP at inside" in found[0].evidence
    assert "U+2069 PDI at end" in found[0].evidence


# --- digits ---------------------------------------------------------------------------------


def test_digits_finds_arabic_indic_and_grouped_numbers() -> None:
    page = "درجة الحرارة ٢١°\nالسعر ١٬٢٣٤٫٥٠ ر.س\nreviews (1,204)\n"
    data = {"temp": 21, "price": 1234.5, "reviews": 1204, "position": 7}
    assert check_digits("t", "ar", data, page) == []


def test_digits_reports_a_factor_error() -> None:
    found = check_digits("t", "ar", {"rating": 45}, "التقييم ٤٫٥ من ٥")
    assert [(c.kind, c.path) for c in found] == [("factor", "rating")]
    assert "divided by 10" in found[0].evidence


def test_digits_reports_a_value_that_kept_fewer_digits() -> None:
    found = check_digits("t", "he", {"price": 12, "count": 1}, "מחיר 12.99 ₪, 1,500 תוצאות")
    kinds = {c.path: c.kind for c in found}
    assert kinds == {"price": "fewer_digits", "count": "fewer_digits"}


def test_digits_reports_a_value_not_on_the_page() -> None:
    found = check_digits("t", "he", {"total": 987}, "אין כאן מספר כזה 12")
    assert [c.kind for c in found] == ["not_found"]


def test_digits_reads_numeric_strings_under_price_keys() -> None:
    assert check_digits("t", "ar", {"price": "١٢٫٩٠ ر.س"}, "السعر ١٢٫٩٠ ر.س") == []
    found = check_digits("t", "ar", {"price": "99 ر.س"}, "السعر ١٢٫٩٠ ر.س")
    assert [c.kind for c in found] == ["not_found"]


def test_digits_counts_a_magnitude_word_at_full_value() -> None:
    assert check_digits("t", "ar", {"views": 1200}, "١٫٢ ألف مشاهدة") == []


def test_digits_skips_counting_keys_and_chart_data() -> None:
    data = {
        "angle": 45,
        "unix_time": 1765180800,
        "position_on_page": 3,
        "reference_indexes": [7, 9],
        "search_information": {"total_results": 1234567, "time_taken_displayed": 0.42},
        "answer_box": {"chart": {"points": [{"price": 99.5, "time": 930}]}},
    }
    assert check_digits("t", "ar", data, "لا أرقام هنا") == []


def test_digits_reports_two_page_numbers_joined_in_one_string() -> None:
    page = visible_text(WEATHER_HTML)
    data = {"high": "2781°", "low": "27°", "now": "81", "label": "2781 مرة"}
    found = check_digits("t", "ar", data, page)
    assert [(c.kind, c.path, c.value) for c in found] == [("joined", "high", "2781°")]
    assert "'27' and '81' side by side" in found[0].evidence
    assert [c.kind for c in check_digits("t", "ar", {"high": 2781}, page)] == ["joined"]
    assert check_digits("t", "ar", {"high": "2781°"}, page + "2781\n") == []


# --- words ----------------------------------------------------------------------------------


def test_words_reports_an_unscaled_count() -> None:
    page = "١٫٢ ألف مشاهدة\n3.4M views"
    found = _by_path(check_words("t", "ar", {"views": 1, "subs": 3.4, "likes": 1200}, page))
    assert set(found) == {"views", "subs"}
    assert "1200" in found["views"].evidence


def test_words_reads_hebrew_magnitude_words() -> None:
    found = check_words("t", "he", {"views": 2}, "2 אלף צפיות")
    assert [c.path for c in found] == ["views"]
    assert check_words("t", "he", {"views": 2000}, "2 אלף צפיות") == []


def test_words_ignores_a_letter_after_k() -> None:
    assert check_words("t", "en", {"weight": 5}, "5 Kg") == []


# --- numerals -------------------------------------------------------------------------------


def test_number_only_reads_digits_with_a_unit() -> None:
    assert number_only("٢١°")
    assert number_only("١٬٢٣٤ ر.س")
    assert number_only("\u200f٣٫٥ درجة مئوية")
    assert not number_only("21°")  # ASCII digits are not this check's case
    assert not number_only("درجة الحرارة اليوم ٢١ في الرياض")


def test_numerals_needs_a_number_in_english_at_that_path() -> None:
    en = {"answer_box": {"temperature": 21, "label": "Sunny"}, "list": [{"n": 3}]}
    rtl = {"answer_box": {"temperature": "٢١°", "label": "٢١"}, "list": [{"n": "٣"}]}
    found = _by_path(check_numerals("t", "ar", en, rtl))
    assert set(found) == {"answer_box.temperature", "list[0].n"}


# --- dates ----------------------------------------------------------------------------------


def test_relative_date_matches_arabic_and_hebrew_forms() -> None:
    for text in (
        "قبل 3 أيام",
        "منذ ساعتين",
        "أمس",
        "לפני 3 ימים",
        "אתמול",
        "לפני שעה",
        "قبل ٣ أيام",
    ):
        assert relative_date(text), text
    assert not relative_date("قبل الميلاد بكثير جدا جدا جدا")
    assert not relative_date("3 days ago")


def test_dates_reports_a_relative_date_where_english_parsed_one() -> None:
    en = {"news": [{"date": "Dec 5, 2026"}]}
    rtl = {"news": [{"date": "قبل 3 أيام"}]}
    found = check_dates("t", "ar", en, rtl)
    assert [(c.kind, c.path) for c in found] == [("parsed_in_en", "news[0].date")]


def test_dates_ignores_english_relative_wording() -> None:
    en = {"news": [{"date": "3 days ago"}]}
    rtl = {"news": [{"date": "قبل 3 أيام"}]}
    assert check_dates("t", "ar", en, rtl) == []


def test_dates_reports_detected_extensions_english_has() -> None:
    en = {
        "jobs": [{"extensions": ["3 days ago"], "detected_extensions": {"posted_at": "3 days ago"}}]
    }
    rtl = {"jobs": [{"extensions": ["לפני 3 ימים"], "detected_extensions": {}}]}
    found = check_dates("t", "he", en, rtl)
    assert [(c.kind, c.path) for c in found] == [("detected_in_en", "jobs[0].extensions[0]")]
    assert "posted_at" in found[0].evidence


# --- all together ---------------------------------------------------------------------------


def test_run_checks_skips_what_the_stored_data_cannot_support() -> None:
    rtl = {"a": "\u200fx", "n": 5}
    only_rtl = run_checks("t", "ar", rtl, None, None)
    assert {c.check for c in only_rtl} == {"marks"}
    with_page = run_checks("t", "ar", rtl, "nothing", None)
    assert {c.check for c in with_page} == {"marks", "digits"}
