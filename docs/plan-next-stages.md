# Plan: next stages of the SEC crawler

Written 2026-12-07. Every data source below was checked against its official docs **and** a real response, not guessed.
Nothing here is built yet. Each stage ends the same way: run it for real, show the output, commit, stop.

## Applies to every stage

- **Notes:** every stage writes its findings into the company notes, between the existing `crawler:start` / `crawler:end` markers only, never anywhere else. The block gets a "Top findings" list (strongest first, max 5, each with strength, date, sentence, and source link) plus one line per source (e.g. "News: 14 articles this week, normal is 6"). Optional, ask first: a weekly digest note.
- **Dashboard:** each source gets its own charts in the existing style (colorblind-checked teal/orange/amber, tooltips, table view, works with the sector filter, works on phones). Findings from every source flow into the same "What stands out" list, and "Watch the crawler read it" works wherever there's real text to read.
- **Safety:** each source runs inside its own `try/except` in `check()` and is cached to a git-ignored JSON file. A broken source prints one line and the rest carries on.
- **Tests:** every rule gets tests with made-up data in `tests/`. Rules never download anything.
- **Rules:** no made-up data, no advice, no causation, no price predictions, no article text.

## Stage B (first): Press releases and filing-text changes (SEC)
*Why first: it's the real-document crawling you want, uses the SEC API you already have, and needs no new accounts.*

**Checked:**
- Every filing folder has `index.json`, which lists the files (`name`, `type`, `size`, `last-modified`).
- The exhibit type is shown on `<accession>-index.html`: DE's 8-K lists `de-ex99d1.htm` as `EX-99.1`, which is the press release.
- Form 10-K risk factors: AAPL's 10-K has the heading "Item 1A. Risk Factors" on page 7.
- **Problem found:** INTC's 10-Q mentions "Item 1A" only in a cross-reference table on page 50. Finding the section has to cope with layouts like that.

**Build:** `sources/sec_text.py`
1. **Press releases:**
   - For 8-Ks in the last 180 days, read the index page, pick the `EX-99.1` (or `EX-99.*`) file and read it with the existing `html_lines()`.
   - The spider crawls it like a 10-Q: headline numbers, the quotes they came from, and page numbers.
   - Save only the matched lines with their page numbers, never the whole document.
2. **Risk-factor changes:**
   - Find the Item 1A section, from its heading to the next "Item 1B" or "Item 2". Use the occurrence with the most text after it, to skip the table of contents.
   - Split it into paragraphs and compare them with the same section in the company's previous filing of the same type, ignoring tiny wording edits.
   - Finding: "AAPL's latest 10-K added 3 risk-factor paragraphs and removed 1", with the new text quoted and page numbers.
   - If the section can't be found reliably, say "couldn't locate risk factors" instead of guessing.
3. **Red-flag phrase scan** across 10-Q, 10-K and press-release text: "substantial doubt", "going concern", "material weakness", "restatement" / "restated", covenant "breach" / "waiver", "impairment".
   - Finding: the quoted sentence and its page number.
   - Strength: "substantial doubt" and "material weakness" are high. The others are medium.
   - Phrases that are only boilerplate ("we have not identified any material weakness") are ignored, using a negation check, which gets its own tests.

**Charts:**
- a filing-diff view, with added paragraphs in teal and removed ones in orange (struck through)
- a red-flag timeline per company

**Notes:** new risk-factor paragraphs and red flags are listed in the company block.

**First run:** about 380 8-K index pages plus about 120 reports at under 10 requests per second, so around 3 minutes. Later runs only read new filings.

## Stage C: Accounting-quality checks (XBRL, already downloaded each run)

**Checked across 10 companies (quarters of data since mid-2024):**

| | receivables | inventory | diluted shares | long-term debt | gross profit |
|---|---|---|---|---|---|
| AAPL, NVDA | 9q | 9q | 9q | 9q | 9q |
| JPM (bank) | — | — | 9q | — | — |
| XOM | 3q | — | — | 3q | — |
| BRK-B | — | 9q | — | — | — |
| V | 9q | — | — | 9q | — |

