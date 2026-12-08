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

One run on 2026-12-08: 100 stored searches over 65 targets (`targets.toml`), on a free account.
`check` printed 4,791 candidates. Almost all are noise: the two languages return different
content, and a number on a page is often not the number a field is about. Reading them against
the stored pages by hand left eight parser bugs. Each count below is over the stored searches.

| API | Field | What the JSON has | Count |
| --- | --- | --- | --- |
| Google Search, weather box, desktop | `forecast[].temperature.high`, `.low` | Both units joined: `"2781°"` for 27° (81 is the hidden Fahrenheit value) | 128 of 128 values in 8 searches (Arabic, Hebrew, Persian, Urdu); English twin 16 of 16 right |
| Google Search, weather box, mobile | every temperature string | Starts with an invisible U+202A | 41 of 41 strings in each of 2 searches; English twin 0 of 41 |
| Google Search, stock box | market cap in `table` | `6.48` for 6.48 trillion written "ترليون"; English twin `6480000000000` | 2 of 2; "مليار" (billion) is read right, 2 of 2 |
| Google Search, organic results | `date` | Missing, left inside `displayed_link`, when the relative date has no digit ("לפני שנה") | 7 of 7 in 6 searches; dates with a digit split 10 of 10 |
| Google Finance | `financials[].results[].period_type` | "فترة" or "תקופה" (the word "period") for every result, never Quarterly or Annual | 198 of 198 in 3 Arabic searches, 73 of 73 in 1 Hebrew search |
| Google Shopping | `alternative_price.currency` | A lone U+200F, or the amount in Arabic-Indic digits | 84 of 84 in 5 searches; English twins 15 of 15 right |
| Google Shopping, Amazon Search | `price`, `old_price` | Start with an invisible U+200F; `extracted_price` is right | Shopping 200 of 200 prices; Amazon 118 of 118 |
| Google Play Product | `about_this_app`, `updated_on`, `what_s_new`, `product_info.downloads`, three `developer_contact` keys | The key itself is translated (`מידע_על_האפליקציה_הזו`) | 3 of 3 searches in Hebrew and Arabic |

Seen once, so not counted above: a local result whose `price` is its address line ("Le Mall")
on an Arabic page that shows no price.

Read right in both languages: YouTube view counts written with Arabic and Hebrew magnitude
words, the currency converter, Google News `iso_date`, Shopping `extracted_price` and ratings
written in Arabic-Indic digits, Hotels prices, Maps ratings, review counts and hours.

Looked like bugs and are not: Google Events returning the same result for both languages (`hl`
and `gl` are not documented for that engine), Google Jobs refusing `gl=il` (a documented
limit), knowledge-graph keys in Arabic (the keys follow the page by design), and blocks missing
from the Arabic or Hebrew JSON that are also missing from the page (`filters`, `read_more_link`,
`related_searches`).

`data/`, `runs/` and `findings/` are not in the repository.

## Reports

Reported on SerpApi's public roadmap on 2026-12-08:

- [(Google Search API) `forecast` temperatures of the weather `answer_box` join both units on right-to-left interfaces: "2781°" for 27°](https://github.com/serpapi/public-roadmap/issues/4756)
- [(Google Search API) Market cap in the `table` of the finance `answer_box` is 6.48 when Google writes 6.48 trillion in Arabic ("ترليون")](https://github.com/serpapi/public-roadmap/issues/4757)
- [(Google Finance API) `period_type` of `financials` is "فترة" in Arabic and "תקופה" in Hebrew, never Quarterly or Annual](https://github.com/serpapi/public-roadmap/issues/4758)
- [(Google Shopping API) `alternative_price.currency` is an invisible mark, or the amount, on Hebrew and Arabic pages](https://github.com/serpapi/public-roadmap/issues/4759)
- [(Google Search API) `date` of an organic result stays inside `displayed_link` when Google writes it without a digit ("לפני שנה", "قبل سنة واحدة")](https://github.com/serpapi/public-roadmap/issues/4760)
- [(Google Search API) Every temperature of the weather `answer_box` starts with an invisible U+202A on mobile, in Arabic and Hebrew](https://github.com/serpapi/public-roadmap/issues/4761)
