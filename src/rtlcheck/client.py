"""SerpApi over HTTP: the account's searches left, one search, and the raw page behind it.

No retries: every search sent can be billed. Every error text passes the redactor, so the key
never reaches a message, a log line or a file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

import httpx

from rtlcheck.secret import Redactor

BASE = "https://serpapi.com"
HOST = "serpapi.com"
SEARCH_URL = f"{BASE}/search.json"
ACCOUNT_URL = f"{BASE}/account.json"
DONE = frozenset({"Success", "Cached"})
# 429 is SerpApi's code for both the hourly limit and an account out of searches.
_QUOTA_TEXT = re.compile(r"run out of searches|rate limit|throughput|too many requests", re.I)


class ApiError(Exception):
    pass


@dataclass(frozen=True)
class SearchReply:
    http_status: int | None  # None: no HTTP response came back
    data: dict[str, object] | None
    error: str | None

    @property
    def metadata(self) -> dict[str, object]:
        meta = self.data.get("search_metadata") if self.data else None
        return meta if isinstance(meta, dict) else {}

    @property
    def search_id(self) -> str | None:
        value = self.metadata.get("id")
        return value if isinstance(value, str) else None

    @property
    def status(self) -> str | None:
        value = self.metadata.get("status")
        return value if isinstance(value, str) else None

    @property
    def cached(self) -> bool:
        # SerpApi's API docs do not name a cache marker; its own client library waits for
        # search_metadata.status "Cached" or "Success". See docs/api-notes.md.
        return self.status == "Cached"

    @property
    def ok(self) -> bool:
        return self.http_status == 200 and self.data is not None and self.status in DONE

    @property
    def stop_reason(self) -> str | None:
        """Why no further search should be sent, or None."""
        if self.http_status is None:
            return "no response came back, so it is unknown whether the search was billed"
        if self.http_status == 429 or _QUOTA_TEXT.search(self.error or ""):
            return "SerpApi reports a rate limit or an account out of searches"
        if self.http_status in (401, 403):
            return "SerpApi refused the key"
        return None


class Api(Protocol):
    def searches_left(self) -> int: ...

    def search(self, engine: str, params: dict[str, str]) -> SearchReply: ...

    def page(self, url: str) -> str: ...


def _json_object(resp: httpx.Response) -> dict[str, object] | None:
    try:
        data: object = resp.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


class SerpApi:
    def __init__(
        self,
        key: str,
        timeout: float,
        max_page_bytes: int,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._key = key
        self._redact = Redactor(key)
        self._max_page_bytes = max_page_bytes
        self._http = httpx.Client(
            timeout=timeout,
            transport=transport,
            headers={"User-Agent": "serpapi-rtl-check"},
            follow_redirects=False,
        )

    def _error(self, text: str) -> str:
        return self._redact(text)[:300]

    def searches_left(self) -> int:
        """From the account endpoint, which the docs say is free. Its reply echoes the key, so
        nothing of it is kept but the count."""
        try:
            resp = self._http.get(ACCOUNT_URL, params={"api_key": self._key})
        except httpx.HTTPError as exc:
            raise ApiError(
                self._error(f"the account endpoint failed: {type(exc).__name__}")
            ) from None
        data = _json_object(resp)
        if resp.status_code != 200 or data is None:
            detail = str(data.get("error", "")) if data else ""
            raise ApiError(
                self._error(f"the account endpoint said HTTP {resp.status_code} {detail}")
            )
        for field in ("total_searches_left", "plan_searches_left"):
            value = data.get(field)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        raise ApiError("the account reply has no total_searches_left")

    def search(self, engine: str, params: dict[str, str]) -> SearchReply:
        query = {"engine": engine, **params, "api_key": self._key}
        try:
            resp = self._http.get(SEARCH_URL, params=query)
        except httpx.HTTPError as exc:
            return SearchReply(None, None, self._error(f"{type(exc).__name__}"))
        data = _json_object(resp)
        if data is None:
            return SearchReply(
                resp.status_code, None, self._error("the reply is not a JSON object")
            )
        error = data.get("error")
        return SearchReply(resp.status_code, data, self._error(str(error)) if error else None)

    def page(self, url: str) -> str:
        """The raw HTML at search_metadata.raw_html_file. The docs do not say whether it needs the
        key, so it is asked for without it first, and with it only after a 401 or 403."""
        parsed = httpx.URL(url)
        if parsed.scheme != "https" or parsed.host != HOST:
            raise ApiError(
                self._error(f"raw_html_file is not an https link on {HOST}: {url[:120]}")
            )
        try:
            # The page may be served from another host; a redirect never carries the key on.
            resp = self._http.get(parsed, follow_redirects=True)
            if resp.status_code in (401, 403):
                keyed = {"api_key": self._key}
                resp = self._http.get(parsed, params=keyed, follow_redirects=True)
        except httpx.HTTPError as exc:
            raise ApiError(self._error(f"the page fetch failed: {type(exc).__name__}")) from None
        if resp.status_code != 200:
            raise ApiError(self._error(f"the page fetch said HTTP {resp.status_code}"))
        if len(resp.content) > self._max_page_bytes:
            raise ApiError(f"the page is over {self._max_page_bytes} bytes")
        return resp.text