Coverage is uneven: banks and conglomerates don't report most of these tags. Every check therefore needs the tag for **at least 6 quarters**, otherwise it's skipped and the dashboard says "not reported".

**Build:** `findings_accounting.py`, using numbers that `read_numbers()` already pulls plus new 8-quarter series:
- **Receivables vs revenue:** receivables grew a lot faster than revenue (as days of sales outstanding).
- **Inventory vs revenue:** inventory grew a lot faster than revenue.
- **Share count:** diluted share count up 3%+ in a year (dilution) or down 3%+ (buybacks).
- **Debt vs cash:** debt up while cash is down.
- **Margins:** gross or operating margin down 3+ quarters in a row.
- **Strength:** set by how far each check is from the company's own past and from its sector (see Stage D).

**Charts:** 8-quarter mini line charts (the company in teal, its sector median in gray), plus an accounting heatmap overview (companies × checks, gray where not reported).

**Notes:** a small table of the 5 trends in each company block.

## Stage D: Smarter baselines and insider detail (changes existing rules)

**Checked:** Form 4s include `postTransactionAmounts/sharesOwnedFollowingTransaction/value` (shares owned after the trade) and `ownershipNature/directOrIndirectOwnership` (D/I).

- **Share of holdings sold:** shares sold ÷ (shares sold + shares owned after the trade). Selling 90% of a stake is a different finding from selling 5%. Saved Form 4s get re-read once to pick it up (`F4_VERSION` 4).
- **First open-market buy:** an insider's first open-market buy in the saved history. Worded honestly: "first in the saved history", never "first ever".
- **Weighting:** CEO and CFO trades weigh more than other insiders' trades.
- **Against the company's own history:** a percentile against its own past replaces the fixed multiples where there's enough history.
- **Rarity:** a rule that fires for more than 30% of companies has its findings marked down a level, and strength_why says so.
- **Tuning:** re-tune against real data and show before/after counts.

## Stage A: News (GDELT DOC 2.0)

**Checked:**
- Base URL `https://api.gdeltproject.org/api/v2/doc/doc` covers the last 3 months.
- `mode=artlist&format=json` works: `articles[]` with `url`, `title`, `seendate` (`20261206T160000Z`), `domain`, `language`, `sourcecountry`. Up to 250 per request.
- `mode=timelinetone` works: `timeline[0].data[]` = `{date, value}`. A value of 0 can mean "no articles that day", so tone is only shown on days with articles.
- **Rate limiting is stricter than the docs say.** Requests 6 and 20 seconds apart were refused with HTTP 429 ("Please limit requests to one every 5 seconds").
- **`mode=timelinevolraw` (raw article counts) was refused all 3 times**, even after 45 quiet seconds. The plan therefore doesn't use it: daily volume is counted from the article list instead.
- **Relevance is mixed:** a "Johnson & Johnson" search returned a Spanish article about lung cancer. `sourcelang:english` and a title check are needed.

**Build:** `sources/news.py`
- **Requests:** one request per company (artlist, 250 records, 14 days, sorted newest first), at **one request every 10 seconds**, with backoff on 429 (30s, 60s, 120s, then skip that company this round).
- **Volume:** daily counts come from the article list itself, after de-duplication. Note the 250 cap: very busy companies hit it, and the chart says so.
- **Tone:** optional second request, only for companies with a spike.
- **Search names:** a hand-checked search name per ticker (T = "AT&T", V = "Visa Inc" OR "Visa" + payments, F = "Ford Motor", GE = "GE Aerospace" OR "General Electric", C = "Citigroup" OR "Citibank").
- **Relevance:** the title must mention the company name or an alias.
- **De-duplication:** normalized title + domain.
- **Caching:** refresh each company at most every 6 hours.
- **Finding:** in the last 3 days, average daily articles of at least 3× the company's 14-day normal, with at least 10 articles. Strength by multiple.
- **Headline keywords:** layoffs, lawsuit, recall, investigation, acquisition and guidance counts per company. Context only.
- **Charts:** daily volume bars with the normal level marked and the top 5 headlines linked; a sector news-volume overview.
- **Notes:** "News this week: N articles (normal M)" plus 3 headline links.
- **First run:** 61 companies × 10 seconds is about **11 minutes**, more with 429s. It runs after the SEC part, so the dashboard isn't held up. Later runs stay quick thanks to the cache.

