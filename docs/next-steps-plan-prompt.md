# Prompt: plan the next stages of the SEC crawler

Paste everything below the line into a new Claude Code session opened in this folder.

---

You are planning the next stages of a Python project in this folder. **Produce a plan only. Don't write or change any code until I approve the plan.**

## Who I am and how I want to work

- I'm learning Python. Keep the code simple, comment the *why*, and after each stage explain what you built in plain words.
- Work one stage at a time. After each stage: run it for real, show me the actual output, commit, then **stop until I say continue**.
- I care about UI/UX and want it data-heavy: numbers shown as real charts, not just text.

## What exists today (read these files completely before planning)

- `sec_crawler.py`:
  - watches 61 companies in 11 sectors (the `SECTORS` dict) and pulls their 10-K, 10-Q, 8-K and Form 4 filings from SEC EDGAR, through `get()`, which keeps requests under 10 per second
  - saves them to `filings.json`
  - builds `dashboard.html`, which has an animated spider that crawls real filing text, document upload, a pop-out window and a filterable filings list
  - writes Markdown notes, only between the `<!-- crawler:start -->` / `<!-- crawler:end -->` markers
  - reads the SEC contact from `.env` (`SEC_USER_AGENT`) through `envfile.py`
- `findings.py`: five rules that only take data in and return findings, never fetching anything: insider buying cluster, unusually large insider sale (10b5-1 aware), revenue vs profit moving opposite ways, revenue growth far from the sector median, and a flagged 8-K near insider trades. Thresholds are constants at the top of the file. Every finding has: ticker, sector, date, rule, rule_text, text (one sentence), numbers, link, strength (low/medium/high), strength_why, note, chart (the raw data for a graph), and docs (the accession numbers of the filings behind it).
- `findings_view.py`: the "What stands out" dashboard section. It has summary tiles, a revenue-growth-by-sector chart, a revenue vs net income chart, one SVG chart per finding, the sector filter, and a "Watch the crawler read it" button that sends the spider through a finding's real filings. Colors were checked for colorblind readers: buys/up `#2bb3a3`, sales/down `#f0703c`, amber `#f0b45a` for highlights, gray for everything else. Buys sit above the line as ▲ and sales below as ▼, so color is never the only clue.
- `tests/test_findings.py`: 32 `unittest` tests that use only made-up data.
- Data limits you must respect:
  - Saved Form 4s are capped per company, so they're never a complete history.
  - Most banks don't tag a standard "Revenue" figure in XBRL.
  - Each company's latest report can cover a different period.
  - `read_numbers()` uses only 6 XBRL metrics, even though the full companyfacts file is downloaded for every company.

## Rules that apply to everything

- **Never make up data.** If something's missing, leave it out or say it's missing.
- **Say what happened, not what to do.** No buy/sell advice, no price predictions, no claiming one thing caused another. No backtesting of "what the stock did after a finding".
- **Check each API's current official docs before coding against it.** Don't guess URLs, parameters or field names. Name the docs page you used in the plan.
- **Official APIs and public data files only.** No scraping sites that block bots, no getting around paywalls or logins, no saving news article text (copyright).
- **SEC:** stay under 10 requests per second by using the existing `get()`.
- **One broken source must never crash the crawler.** Print the error and keep going.
- **Don't break** the spider animation, document upload, pop-out window, filings list or sector filter.
- **Every finding needs:** ticker, date, one plain-English sentence, the actual numbers, a source link, and a strength of low/medium/high with the rule that set it. Rank by strength, then date.
- **Tests:** every new rule gets small tests using made-up data, kept separate from real data. A rule never downloads anything, so it can be tested offline.
- **Secrets:** keys and contacts live in `.env` only, which is git-ignored.

## What to plan

For each stage give me:
- files to create or change
- the data source, with a link to its docs and the exact fields you'll use (confirmed from the docs)
- the rules, with their starting thresholds and how strength is set
- how the source fails safely when it breaks
- caching and rate limits
- the charts and UI
- the tests
- what "done" looks like (acceptance criteria)
- how long the first real run should take

Point out anything that's risky, slow or uncertain. Suggest a different order if it makes more sense.

