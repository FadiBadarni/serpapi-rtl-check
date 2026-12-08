"""The same item in both results: parsed values that differ between the two languages.

Items in a list block are paired by the first of MATCH_KEYS both have (a link without its
tracking and language parameters), then by title. Objects outside lists pair by their key.
"""

from __future__ import annotations

from decimal import Decimal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from rtlcheck.candidate import Candidate
from rtlcheck.chars import fold, strip_marks
from rtlcheck.jsonpath import PAGINATION_BLOCKS, SERPAPI_BLOCKS, Steps, format_path
from rtlcheck.numbers import as_decimal

MATCH_KEYS = ("product_id", "place_id", "job_id", "video_id", "link", "title")
_LINK_NOISE = frozenset({"hl", "gl", "ved", "sa", "usg", "opi", "pp"})
_SKIP_PARTS = ("link", "thumbnail", "token", "position")
# Two pages fetched seconds apart differ a little (views, live prices); that is not a candidate.
MIN_RATIO = Decimal("1.5")
_ABSENT = object()


def _skipped(key: str) -> bool:
    return key == "id" or key.endswith("_id") or any(part in key for part in _SKIP_PARTS)


def normal_link(url: str) -> str:
    parts = urlsplit(url)
    kept = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in _LINK_NOISE
    ]
    return urlunsplit(parts._replace(query=urlencode(kept)))


def _identity(item: object, key: str) -> str | None:
    value = item.get(key) if isinstance(item, dict) else None
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str) or not value.strip():
        return None
    if key == "link":
        return normal_link(value)
    return fold(value) if key == "title" else value


def match_items(en: list[object], rtl: list[object]) -> list[tuple[int, int, str]]:
    """(English index, other index, the key that paired them); an item is in one pair at most.
    Keys are tried in order over all items, so an id pairs before a title can."""
    pairs: list[tuple[int, int, str]] = []
    used_en: set[int] = set()
    used_rtl: set[int] = set()
    for key in MATCH_KEYS:
        index: dict[str, int] = {}
        for i, item in enumerate(en):
            if i not in used_en and (ident := _identity(item, key)) is not None:
                index.setdefault(ident, i)
        for j, item in enumerate(rtl):
            ident = _identity(item, key) if j not in used_rtl else None
            mate = index.get(ident) if ident is not None else None
            if mate is not None and mate not in used_en:
                pairs.append((mate, j, key))
                used_en.add(mate)
                used_rtl.add(j)
    return sorted(pairs, key=lambda p: p[1])


def _visible(text: str) -> bool:
    return bool(strip_marks(text).strip())


class _Compare:
    def __init__(self, target: str, lang: str) -> None:
        self.target, self.lang = target, lang
        self.found: list[Candidate] = []

    def _add(self, kind: str, rtl_at: Steps, value: object, evidence: str) -> None:
        path = format_path(rtl_at)
        self.found.append(Candidate(self.target, self.lang, "values", kind, path, value, evidence))

    def objects(self, en: dict[str, object], rtl: dict[str, object], at: tuple[Steps, Steps],
                how: str) -> None:  # fmt: skip
        en_at, rtl_at = at
        for key in dict.fromkeys([*en, *rtl]):
            if _skipped(key) or (not en_at and key in SERPAPI_BLOCKS | PAGINATION_BLOCKS):
                continue
            here = ((*en_at, key), (*rtl_at, key))
            a, b = en.get(key, _ABSENT), rtl.get(key, _ABSENT)
            if isinstance(a, dict) and isinstance(b, dict):
                self.objects(a, b, here, how)
            elif isinstance(a, list) and isinstance(b, list):
                for i, j, matched in match_items(a, b):
                    pair = ((*here[0], i), (*here[1], j))
                    item_a, item_b = a[i], b[j]
                    if isinstance(item_a, dict) and isinstance(item_b, dict):
                        self.objects(item_a, item_b, pair, f"paired by {matched}")
            else:
                self.leaf(a, b, here, how)

    def leaf(self, a: object, b: object, at: tuple[Steps, Steps], how: str) -> None:
        en_path = format_path(at[0])
        shown = None if b is _ABSENT else b
        na = as_decimal(a) if a is not _ABSENT else None
        nb = as_decimal(b) if b is not _ABSENT else None
        if na is not None and nb is not None:
            low, high = sorted((na, nb))
            if high and (not low or high / low >= MIN_RATIO):
                self._add("number", at[1], shown, f"en has {a!r} at {en_path} ({how})")
        elif na is not None or nb is not None:
            kind = "missing" if _ABSENT in (a, b) else "type"
            en_side = "nothing" if a is _ABSENT else repr(a)
            self._add(kind, at[1], shown, f"en has {en_side} at {en_path} ({how})")
        elif isinstance(a, str) and isinstance(b, str) and _visible(a) and not _visible(b):
            self._add("blank", at[1], shown, f"en has {a!r} at {en_path} ({how})")


def check_values(target: str, lang: str, en: object, rtl: object) -> list[Candidate]:
    """For each pair: a number on one side and a different number (by a ratio of 1.5 or more),
    a string or nothing on the other; and a string that is empty or only marks on the Arabic or
    Hebrew side where English has text. Link, thumbnail, token, id and position keys are left
    out; lists of plain values are not compared."""
    if not isinstance(en, dict) or not isinstance(rtl, dict):
        return []
    compare = _Compare(target, lang)
    compare.objects(en, rtl, ((), ()), "same path")
    return compare.found
