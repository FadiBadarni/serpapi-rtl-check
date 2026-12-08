# serpapi-rtl-check

Checks SerpApi's parsed JSON for Arabic and Hebrew result pages. It makes no model calls: every
check is a plain comparison, and every hit is a candidate for a person to confirm against the
stored page. The tool never calls a hit a bug.

## Two ideas

1. **Language twin.** Each target is searched twice with the same engine, query, country and
   domain; only the language parameter differs (English, then Arabic or Hebrew). The English
   result is the yardstick for what the parser can extract from that page layout, so the tool
   lists blocks and keys the English JSON has and the other lacks, and values whose type changed
   (a number in English, a string or null in the other). The `values` check pairs the same item
   in both results (by product, place, job or video id, link, then title) and lists numbers that
   differ by a ratio of 1.5 or more, a number on one side only, and a string that is empty or
   only marks where English has text.
2. **Page checks.** The Arabic or Hebrew JSON is read against its own page text. A target with
   only a right-to-left language (`ar`, `he`, `fa` or `ur`, e.g. `langs = { ar = "ar" }`)
   takes one search and gets these
   checks alone:
   - `marks`: direction and invisible characters left inside string values (U+200E, U+200F,
     U+061C, U+202A-U+202E, U+2066-U+2069, U+200B-U+200D, U+FEFF, and a no-break space at an
     edge).
   - `digits`: numbers in the JSON that are not on the page once Arabic-Indic and Persian digits
     and grouping marks are normalised; flagged when the page has the value times or divided by
     10, 100 or 1000, a form with more digits than the JSON kept, or two page numbers side by
     side run together into one value (`joined`).
   - `words`: counts written with a magnitude word (ألف, مليون, אלף, מיליון, K, M, B ...) where
     the JSON holds the unscaled number.
   - `numerals`: string values that are only a number in Arabic-Indic or Persian digits, where
     the English twin has a parsed number at the same path.
   - `dates`: relative dates (قبل 3 أيام, אתמול ...) where the English twin has a parsed date or a
     `detected_extensions` entry.

## Commands

```
uv run rtlcheck plan
uv run rtlcheck fetch --max N [--only ID] [--refetch ID]
uv run rtlcheck check [--only ID]
uv run rtlcheck show ID LANG PATH
```

- `plan` lists the targets in `targets.toml`, how many searches a full fetch needs, how many are
  stored, and this month's ledger count against the cap. No network.
- `fetch` searches what is not stored yet and saves `response.json`, `page.html` and `page.txt`
  under `data/<target>/<lang>/`, with one ledger line per search in `runs/ledger.jsonl`.
- `check` runs the twin comparison and the page checks on stored data, writes
  `findings/candidates.jsonl` and prints a table. No network.
- `show` prints one JSON value (raw and escaped) and the page text around its nearest match.
  No network.

The key is read from `SERPAPI_API_KEY`, else from `.env`. It is never printed, logged or stored;
`api_key` is stripped from everything written to disk.

## Budget guard

- `--max` is required and is a hard stop on searches in one run. A run takes whole targets, so
  it never spends one search of a twin it cannot finish.
- A monthly cap (`monthly_cap` in `config/settings.toml`, default 240) is counted from the
  ledger for the current calendar month (UTC); a run that would pass it is refused.
- Before the first search, the free account endpoint is read, and the run is refused if the
  account has fewer searches left than the run needs.
- The run stops on the first rate-limit or quota error, and on an invalid key.
- A stored search is never fetched again unless `--refetch ID` names its target.

API facts the code relies on, with sources: [docs/api-notes.md](docs/api-notes.md).

## Findings

None yet.
