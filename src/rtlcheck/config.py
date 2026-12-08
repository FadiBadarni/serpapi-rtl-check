"""Settings from config/settings.toml and targets from targets.toml."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

SETTINGS_FILE = Path("config") / "settings.toml"
TARGETS_FILE = Path("targets.toml")
ENGLISH = "en"
# Right-to-left labels: Arabic, Hebrew, Persian, Urdu.
RTL_LANGS = ("ar", "he", "fa", "ur")
# Set by the tool or never sent: the key is added by the client, and async or another output
# format would not return the parsed JSON this tool stores.
_RESERVED = frozenset({"api_key", "engine", "async", "output"})
_ID = re.compile(r"[a-z0-9][a-z0-9-]*")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    monthly_cap: int
    timeout_seconds: float
    max_page_bytes: int


@dataclass(frozen=True)
class Target:
    id: str
    engine: str
    params: dict[str, str]  # shared by every search of the target
    # "ar" or "he", and "en" for a twin -> the language parameter's value
    langs: dict[str, str]
    lang_param: str
    notes: str

    @property
    def rtl_lang(self) -> str:
        return next(lang for lang in self.langs if lang != ENGLISH)

    @property
    def is_twin(self) -> bool:
        """An English twin is searched too; a single-language target gets the page checks only."""
        return ENGLISH in self.langs

    @property
    def search_order(self) -> tuple[str, ...]:
        """Arabic or Hebrew first: if a run stops after it, it still feeds the page checks."""
        return (self.rtl_lang, ENGLISH) if self.is_twin else (self.rtl_lang,)

    def search_params(self, lang: str) -> dict[str, str]:
        return {**self.params, self.lang_param: self.langs[lang]}


def _read(path: Path) -> dict[str, object]:
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except FileNotFoundError as exc:
        raise ConfigError(f"{path} is missing") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: {exc}") from exc


def _positive(raw: dict[str, object], key: str, default: int) -> int:
    value = raw.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ConfigError(f"settings: {key} must be a whole number above 0")
    return value


def load_settings(root: Path) -> Settings:
    raw = _read(root / SETTINGS_FILE)
    return Settings(
        monthly_cap=_positive(raw, "monthly_cap", 240),
        timeout_seconds=float(_positive(raw, "timeout_seconds", 60)),
        max_page_bytes=_positive(raw, "max_page_bytes", 8_000_000),
    )


def _strings(table: object, where: str) -> dict[str, str]:
    if not isinstance(table, dict):
        raise ConfigError(f"{where} must be a table")
    out: dict[str, str] = {}
    for key, value in table.items():
        if isinstance(value, bool):
            out[str(key)] = "true" if value else "false"
        elif isinstance(value, str | int | float):
            out[str(key)] = str(value)
        else:
            raise ConfigError(f"{where}.{key} must be a string or a number")
    return out


def _target(raw: object, seen: set[str]) -> Target:
    if not isinstance(raw, dict):
        raise ConfigError("each [[target]] must be a table")
    tid = raw.get("id")
    if not isinstance(tid, str) or not _ID.fullmatch(tid):
        raise ConfigError(f"target id {tid!r}: use lowercase letters, digits and dashes")
    if tid in seen:
        raise ConfigError(f"target id {tid!r} is used twice")
    engine = raw.get("engine")
    if not isinstance(engine, str) or not engine:
        raise ConfigError(f"{tid}: engine is missing")
    lang_param = raw.get("lang_param", "hl")
    if not isinstance(lang_param, str) or not lang_param:
        raise ConfigError(f"{tid}: lang_param must be a parameter name")
    params = _strings(raw.get("params", {}), f"{tid}.params")
    langs = _strings(raw.get("langs"), f"{tid}.langs")
    rtl = [lang for lang in langs if lang in RTL_LANGS]
    if len(rtl) != 1 or set(langs) - {ENGLISH, *rtl}:
        raise ConfigError(
            f"{tid}: langs must hold one of {', '.join(RTL_LANGS)}, and en for a twin"
        )
    clash = (_RESERVED | {lang_param}) & set(params)
    if clash:
        raise ConfigError(f"{tid}: params may not set {', '.join(sorted(clash))}")
    notes = raw.get("notes", "")
    seen.add(tid)
    return Target(tid, engine, params, langs, lang_param, notes if isinstance(notes, str) else "")


def load_targets(root: Path) -> list[Target]:
    raw = _read(root / TARGETS_FILE).get("target", [])
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"{TARGETS_FILE} has no [[target]] entries")
    seen: set[str] = set()
    return [_target(item, seen) for item in raw]


def pick(targets: list[Target], target_id: str) -> Target:
    for target in targets:
        if target.id == target_id:
            return target
    raise ConfigError(f"no target {target_id!r} in {TARGETS_FILE}")