## Stage E: Off-exchange short volume (FINRA) and economy (FRED)

**FINRA, checked:**
- The CNMS file for 2026-12-04 downloaded fine: `https://cdn.finra.org/equity/regsho/daily/CNMSshvol<YYYYMMDD>.txt`, about 550 KB, 12,368 rows.
- Header: `Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market`. The last line is a record count.
- **Two things the 2011 spec doesn't say:** volumes have decimals (e.g. `4818188.411926`), and Market can list several facilities (`B,Q,N`).
- BRK-B appears as `BRK/B`.
- `TotalVolume` is only volume reported to FINRA's facilities (off-exchange), not all trading.
- Published by 6pm ET each trade date. Files go back to Aug 2018.

**FINRA terms, a decision for you:** finra.org's terms restrict "robots" and bulk copying. The files are public downloads, and this would be 1 small file per trading day for personal, non-commercial use, which is light. The official alternative is FINRA's Query API (`regShoDaily`), which needs a free FINRA account and an OAuth credential.

**Build:** `sources/shorts.py`
- Downloads one file per trading day and caches it forever, so the first run fetches about 25 files and then one per day.
- Short share = ShortVolume / TotalVolume.
- **Finding:** today's share is at least 15 points above the company's own 20-day average, with at least 15 days of history. Always labelled **off-exchange short volume**, never "short interest".
- **Charts:** a 20-day line with the average band; a sector overview.
- **Notes:** one line.

**FRED, checked:**
- Endpoint: `https://api.stlouisfed.org/fred/series/observations`, with `api_key`, `series_id` and `file_type=json` (the default is XML).
- Observations come back as `{date, value}`, with the value as a string. Missing values show as "." on the website; parse defensively.
- Series: DFF (fed funds, daily), DGS10 (10-year yield, daily), CPIAUCSL (CPI, monthly, index), UNRATE (unemployment, monthly), DCOILWTICO (WTI oil, daily).
- The key is free from fredaccount.stlouisfed.org and goes in `.env` as `FRED_API_KEY`. You don't have one yet.

**Build:** `sources/macro.py`
- Refreshed once a day.
- An "Economy" strip of 5 small sparkline tiles with the latest value and its 1-year change.
- Shown as context next to sectors, e.g. oil next to Energy and the 10-year yield next to Banks. **No findings and no "because".**

## Stage F: Convergence (the insight layer)

**Build:** `findings_convergence.py`. It runs last, after every other source.
- **Signal stack:** group each company's findings within 30 days by **kind of source**: insider, filing text, accounting, 8-K, news, short volume. Several findings of the same kind count once.
- **Strength:** 2 kinds of source = medium, 3+ = high. The sentence says what lined up and when: "Within 21 days, AAPL had an unusually large insider sale, a new risk-factor paragraph, and a news spike." No "because", no prediction.
- **Charts:** a signal timeline per company (one row per kind of source, on a shared date axis); a "most independent signals right now" overview across all companies.
- **Notes:** the convergence sentence at the top of the company block.

## Stage G: Company deep-dive view

- Click a company card to open a full-width panel with its signal timeline, 8-quarter trends, insider history (share of holdings sold), news volume and headlines, short volume, recent filings, and its findings ranked.
- It stays in the same `dashboard.html`, so the pop-out window, upload and spider are untouched.

