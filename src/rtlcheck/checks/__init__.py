"""The twin comparison and the page checks, run on one target's stored results."""

from __future__ import annotations

from rtlcheck.candidate import Candidate
from rtlcheck.checks.dates import check_dates
from rtlcheck.checks.digits import check_digits
from rtlcheck.checks.marks import check_marks
from rtlcheck.checks.numerals import check_numerals
from rtlcheck.checks.twin import check_twin
from rtlcheck.checks.values import check_values
from rtlcheck.checks.words import check_words

CHECKS = ("twin", "values", "marks", "digits", "words", "numerals", "dates")


def run_checks(
    target: str, lang: str, rtl: object, page_text: str | None, en: object | None
) -> list[Candidate]:
    """Every check the stored data allows: the page checks need the page text, the twin checks
    need the English result."""
    found: list[Candidate] = []
    if en is not None:
        found += check_twin(target, lang, en, rtl)
        found += check_values(target, lang, en, rtl)
    found += check_marks(target, lang, rtl)
    if page_text is not None:
        found += check_digits(target, lang, rtl, page_text)
        found += check_words(target, lang, rtl, page_text)
    if en is not None:
        found += check_numerals(target, lang, en, rtl)
        found += check_dates(target, lang, en, rtl)
    return found