### Stage A: News (GDELT DOC 2.0 API, free, no key)
- **What to save:** headline, outlet, date and link only. Never article text.
- **Rate limit:** at most 1 request every 5 seconds, with retries and backoff, because GDELT rate-limits often. Refresh each company at most every 6 hours, even with `--loop`. Cache results to a JSON file (already git-ignored).
- **How to search:** by company name, never the bare ticker ("T", "V", "C", "F" and "GE" match junk). Write a hand-checked search term for every one of the 61 tickers. Filter out irrelevant results, and merge copies of the same story syndicated across outlets.
- **Tone:** check whether the API offers a tone or sentiment timeline that GDELT calculates on its side. If it does, save the daily tone too. It's context only, never a cause.
- **Finding:** news volume well above that company's own normal level. Define the baseline window, the spike window and the threshold.
- **Headline keywords:** count words like layoffs, lawsuit, recall, acquisition, investigation and guidance, per company over time.
- **Charts:** daily article volume per company with the normal level marked and the top headlines linked; a sector overview of news volume; a tone line if it's available.

### Stage B: Press releases and filing text changes (SEC, real text the spider crawls)
- **Press releases:** find the press release attached to each 8-K (usually exhibit 99.1) from the filing's index. Check EDGAR's docs for how to list a filing's files. Crawl it like the 10-Q text, pulling out numbers and key lines with page references.
- **Filing comparison:** compare each 10-K/10-Q with the same company's previous one. Flag risk-factor paragraphs that were added or removed (10-K Item 1A; for 10-Qs, Part II Item 1A, which often says "no material changes"). Show the changed paragraph, never the whole document.
- **Red-flag phrase scan:** "substantial doubt", "going concern", "material weakness", "restatement" / "restated", "covenant" breaches or waivers, "impairment". Each hit is a finding, with the quote and page number.
- **Spider:** the spider walks straight to the changed paragraph or phrase and highlights it.

### Stage C: Accounting-quality checks (XBRL companyfacts, already downloaded)
- **Trends:** pull 8+ quarters, not just now vs a year ago. Confirm which XBRL concepts each company actually uses, and list fallbacks.
- **Checks:** receivables growing much faster than revenue; inventory growing much faster than revenue; diluted share count rising (dilution) or falling (buybacks); debt rising while cash falls; operating or net margin shrinking several quarters in a row.
- **Charts:** each finding gets a small multi-quarter chart.
- **Missing data:** handle tags that are missing or change over time, and say so instead of guessing.

### Stage D: Smarter baselines (changes to existing rules)
- **Against the company's own history:** measure how unusual a value is for that company (a percentile against its own past), not just with fixed multiples.
- **Against peers:** compare many metrics within each sector, not only revenue growth. Keep the minimum company count per sector.
- **Rarity:** if a rule fires for a large share of the companies, its findings rank lower. Show that in strength_why.
- **Insider detail:** read the shares owned after each trade (check the field name in the SEC Form 4 XML spec) to get the share of holdings sold; flag a person's first open-market buy in the saved history; weight CEO and CFO trades above other insiders'.
- **Tuning:** re-tune the thresholds against my real data and show me before/after counts.

### Stage E: Off-exchange short volume and economy (FINRA + FRED)
- **`sources/shorts.py`:** FINRA's consolidated daily short sale volume files. Flag a company when its short-volume share is far above its own 20-day average. Label it "off-exchange short volume", never "short interest" (they're different things). Cache each day's file.
- **`sources/macro.py`:** FRED for the fed funds rate, 10-year Treasury yield, CPI, unemployment and oil (`FRED_API_KEY` from `.env`; skip quietly if it's missing). Show these as context per sector, never as causes.

### Stage F: Convergence (the insight layer)
- **Signal stack:** for each company, group every finding from every source within a window (start with 30 days).
- **Strength:** set by how many *independent kinds* of source agree (insider, filing text, financials, 8-K, news, short volume), not by how many findings there are. Three insider sales count as one source.
- **What it says:** what lined up and when. Never why.
- **Charts:** a per-company signal timeline (every source on one time axis), plus an overview of which companies have the most independent signals right now.

### Stage G: Company deep-dive view and notes
- **Deep-dive:** click a company to see everything about it: the signal timeline, multi-quarter financial trends, insider history (share of holdings sold), news volume and headlines, recent filings, and its findings ranked.
- **Notes:** put the top findings and the convergence summary inside the existing crawler markers in each company note. Never touch anything outside them.
- **Possible weekly digest:** a weekly digest note listing the week's strongest findings. Ask me before adding new note types.

## Decisions to ask me about in the plan

1. The stage order. My suggestion: A → B → C → D → E → F → G. Explain if another order is better (for example, B and C first because they reuse SEC data I already have).
2. The starting thresholds and windows for every new rule.
3. Whether the news tone score is worth showing if the docs say it's approximate.
4. How much of a press release or filing to save (I suggest only the quoted lines with their page numbers, not whole documents).
5. Whether the 20-day short-volume baseline needs a minimum number of trading days before it can flag anything.

End the plan with a short list of open questions for me. Then stop and wait for my OK.