## Suggested order

**B → C → D → A → E → F → G**

- B, C and D use SEC data you already have: fastest, most reliable, and the most real-document crawling.
- News (A) goes later because GDELT's rate limiting makes it the slowest and flakiest.
- Convergence (F) works best once there are 4 or more kinds of source to combine.

## Open questions

1. **Order:** OK with B → C → D → A → E → F → G, or do you want news first?
2. **FINRA:** use the public daily files (simple, light use), or set up a free FINRA API account to stay strictly within their API terms?
3. **FRED:** do you want the economy strip? If so, get a free key at fredaccount.stlouisfed.org and add `FRED_API_KEY=...` to `.env` yourself.
4. **Thresholds:** OK to start with the ones above and tune each after the first real run (as we did with large sales)?
5. **Notes:** keep it to the company blocks only, or also a weekly digest note?
6. **Text kept:** only matched lines with page numbers (my suggestion), or the full press release text in the cache?

## Stage H: Economy numbers from FRED, fresh on each view (local server)

**FRED, checked on 2026-12-07** (fred.stlouisfed.org/docs/api/terms_of_use.html and .../fred/series_observations.html):
- The notice must be shown prominently: "This product uses the FRED® API but is not endorsed or certified by the
  Federal Reserve Bank of St. Louis." If other people use the app, they must also see a link to the terms of use.
- The terms say nothing either way about caching. The owner's rule is stricter, and it's the one followed here:
  FRED values are never written to any file (no macro.json, nothing in findings.json, dashboard.html or notes).
  They're fetched when the dashboard is viewed and kept in memory only.
- Series owned by third parties may be copyrighted (the word "Copyright" in the series notes). Using them for more
  than personal use needs the owner's permission. Each series' notes are checked before it's shown.
- No numeric rate limit is stated; "unreasonable" bandwidth isn't allowed. The server keeps values in memory for
  a few minutes, so a page refresh doesn't re-ask FRED.
- Observations: `https://api.stlouisfed.org/fred/series/observations?series_id=...&api_key=...&file_type=json`
  (default is XML). Each observation has `date` and `value` (a string); the docs don't say how a missing value
  looks, so anything that isn't a number is skipped.
- The key belongs to the owner and stays in `.env`; the page never sees it, and it never goes into logs.

**Build:** `python3 sec_crawler.py --serve` runs a server on 127.0.0.1 only. It serves the dashboard and
`/api/economy`, which fetches FRED fresh (memory only). Opened as a plain file, the economy section explains how
to see it.

## Stage I: Short interest from FINRA (twice a month)

**FINRA, checked on 2026-12-07** (the files at cdn.finra.org/equity/otcmarket/biweekly/shrt<YYYYMMDD>.csv, and a
real one: 2026-11-13, 22,538 rows):
- Pipe-separated, quoted. Columns used: symbolCode, currentShortPositionQuantity, previousShortPositionQuantity,
  averageDailyVolumeQuantity, daysToCoverQuantity, revisionFlag. Exchange-listed stocks are in it, not only OTC.
  Share classes have no separator (BRKB). All 61 watched tickers were in each of the 6 latest files.
- Settlement dates: the 15th and the last business day of the month; files come out about 7 business days later.
  A missing file (holiday) is tried up to 3 days earlier.
- FINRA's terms: personal, non-commercial use; no redistribution. So only watched rows are saved, locally, and no
  short-interest number goes into the README, screenshots or a public site.

**Thresholds, from the real data:** the spread of report-to-report changes across the watched companies was
looked at locally (the numbers stay off this repo, per FINRA's terms). A 30% change was about the top 1%, so
30% = low, 50% = medium, 100% = high: a finding is rare.

**Build:** `sources/short_interest.py`; findings rule `short_interest`; in convergence it shares the "Short
selling" kind with short volume, so the two FINRA numbers never count twice. Each company panel shows shares
short per report with days to cover.
