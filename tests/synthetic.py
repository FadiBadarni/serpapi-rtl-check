"""SYNTHETIC test data: SerpApi-shaped results and pages written by hand for these tests.

None of it came from a search. The values are invented so that each check fires once on the
Arabic side; the English side is the twin. FakeSerpApi answers like the API for MockTransport.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from rtlcheck.client import SerpApi
from rtlcheck.config import Settings, Target

FAKE_KEY = "synthetic-test-key-0123456789abcdef"
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
SETTINGS = Settings(monthly_cap=240, timeout_seconds=5.0, max_page_bytes=1_000_000)


def target(tid: str = "synthetic-weather", twin: bool = True) -> Target:
    langs = {"en": "en", "ar": "ar"} if twin else {"ar": "ar"}
    return Target(tid, "google", {"q": "synthetic", "gl": "sa"}, langs, "hl", "")


def _metadata(search_id: str, status: str = "Success") -> dict[str, object]:
    return {
        "id": search_id,
        "status": status,
        "json_endpoint": f"https://serpapi.com/searches/s/{search_id}.json",
        "raw_html_file": f"https://serpapi.com/searches/s/{search_id}.html",
    }


def en_response(search_id: str = "synthetic-en") -> dict[str, object]:
    return {
        "search_metadata": _metadata(search_id),
        "search_parameters": {"engine": "google", "q": "synthetic", "hl": "en"},
        "answer_box": {"location": "Riyadh", "humidity": 40, "precipitation": "0%", "rating": 4.5},
        "videos": [{"title": "Synthetic video", "views": 1200}],
        "news": [{"title": "Synthetic story", "date": "Dec 5, 2026"}],
    }


def ar_response(search_id: str = "synthetic-ar", status: str = "Success") -> dict[str, object]:
    return {
        "search_metadata": _metadata(search_id, status),
        "search_parameters": {"engine": "google", "q": "synthetic", "hl": "ar"},
        # twin: no precipitation; humidity a string (numerals too); a mark (marks);
        # rating 45 for a page 4.5 (digits); views 1 for a page 1.2 thousand (words, digits)
        "answer_box": {"location": "\u200fالرياض", "humidity": "٤٠", "rating": 45},
        "videos": [{"title": "فيديو تجريبي", "views": 1}],
        "news": [{"title": "خبر تجريبي", "date": "قبل 3 أيام"}],  # dates
        "serpapi_pagination": {
            "next": f"https://serpapi.com/search.json?api_key={FAKE_KEY}&engine=google&q=x"
        },
    }


EN_PAGE = """<html><head><title>synthetic</title></head><body>
<div>Riyadh</div><div>Humidity: 40%</div><div>Precipitation: 0%</div><div>Rating 4.5</div>
<div>Synthetic video</div><div>1.2K views</div>
<div>Synthetic story</div><div>Dec 5, 2026</div>
</body></html>"""

AR_PAGE = f"""<html><head><title>synthetic</title></head><body>
<div>الرياض</div><div>الرطوبة: ٤٠٪</div><div>التقييم ٤٫٥</div>
<div>فيديو تجريبي</div><div>١٫٢ <span>ألف</span> مشاهدة</div>
<div>خبر تجريبي</div><div>قبل 3 أيام</div>
<a href="/search?api_key={FAKE_KEY}&amp;q=x">التالي</a>
</body></html>"""


class FakeSerpApi:
    """Answers account, search and page requests like SerpApi, from the synthetic data above.
    `replies` overrides the next search replies in order; `page_needs_key` answers a page
    request without the key with 401; `page_moved` redirects page requests to another host;
    `unreachable` fails every search like a dropped line."""

    def __init__(
        self,
        searches_left: int = 100,
        page_needs_key: bool = False,
        page_moved: bool = False,
        unreachable: bool = False,
    ) -> None:
        self.searches_left = searches_left
        self.page_needs_key = page_needs_key
        self.page_moved = page_moved
        self.unreachable = unreachable
        self.replies: list[httpx.Response] = []
        self.requests: list[httpx.Request] = []

    def count(self, path: str) -> int:
        return sum(r.url.path == path for r in self.requests)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, params = request.url.path, request.url.params
        if path == "/account.json":
            return httpx.Response(
                200,
                json={"api_key": params.get("api_key"), "total_searches_left": self.searches_left},
            )
        if path == "/search.json":
            if self.unreachable:
                raise httpx.ConnectError(f"cannot reach {request.url}")
            if self.replies:
                return self.replies.pop(0)
            data = en_response() if params.get("hl") == "en" else ar_response()
            return httpx.Response(200, json=data)
        if path.endswith(".html"):
            if self.page_moved and request.url.host == "serpapi.com":
                return httpx.Response(302, headers={"Location": f"https://files.example{path}"})
            if self.page_needs_key and params.get("api_key") != FAKE_KEY:
                return httpx.Response(401, json={"error": "Invalid API key."})
            return httpx.Response(200, text=EN_PAGE if "-en" in path else AR_PAGE)
        return httpx.Response(404, json={"error": "not found"})


def api(fake: FakeSerpApi) -> SerpApi:
    return SerpApi(FAKE_KEY, 5.0, 1_000_000, transport=httpx.MockTransport(fake))
