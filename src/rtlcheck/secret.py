"""The API key: where it is read from, and how it is kept out of everything written down."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

ENV_VAR = "SERPAPI_API_KEY"
REDACTED = "[redacted]"
_VALUE = r"[^&#\s\"'<>\\]*"
# "?api_key=K&q=x" keeps its "?"; "&api_key=K", "?api_key=K" and "&amp;api_key=K" go whole.
_FIRST_PARAM = re.compile(rf"\?api_key={_VALUE}&(?:amp;)?")
_ANY_PARAM = re.compile(rf"(?:&amp;|[?&;])api_key={_VALUE}")


class MissingKey(Exception):
    pass


def _from_env_file(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return ""
    for line in lines:
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and name.strip() == ENV_VAR:
            return value.strip().strip("\"'")
    return ""


def load_key(root: Path, environ: Mapping[str, str]) -> str:
    key = environ.get(ENV_VAR, "").strip() or _from_env_file(root / ".env")
    if not key:
        raise MissingKey(f"set {ENV_VAR}, or put {ENV_VAR}=... in .env")
    return key


def strip_key_params(text: str) -> str:
    return _ANY_PARAM.sub("", _FIRST_PARAM.sub("?", text))


def drop_key_fields(value: object) -> object:
    """A copy of a JSON value with every api_key field removed and stripped from every URL."""
    if isinstance(value, dict):
        return {k: drop_key_fields(v) for k, v in value.items() if k != "api_key"}
    if isinstance(value, list):
        return [drop_key_fields(v) for v in value]
    if isinstance(value, str):
        return strip_key_params(value)
    return value


class Redactor:
    """Applied to every text the tool writes or prints that could hold the key."""

    def __init__(self, key: str = "") -> None:
        self._key = key

    def __call__(self, text: str) -> str:
        text = strip_key_params(text)
        return text.replace(self._key, REDACTED) if self._key else text
