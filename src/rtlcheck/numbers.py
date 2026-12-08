"""Numbers as a page writes them: any digits, grouping marks, and an optional magnitude word."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from rtlcheck.chars import ascii_digits

MAGNITUDES: dict[str, int] = {
    "ألف": 1_000,
    "آلاف": 1_000,
    "مليون": 1_000_000,
    "مليار": 1_000_000_000,
    "אלף": 1_000,
    "אלפי": 1_000,
    "מיליון": 1_000_000,
    "מיליארד": 1_000_000_000,
    "K": 1_000,
    "M": 1_000_000,
    "B": 1_000_000_000,
}

_SEPS = ".,'\u2019"
_SPACES = " \u00a0\u202f"
# Digits, then groups after a dot, comma or apostrophe, or after a space when exactly three
# digits follow. Runs on ascii_digits text, so Arabic-Indic and Persian digits are 0-9 here.
_TOKEN = re.compile(rf"[0-9]+(?:(?:[{_SEPS}]|[{_SPACES}](?=[0-9]{{3}}(?![0-9])))[0-9]+)*")
_SPLIT = re.compile(rf"[{_SEPS}{_SPACES}]")
_WORDS = "|".join(sorted(MAGNITUDES, key=len, reverse=True))
# The word must end there: "5 Kg" is not five thousand.
_WORD = re.compile(rf"\s?({_WORDS})(?![^\W\d_])")
_LONGEST_CUT = 20  # digits; longer runs (ids, phone numbers) get no shortened forms


@dataclass(frozen=True)
class PageNumber:
    text: str  # as the page writes it: its own digits, and the magnitude word if any
    base: frozenset[Decimal]  # the readings of the digits alone
    scale: int  # 1, or the magnitude word's factor
    lead: Decimal | None  # the first group of a grouped number: "1,234" -> 1
    start: int = 0  # where the digits start and end in the text that was read
    end: int = 0

    @property
    def scaled(self) -> frozenset[Decimal]:
        return frozenset(b * self.scale for b in self.base)

    @property
    def readings(self) -> frozenset[Decimal]:
        return self.base | self.scaled


def _grouped(parts: list[str]) -> bool:
    """Thousands grouping: one to three digits, then groups of exactly three."""
    return len(parts) > 1 and 1 <= len(parts[0]) <= 3 and all(len(p) == 3 for p in parts[1:])


def _readings(token: str) -> frozenset[Decimal]:
    """Every value the token can mean: every separator as grouping, or the last dot or comma as
    the decimal mark. A space-grouped run also stands for each of its pieces, and a token that
    fits neither reading (a dotted date) for each of its parts."""
    parts = _SPLIT.split(token)
    seps = _SPLIT.findall(token)
    if not seps:
        return frozenset({Decimal(token)})
    out: set[Decimal] = set()
    if _grouped(parts):
        out.add(Decimal("".join(parts)))
    if seps[-1] in ".," and (len(parts) == 2 or _grouped(parts[:-1])):
        out.add(Decimal("".join(parts[:-1]) + "." + parts[-1]))
    if any(s in _SPACES for s in seps):
        for piece in re.split(f"[{_SPACES}]", token):
            out |= _readings(piece)
    return frozenset(out or {Decimal(p) for p in parts})


def page_numbers(text: str) -> list[PageNumber]:
    plain = ascii_digits(text)  # one character for one, so offsets still point into text
    found: list[PageNumber] = []
    for m in _TOKEN.finditer(plain):
        word = _WORD.match(plain, m.end())
        groups = _SPLIT.split(m.group())
        found.append(
            PageNumber(
                text=text[m.start() : word.end() if word else m.end()],
                base=_readings(m.group()),
                scale=MAGNITUDES[word.group(1)] if word else 1,
                lead=Decimal(groups[0]) if _grouped(groups) else None,
                start=m.start(),
                end=m.end(),
            )
        )
    return found


def cut(value: Decimal, places: int, rounding: str = ROUND_DOWN) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=rounding)


def places(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def shorter_forms(number: PageNumber) -> frozenset[Decimal]:
    """Values that keep fewer digits than the page wrote: the first group of a grouped number,
    and each decimal reading cut or rounded to fewer places."""
    out: set[Decimal] = set()
    if number.lead is not None:
        out.add(number.lead)
    for reading in number.base:
        if len(reading.as_tuple().digits) > _LONGEST_CUT:
            continue
        for keep in range(places(reading)):
            out.add(cut(reading, keep))
            out.add(cut(reading, keep, ROUND_HALF_UP))
    return frozenset(out) - number.readings


def as_decimal(value: object) -> Decimal | None:
    """A JSON number as a Decimal, sign dropped: pages write minus signs in many ways."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(abs(value))
    if isinstance(value, float) and math.isfinite(value):
        return Decimal(repr(abs(value)))
    return None
