# Workspace Stage 1: Prices Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `data/prices.json` holds about a year of real daily open/high/low/close for every watched company (Tiingo, once), kept current by Finnhub's quote each check, with every day tagged by its source.

**Architecture:** `sources/prices.py` (Finnhub, exists) learns to save `o`, `h`, `l` and `src`. A new `sources/tiingo_prices.py` finds companies with missing history and fills it within a request budget. Both write the same store through one `merge_day()` rule: the first saved value for a day stays; a later one that differs by more than a cent is reported, never written. `sec_crawler.refresh_predictions()` runs Finnhub, then Tiingo, then the predictions.

**Tech Stack:** Python 3.13, `requests`, `unittest` (made-up data only).

**Spec:** `docs/superpowers/specs/2026-12-08-workspace-design.md` (sections "Approaches considered: Price history", "New and changed sources", "Builder's calls").

## Global Constraints

- Never make up data: a day nobody reported stays missing; no interpolation.
- Tiingo terms "Internal Use Only", Finnhub personal use only: prices never reach the public copy (`PUBLIC_NEVER` and `check_public.py` gain "tiingo").
- Key only in `.env` as `TIINGO_API_KEY`; sent in the header `Authorization: Token <key>` (never in a URL); error text scrubbed of the key.
- Tiingo free limits: 50 requests an hour, 1,000 a day, 500 symbols a month. Budget: at most 40 Tiingo requests per check.
- Endpoint: `https://api.tiingo.com/tiingo/daily/<ticker>/prices?startDate=YYYY-MM-DD&endDate=YYYY-MM-DD` (JSON). Fields used: `date`, `open`, `high`, `low`, `close`, `splitFactor` (raw, not adjusted, to match Finnhub's quote).
- A saved day: `{"c", "pc", "o", "h", "l", "src"}`; `src` is `"finnhub"` or `"tiingo"`; `split` (the factor) only when Tiingo's `splitFactor` ≠ 1.
- One broken source never stops the check: catch, print one line, carry on.
- `predictions.py` keeps reading only `c` and `pc`; it must not change behaviour.
- Plain, commented code (the owner is learning Python).

## Review Focus

- A ticker Tiingo doesn't know (or spells differently, e.g. BRK-B): one line printed, the others still filled.
- Tiingo answering 429 or a non-JSON body midway: stop Tiingo for this check, keep what was saved.
- A day both sources have with different closes: the first stays, the difference is printed, prediction results don't change.
- Weekends and holidays inside a "gap": not counted as missing (only gaps over 3 weekdays trigger a fill).
- The first Tiingo row of a fetched stretch has no previous close in the answer: `pc` comes from the saved day before it, else `None`.

---

### Task 1: One merge rule, and Finnhub saves open/high/low/source

**Files:**
- Modify: `sources/prices.py` (`record()`)
- Test: `tests/test_predictions.py` (class `PricesTest`)

**Interfaces:**
- Produces: `merge_day(store: dict, ticker: str, day: str, values: dict) -> str` in `sources/prices.py`, returning `"added"`, `"same"` or `"differs"`. `values` holds `c`, `pc`, `o`, `h`, `l`, `src` (and optional `split`). Writes only when the day is new. `record()` uses it and keeps returning the day saved (or `None`).

- [ ] **Step 1: Write the failing tests** in `PricesTest`:
  - `test_close_saved_after_the_session` expects `{"c": 101.0, "pc": 100.0, "o": 99.5, "h": 102.0, "l": 99.0, "src": "finnhub"}` when the quote has `o`, `h`, `l`.
  - `test_first_saved_value_stays`: `merge_day` with `c=100.0` then `c=100.5` for the same day returns `"added"`, then `"differs"`, and the saved `c` is still `100.0`.
  - `test_within_a_cent_is_same`: `100.0` then `100.004` returns `"same"`.
- [ ] **Step 2:** Run `python3 -m unittest tests.test_predictions -v`. Expected: the three new tests FAIL.
- [ ] **Step 3:** Implement `merge_day` (tolerance: `predictions.SAME`'s value, 0.011, kept as a constant in `prices.py` to avoid importing predictions) and use it in `record()`; missing `o`/`h`/`l` in a quote are saved as `None`.
- [ ] **Step 4:** Run the whole suite `python3 -m unittest discover tests`. Expected: OK (predictions tests unchanged and passing).
- [ ] **Step 5:** Commit: `Prices: Finnhub saves open, high, low and its source; a saved day is never overwritten`.

### Task 2: `sources/tiingo_prices.py`

**Files:**
- Create: `sources/tiingo_prices.py`
- Test: `tests/test_tiingo_prices.py`

**Interfaces:**
- Consumes: `prices.merge_day`, `prices.NY`.
- Produces:
  - `to_days(rows: list[dict]) -> list[tuple[str, dict]]`: Tiingo rows to `(day, values)` oldest first; `day` is `row["date"][:10]`; `pc` is the previous row's `close` (first row: `None`); rows missing `close` are skipped; `split` only if `splitFactor` ≠ 1.
  - `wanted(store: dict, tickers: list[str], today: date) -> list[tuple[str, str, str]]`: `(ticker, start, end)` stretches to ask for. No saved days: `today - 400 days` to `today`. Otherwise each gap of more than 3 weekdays between saved days (and between the newest saved day and `today`'s previous weekday) becomes one stretch.
  - `refresh(store, tickers, key=None, get=None, sleep=time.sleep, today=None, say=print, budget=40) -> int`: days added. No key: sets `store["tiingo_status"] = {"status": "key missing", ...}` and raises `KeyError`. A 429 stops this check's Tiingo requests. A 404 or empty answer: one line `"Tiingo has no prices for <ticker>"`, carry on. Waits 1.2 s between requests. Fills `pc` of a stretch's first day from the saved day before it when that exists. Reports `"differs"` results as one line each. Sets `store["tiingo_status"]` to `ok` / `partly` / `failed` with a short detail.
  - `scrub(text, key) -> str`: the key replaced by `***`.

- [ ] **Step 1: Write the failing tests** (made-up rows like `{"date": "2026-12-04T00:00:00.000Z", "open": 99.5, "high": 102.0, "low": 99.0, "close": 101.0, "splitFactor": 1.0}`):
  - `test_rows_to_days_links_previous_close`: three rows give `pc` `None`, then the first close, then the second.
  - `test_split_marked_only_when_not_one`: a row with `splitFactor: 2.0` has `"split": 2.0`; others have no `split` key.
  - `test_wanted_new_company_asks_400_days`: empty store, `today=date(2026,12,9)` gives `[("AAPL", "2025-11-04", "2026-12-09")]`.
  - `test_wanted_ignores_weekends`: saved Fri 2026-12-04 and Mon 2026-12-07, `today` Tue 2026-12-08: no stretch.
  - `test_wanted_finds_a_gap`: saved 2026-11-02 and 2026-11-20: one stretch from 2026-11-03 to 2026-11-19.
  - `test_refresh_sends_key_in_header_not_url`: the fake `get(url, params, headers)` records its arguments; the key appears only in `headers["Authorization"] == "Token k"`.
  - `test_unknown_ticker_and_429`: answers 404 for the first ticker, 200 with rows for the second, 429 for the third: 1 company filled, status `"partly"`, no exception.
  - `test_existing_finnhub_day_not_overwritten`: a Finnhub day already saved with `c=100.0`; Tiingo sends `100.5` for it: saved `c` stays `100.0`, a line containing "differs" is said.
  - `test_no_key_raises_and_says_so`: `refresh(store, ["AAPL"], key="")` raises `KeyError`; `store["tiingo_status"]["status"] == "key missing"`.
  - `test_budget_respected`: 50 tickers needing fills and `budget=40`: the fake `get` is called 40 times.
- [ ] **Step 2:** Run `python3 -m unittest tests.test_tiingo_prices -v`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement the module. Docstring: the facts checked in Tiingo's docs (URL, header auth, fields, "Internal Use Only", limits, "Most US Equity prices are available at 5:30 PM EST"), like the other sources. `get` default: `requests.get(url, params=params, headers=headers, timeout=30)`. Ticker sent as given (BRK-B); the first real run confirms it.
- [ ] **Step 4:** Run `python3 -m unittest discover tests`. Expected: OK.
- [ ] **Step 5:** Commit: `Tiingo daily prices: fills each company's missing history (one year to start, then gaps), within 40 requests a check`.

### Task 3: Wire it into the check, keep it private

**Files:**
- Modify: `sec_crawler.py` (`refresh_predictions()`, imports, `PUBLIC_NEVER`)
- Modify: `check_public.py` (`NEVER`)
- Modify: `tests/test_run_check_smoke.py`, `CLAUDE.md`, `README.md` (sources table: Tiingo row, "personal use only, never in the public copy"; no numbers)
- Test: `tests/test_predictions.py` (class `PublicCopyTest`)

**Interfaces:**
- Consumes: `tiingo_prices.refresh(...)`.

- [ ] **Step 1: Write the failing tests:** `PublicCopyTest.test_never_lists_cover_tiingo` asserts `"tiingo"` is in `sec_crawler.PUBLIC_NEVER` and that `check_public.NEVER` has a pattern matching `"tiingo"`.
- [ ] **Step 2:** Run it. Expected: FAIL.
- [ ] **Step 3:** In `refresh_predictions()`, after the Finnhub block and before predictions: `tiingo_prices.refresh(prices, tickers)` in its own `try`; `KeyError` prints `"Past prices: skipped, TIINGO_API_KEY isn't in .env."`; other errors print one scrubbed line. One summary line on success: `"Past prices (Tiingo): N days added for M companies (status)."` Save `prices.json` once after both. Patch `tiingo_prices.refresh` in the smoke test with `side_effect=KeyError("key missing")`. Add the guards, the CLAUDE.md lines (`sources/tiingo_prices.py`, `TIINGO_API_KEY`, the merge rule) and the README row.
- [ ] **Step 4:** Run `python3 -m unittest discover tests`. Expected: OK.
- [ ] **Step 5:** Commit: `Check: Tiingo fills past prices after Finnhub; kept out of the public copy`.

### Task 4: Run it for real and show the output

Needs `TIINGO_API_KEY` in `.env` (the owner adds it).

- [ ] **Step 1:** With the key present, run only the price step on the real watchlist:
  `python3 -c "import json, sec_crawler as sc; sc.refresh_predictions(json.loads(sc.FINDINGS_FILE.read_text())['findings'], list(sc.SECTOR_OF))"`
  Expected: the Finnhub line, then `Past prices (Tiingo): ... days added for 40 companies (partly: budget)` (40 of 61 in the first hour), no traceback.
- [ ] **Step 2:** Check a real answer matches the assumptions: print one company's oldest and newest saved day and the count of days per company; confirm `date` starts `YYYY-MM-DD`, BRK-B was found (or note the ticker spelling Tiingo needs and fix it with a test), and no `split` appears where there was no split.
- [ ] **Step 3:** Run `python3 -m findings` and `python3 sec_crawler.py --rebuild`, then `python3 check_public.py`. Expected: the page builds; the check says nothing private.
- [ ] **Step 4:** If a fix was needed in Step 2, commit it with its test. Show the owner the real output, then stop (stage 2 waits for the owner).
