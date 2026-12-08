# SerpApi facts this tool relies on

Read from SerpApi's public docs on 2026-12-08. Two points are not in the docs; they are marked
**not in the docs** with what the code does about them.

## Search

Source: https://serpapi.com/search-api

- Endpoint: the page gives `https://serpapi.com/search?engine=google`; the docs' own result links
  (`serpapi_knowledge_graph_search_link`, `place_id_search`) use `https://serpapi.com/search.json`,
  which is what the tool calls. `api_key` is a required parameter. `output` defaults to `json`.
- `search_metadata` holds `id`, `status`, `json_endpoint`, `created_at`, `processed_at`,
  `raw_html_file` and `total_time_taken`. `raw_html_file` has the form
  `https://serpapi.com/searches/<hash>/<id>.html`.
- "A search status is accessible through `search_metadata.status`. It flows this way:
  Processing -> Success || Error. If a search has failed, `error` will contain an error message."
- `no_cache`: "A cache is served only if the query and all parameters are exactly the same.
  Cache expires after 1h. Cached searches are free, and are not counted towards your searches
  per month." It should not be combined with `async`. The same text is on the engine pages
  below. The tool leaves `no_cache` unset, so a repeat within the hour is free.
- `hl` is the language and `gl` the country; `google_domain` the Google domain.

## Status and errors

Source: https://serpapi.com/api-status-and-error-codes

- 401: no valid key. 429: "exceeds the hourly throughput limit OR your account has run out of
  searches" (example error: "Your account has run out of searches."). 400 bad request, 403
  forbidden, 404, 410 search expired from the archive, 500 and 503 server errors.
- Statuses: Success, Processing, Queued, Error.
- A search with empty results is still `Success` and carries a top-level `error`, e.g. "Google
  hasn't returned any results for this query." The tool stores such a response and notes the
  error.

The tool stops a run on 429, on a quota or rate-limit message, on 401 or 403, and when no reply
comes back. It never retries a search.

## Account

Source: https://serpapi.com/account-api

- `GET https://serpapi.com/account.json?api_key=...`. "Account API is free of charge, and using it
  will not be counted toward your monthly quota."
- Reply fields include `total_searches_left`, `plan_searches_left`, `searches_per_month`,
  `this_month_usage`, `plan_renewal_date`, `this_hour_searches`, `account_rate_limit_per_hour`.
- The example reply echoes `api_key`. The tool reads `total_searches_left` (else
  `plan_searches_left`) and keeps nothing else.
- The plan's month runs to `plan_renewal_date`, not the calendar month. The tool's cap counts
  the calendar month (UTC) from its own ledger; the account check before each run covers the
  plan's real remainder.

## Search archive

Source: https://serpapi.com/search-archive-api

- `GET https://serpapi.com/searches/{search_id}.json?api_key=...`; `output` can be `json` or
  `html`; available "up to 31 days after the search has been completed". The tool does not use
  it.

## Not in the docs

- **How a cached result is marked.** The API docs pages above do not name a marker. SerpApi's
  own Python client README (https://github.com/serpapi/google-search-results-python) waits for
  `search_metadata.status` matching `Cached|Success`. The tool records `cached: true` in the
  ledger when the status is `Cached`, and leaves such lines out of the monthly count. To confirm
  on the first live fetch.
- **Whether `raw_html_file` needs the key.** Not stated. The tool asks for the page without the
  key first and adds it only after a 401 or 403, only on `https://serpapi.com`, and follows a
  redirect if the page is served from elsewhere. The key is stripped from everything written
  either way. To confirm on the first live fetch.

## Engines and parameters used in targets.toml

Sources: https://serpapi.com/google-maps-api , https://serpapi.com/google-shopping-api ,
https://serpapi.com/youtube-search-api , https://serpapi.com/google-news-api ,
https://serpapi.com/google-jobs-api , https://serpapi.com/google-play-api ,
https://serpapi.com/google-languages

| engine | query | other parameters documented |
| --- | --- | --- |
| `google_maps` | `q` | `type` (required, `search`), `ll` (`@lat,lng,zoom`), `hl`, `gl`, `google_domain` |
| `google_shopping` | `q` | `location`, `hl`, `gl`, `google_domain` |
| `youtube` | `search_query` | `hl`, `gl` |
| `google_news` | `q` | `hl`, `gl` |
| `google_jobs` | `q` | `location`, `hl`, `gl`, `google_domain` |
| `google_play` | `q` | `hl`, `gl`, `apps_category` |

The Google languages list has `ar` for Arabic and both `iw` and `he` for Hebrew.
