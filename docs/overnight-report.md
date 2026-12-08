# Overnight report

Run started 2026-12-07 on branch `overnight` (made from `main` at c2ae30a). The plan is `docs/overnight-plan.md`.
Pushes go only to `origin/overnight`. Nothing goes to `main`: no merge, no pull request, no deploy.

## Summary

**Done: all eight stages (0 to 7).** Nothing is partly done, skipped or blocked. Tests: 344 passing (313 at the end
of Stage 2). Six real checks ran (the first crashed partway through, fixed with a test). The final check: 61 of 61
companies, 0 failed, 197 findings (33 high, 81 medium, 83 low). `--public` was built and contains no FINRA data or
FRED numbers.

What changed, in one line each:
- **Findings log** (`data/findings_log.jsonl`, append-only): when each finding first appeared, and why.
- **Reliability:** retries with backoff, a 30-minute pause on a 403, failed documents retried, a scale-aware number
  check, amendments linked, no gaps after a break, one document download instead of two, a summary line per check.
- **Spider evidence:** "Watch the crawler read it" goes to a finding's own lines and ends with what it rests on and
  how it was worked out. It reads Form 144s and 13D/13Gs too. Saved readings say "Replay", not "LIVE".
- **Insider history:** 12 quarters of SEC insider data sets (16,623 Form 4s) as earlier trades to compare with.
  Large-sale findings went from 6 to 40.
- **Cash flow:** quarterly net income, operating cash flow and capital spending; a profit-vs-cash check (QCOM high,
  AXP low); free cash flow in each company panel; banks skipped.
- **Rule test:** written down first, then run: no clear result (the two periods point opposite ways).
- **USAspending:** research note only.

**The three most important things to review:**
1. **Insider findings went from 6 to 40 large sales** (Stage 4). Thresholds weren't changed; the 180-day window
   (`INSIDER_RECENT`) and three years of history decide how many show. Look at a few in "Findings" and decide if
   the window is right.
2. **The number check** (`check_number()` in `sources/sec_documents.py`, Stage 2c). It decides "match",
   "double-check" or "no match" for every line the spider shows. After the fix only 1 "double-check" is left (DIS).
3. **The rule test write-up** (`docs/rule-test.md`). "My conclusion" is empty for you.

**How to go back to main:** `git switch main`. Nothing on `main` was changed. The data from before the run is in
`data-backup-overnight/`; to restore it: `rm -r data && cp -R data-backup-overnight data`. To drop this work
entirely, leave the branch unmerged. To keep it, review it on GitHub (branch `overnight`) and merge it yourself.

## Stage 0: Safety (done)

- Read CLAUDE.md, docs/how-it-works.md and docs/plan-next-stages.md.
- Uncommitted work from before the run: only `docs/overnight-plan.md`. It was committed as it was, with the push lines
  changed to "push only to origin/overnight" as asked.
- An earlier commit on this branch (the "every stage blocked" report, made when the plan file was missing) had the
  owner's real email as its author. It had never been pushed, so its author was changed to the GitHub noreply
  address before any push. Every commit in this run uses the noreply address.
- `data/` copied to `data-backup-overnight/` (8.4 MB). `.gitignore` now ignores it (`git check-ignore` confirms).
- `NOTES_FOLDER=off` and `ALERTS=off` from the shell win over `.env`: `envfile.py` uses `os.environ.setdefault`, so a value
  that is already set is never replaced. Checked for real: `notes.NOTES_FOLDER` was `off` and `ALERTS` was `off`.
- Starting tests: `python3 -m unittest discover tests` ran 230 tests, OK.
- Starting findings in `data/findings.json`: 161 in all.

| rule | high | medium | low |
|---|---|---|---|
| 8k_near_insider_trades | 0 | 0 | 2 |
| activist_stake | 0 | 1 | 0 |
| convergence | 1 | 17 | 0 |
| debt_vs_cash | 0 | 1 | 6 |
| impairment | 0 | 2 | 0 |
| insider_cluster | 1 | 1 | 0 |
| inventory_vs_revenue | 3 | 0 | 2 |
| large_sale | 8 | 9 | 2 |
| margins | 3 | 2 | 3 |
| market_extreme | 0 | 5 | 7 |
| planned_sale | 0 | 3 | 2 |
| receivables_vs_revenue | 1 | 1 | 6 |
| revenue_profit_split | 4 | 6 | 1 |
| risk_factor_changes | 0 | 5 | 16 |
| sector_outlier | 4 | 3 | 0 |
| share_count | 0 | 3 | 15 |
| short_volume | 0 | 2 | 2 |
| stake_change | 0 | 0 | 11 |

(These are counts of findings only, no FINRA or FRED values.)

## Stage 1: Findings log (done)

What changed and why:
- New `findings/log.py`. `findings.json` is rewritten every check, so nothing remembered when a finding first appeared.
  Each check now appends to `data/findings_log.jsonl` (git-ignored, local only): one "check" line with every rule's
  version, and one line per finding that is new or changed strength. Each finding line has first-seen date, ticker,
  rule, rule version, strength, sentence, key numbers, link and a stable ID.
- The ID is rule + ticker + source link (the same identity `findings/alerts.py` already uses), so a re-worded sentence or
  a moved sector median is not a new event. A strength change is.
- The first run is marked "already there when logging started". When a rule's number in `RULE_VERSIONS` goes up,
  findings it newly produces are marked "rule changed (not company news)".
- Wired into `run_check()` in its own `try`, so a log problem prints one line and the check carries on.
- README: the two test counts (229 and 230) were stale. `readme_numbers.py` now counts the tests and writes the real
  number into both places; run it after adding tests.

Real results:
- Started the real log from the saved findings: 161 lines, all "already there when logging started". Running it a
  second time added 0 lines.
- Tests: 242, OK (10 new log tests, 2 new README tests).

Read first: `findings/log.py`, `tests/test_findings_log.py`.

## Stage 2: Crawler reliability (done)

What changed and why (each with tests):
- a) `fetch_document()` set the "read" version before downloading, so a timeout was never retried. Now `doc_due()`
  decides, a failure is saved as `doc_status: "failed"` (kept apart from "nothing found") and retried in later checks
  up to `DOC_MAX_TRIES` = 3, and readings saved before statuses existed that came back empty get one more try. Saved
  filings outside the recent pile get their retries too.
- b) `get()` retries timeouts, dropped connections, 429 and 5xx with growing waits (2, 6, 20 s), respects
  `Retry-After` (capped at 2 minutes), and never retries a 403. A 403, or 429 on all four tries, pauses every SEC
  request for 30 minutes; the check then stops its SEC part with one line.
- c) `same_number()` (any of 3 scales, 0.5% gap, sign ignored) became `check_number()`: the document's stated scale,
  only the rounding the shown digits explain, and brackets or a "loss" row must agree with the sign. Unclear cases
  say "double-check" with the reason, on the dashboard too.
- d) 10-K/A, 10-Q/A, 8-K/A and 4/A are saved. A 4/A restates the whole Form 4, so it replaces its original (same insider,
  filed on the 4/A's `dateOfOriginalSubmission`); the original's trades move to `insider_superseded`, so each trade
  counts once. Report and 8-K amendments keep their own names, are linked to the filing for the same period, and
  their numbers are never read (TSLA's 10-K/A only adds Part III).
- e) `pick_filings()` adds every watched filing since the company's last complete check (`last_ok`); `last_ok` only
  moves forward when every kept filing was read. If the SEC's recent list doesn't reach back that far, it says so.
- f) The latest report was downloaded twice per check (numbers check and text scan); `get_document()` keeps it in
  memory for that company only. Nothing is saved.
- g) Each check ends with "Check summary: N companies checked, N SEC requests, N documents read, N retries, N failed"
  and a "Waiting:" line.

Real results (first check, 22:39):
- SEC part: 61 of 61 companies, no 403s.
- Number check, 124 reports re-read: 392 matches stayed matches; 12 lines not found before now match; 2 "no match"
  became matches (CRM "Revenue under contract" $65.3 billion: the old check had no billions); 33 earlier matches became
  "double-check". Looking at the real documents, those 33 came from headings the code didn't know ("(Millions of
  dollars)", "(MILLIONS, EXCEPT PER SHARE DATA)", DIS stating its scale 203 lines above the table) and "Net income
  (loss)" rows being read as losses. Fixed in a follow-up commit (with tests); the second check re-reads with it.
- Amendments now saved: 101 8-K/A, 13 10-K/A, 4 10-Q/A, 2 4/A. One 4/A (NVDA) replaced its saved original; 7 report
  amendments were linked to the report they amend.
- Two failures, both in my own work: (1) I edited `findings/rules.py` while the check was running, so the check later
  loaded a newer `accounting.py` against the older `rules.py` and couldn't build findings. Since then no code is
  edited during a real check. (2) A real bug: the news step's `done, failed = ...` overwrote the list of failed
  companies, so the summary crashed. Fixed with a failing test first (`tests/test_run_check_smoke.py`).

Read first: `sec_crawler.py` `get()`, `doc_due()`, `fetch_document()`, `pick_filings()`, `link_amendments()`;
`sources/sec_documents.py` `check_number()` and `stated_scale()`.

## Stage 3: Spider evidence (done)

What changed and why:
- Findings now carry `calc` (the calculation in plain steps, saying when a number came from another filing or was
  worked out, like a 4th quarter by subtraction) and `evidence` (the report lines they rest on). Accounting checks,
  large sale, planned sale, revenue/profit split, sector outlier and the 5%+ owner findings have them.
- Reports are also searched for evidence lines (inventory, receivables, gross profit, diluted shares, long-term debt,
  impairment), each checked against the value the company tagged for that same filing (`EVIDENCE_METRICS`, same XBRL
  tags as the accounting checks).
- "Watch the crawler read it" on a finding now reads only that finding's lines (with a few real lines around each),
  so an inventory finding goes to inventory and revenue. It ends with a "Behind this finding" card: lines found (and
  whether each matched the tagged number), lines not found, how it was worked out, the rule, and the strength with
  its reason.
- Form 144 and Schedule 13D/13G documents are read like Form 4s and checked against the data saved from the same
  filing's XML (`read_form144_document`, `read_schedule13_document`), recent ones only.
- The "LIVE" tag now says "Replay" (no blinking dot) for saved readings; "LIVE" only for a document you upload, which
  really is read at that moment.

Real results (second check, 22:52, read with the new number check):
- 61 of 61 companies, 630 SEC requests, 508 documents read, 0 retries, 0 failed.
- Report lines, old check vs new, for the 124 re-read reports: 424 matches stayed matches, 2 "no match" became
  matches, 1 match became "double-check" (DIS operating income: the page doesn't say its scale near the table and
  says more than one scale elsewhere, so it isn't guessed). The 33 "double-check"s from the first check are gone.
  298 lines are new (the evidence lines): inventory 55 match / 3 no match / 2 double-check, receivables 60 / 11,
  gross profit 34 / 1, diluted shares 83 / 10, long-term debt 54 / 18. The "no match" ones are mostly a different
  line with the same name (for example long-term debt "due within one year"); they are shown as not matching.
- Form 144 / Schedule 13 documents: 355 Form 144s, 23 13Gs and 3 13Ds read. Three GOOGL Form 144s found nothing:
  they list Class A and Class C on separate rows and the saved numbers are the totals. Fixed (test first): each row
  is shown and their sum is checked (`OWNER_DOC_V` 2 re-reads them in the next check).
- Findings: 141 (20 high, 45 medium, 76 low). Findings log: 4 new lines (1 strength changed, 3 "rule changed").

Checked in Chrome (a copy of the dashboard built from the saved data, served on 127.0.0.1):
- AAPL inventory finding: "Watch" goes straight to the 10-K and reads only "Total net sales $478,834" (p. 27) and
  "Inventories 14,541" (p. 36), both matching the tagged numbers, then the "Behind this finding" card (2 of 2 lines,
  the calculation, the rule, strength high). Tag says "Replay".
- BRK-B 13D: reporting person, 182,140.00 shares and 38.4 % found, both matching the filing's XML; 3 of 3.
- PLTR Form 144 (Dec 1): seller, relationship, "1389 233893.71" (matches) and the plan date; 4 of 4.
- Phone width (390 px, in a frame) with reduced motion forced on: no sideways scrolling; all hits appear at once
  and the end card shows. The end card's list text was too faint on the cream panel (1.4:1); now 6:1.

Read first: `dashboard/template.py` `finish()` (the end card), `dashboard/view.py` `focusItem()`,
`sources/sec_documents.py` `read_form144_document()` / `read_schedule13_document()`.

## Stage 4: Insider history (done)

What changed and why:
- Read the SEC's "Insider Transactions Data Sets" page and the readme/metadata inside a real file (2026q3, 8.7 MB
  zip, 10 files). Each quarter's SUBMISSION, REPORTINGOWNER and NONDERIV_TRANS tables are read; the page's own links
  are used because the two newest quarters moved to a different folder.
- `sources/insider_history.py`: the latest 12 quarters (2023q4 to 2026q3), each downloaded once through `get()` while
  the check holds the lock, only Form 4 / 4/A about watched companies saved (`data/insider_history.json`).
- The daily check now reads every Form 4 filed after the newest data set (Oct 1 on), without marking them "new".
- `with_history()` gives the insider rules copies: a filing saved by the daily check wins over the same accession
  number, and a 4/A replaces the Form 4 it amends (same `link_amendments()` as the saved filings).
- `large_sales` compares only with earlier sales and shows the count and percentile (done in Stage 2's rule work);
  the rules only report trades from the last 180 days, so the old trades are history only. The tape and charts
  still show only saved Form 4s. No threshold was changed.
- A bug I made on the way: the `run_check` smoke test called the new history step for real, downloaded the 12
  quarters through `get()` and wrote a history file with an empty watch list. I deleted that file; the test now
  patches the step and makes `get()` fail in tests, and a changed watch list now downloads the history again.

Real results (third check, 23:17): 16,623 Form 4s about watched companies in 12 quarters; 822 Form 4s read since
Oct 1; 791 SEC requests, 0 retries, 0 failed.

Findings before → after (thresholds unchanged):

| Rule | Before | After |
| --- | --- | --- |
| large_sale | 6 (2 high, 2 medium, 2 low) | 40 (11 high, 25 medium, 4 low) |
| first_buy | 0 | 9 (1 high, 3 medium, 5 low) |
| insider_cluster | 2 (1 high, 1 medium) | 4 (3 high, 1 medium) |
| planned_sale | 3 (3 low) | 5 (1 high, 3 medium, 1 low) |
| 8-K near insider trades | 2 | 5 |
| All findings | 141 | 197 (32 high, 82 medium, 83 low) |

Most of the new large sales are June to September trades: those Form 4s were never saved before (the cap kept
only the latest 15 per company), and they fall inside the 180-day window. The comparison groups are now much bigger
(NVDA: 171 earlier sales instead of 6), so some multiples fell: NVDA's $410.8M director sale went from 57x (high)
to 20x (medium), and AAPL's COO sale is no longer a finding. The README now shows DIS and AXP instead.

Read first: `sources/insider_history.py` (`parse_quarter`, `with_history`), `pick_filings()` (`form4_since`).

## Stage 5: Cash flow (done)

What changed and why:
- `sources/xbrl_series.py` adds Net income, Operating cash flow and Capital spending. Cash flow statements are year
  to date, so a new kind `"ytd"` makes each quarter the year-to-date number minus the one three months shorter
  (same start), marked derived (hollow on charts). A quarter reported by itself is used as it is; a missing step
  leaves the quarter out rather than guessing. History VERSION 3 rebuilt every company once.
- `findings/accounting.py` `cash_vs_profit()` ("Profit vs cash"): net income summed over the latest four quarters
  against the four before, and the same for operating cash flow. Fires when net income rose 10%+ and cash flow fell
  10%+, both windows profitable. Strength from the gap: any = low, 50+ points = medium, 100+ = high.
- Banks are skipped ("skipped for banks" in the coverage table): their operating cash flow includes trading and
  lending. On real data it swung from −1,484% (MS) to +303% (WFC), which says nothing about earnings quality.
- Free cash flow (operating cash flow − capital spending) is a chart in each company panel; banks get a sentence
  instead, companies that don't tag both get "not reported".
- The report's year-to-date operating cash flow line is an evidence line, so the spider shows it for this finding.

How the thresholds were chosen (real spread first, 2026-12-07): across the 52 non-bank companies with 8 quarters,
four-quarter operating cash flow changes ran from about −27% to +400%; changes under 10% either way were common, so
both moves must be 10%+. Profit up and cash down at all: GM (+30% / −3%), QCOM (+146% / −21%), NKE (+7% / −21%),
MA (+19% / −4%), AXP (+16% / −17%), ABBV (+333% / −4%). With the cuts above, 2 of 52 flag: QCOM high (166-point
gap), AXP low (33 points). XOM has only 2 usable quarters and isn't checked.

Real results (fifth check): operating cash flow line found in 96 reports, 95 match the tagged number, 1 doesn't.
QCOM's 10-K: "$11,145" operating cash flow and "$13,628" net income, both matching (the 10-K's full year equals
the four quarters in the calculation). Findings: 199 (33 high, 82 medium, 84 low).

Read first: `sources/xbrl_series.py` `quarters_from_tag()` (the `ytd` part), `findings/accounting.py` `cash_vs_profit()`.

## Stage 6: Test a rule (done)

- `docs/rule-test.md` (question, definitions, comparison group, development and held-out years, what counts as
  clear) was committed alone before anything was computed (commit 8a6be86). The script `research/rule_test.py`
  was committed next, then the development results, then the held-out results (run once).
- Point in time: each period uses the value **as first filed**, never `_latest_filed()`; a test checks that a later
  restatement doesn't change a quarter.
- Development 2011-2021: 553 company-quarters, 20 companies; margin fell after 36.4% of flagged vs 28.9% of
  unflagged quarters; difference +7.5 points (95% range −7.4 to +22.0, clustered by company); within sector and
  year +9.6 (−7.2 to +21.4).
- Held out 2022 to 2025-11-02: 188 company-quarters, 14 companies; 19.1% vs 25.5%; −6.4 points (−24.7 to +12.8);
  within sector and year −25.0 (−41.7 to −2.0).
- **No clear result**: the two periods point in opposite directions. Limits (survivorship bias, 41 companies that
  don't tag inventory or `GrossProfit`, one threshold only) are in the write-up. "My conclusion" is left empty.
- Chart: `docs/rule-test-chart.svg` (amber flagged, gray not flagged). The first version's labels overlapped; fixed
  and redrawn from the saved rows (`--chart-only`, no new computation).

Read first: `docs/rule-test.md`, then `research/rule_test.py` `company_rows()`.

## Stage 7: USAspending (done, research only)

Stages 1 to 6 were done, so this ran. Read the endpoint list, tried `recipient/`, `recipient/children/` and
`search/spending_over_time/` for Lockheed Martin, Boeing and Palantir, and wrote `docs/usaspending-check.md`
(yearly contract obligations FY2022-2026 for all three, and what would trip the crawler up: name collisions like
"PALANTIR.NET INC", obligations not being revenue, fiscal years ending in September, late-filling months). Not
added to the app.

## Decisions for Gio

- The old "every stage blocked" report on this branch was replaced by this one. Its commit is still in the history.
- Findings log: a finding is identified by rule + ticker + link. A convergence finding takes its link from one of the
  findings behind it, so if a newer finding becomes its lead, it is logged again as a new event. Left as is: simplest,
  and it never loses an event.
- The log does not record findings disappearing. Only appearances and strength changes, as the plan asks.
- get(): waits of 2, 6 and 20 seconds, at most 3 retries, Retry-After capped at 2 minutes. A 404 is not retried.
- 4/A: the amendment replaces the original completely (it restates the whole form, as the two real ones checked do).
- 10-K/A, 10-Q/A, 8-K/A: shown and linked, never read for numbers. Up to 6 per company are kept.
- When the SEC's recent filings list (about 1,000 filings) doesn't reach back to the last check, the older extra files
  are not fetched; the check prints a line instead. Simplest; it can only happen after a very long break.
- The browser window couldn't be resized, so phone width was checked in a 390 px frame, and reduced motion by
  making the page believe it was on (no browser setting changed).
- Form 144 / Schedule 13 documents are read only for filings from the last DOC_DAYS days (about 380 the first time).
- 40 large sales is a lot more than 6. The window (`INSIDER_RECENT` = 180 days) and the multiples were left as
  they were, as the plan says; whether 180 days is the right window is yours to decide.
- The history owner is the first reporting owner listed, as `read_form4` does. Names keep the SEC's spelling,
  so some read "Squeri Stephen J" (surname first) where the SEC wrote them in mixed case.
- Profit vs cash: 10% minimum moves, gap cuts 50 / 100 points, only "Banks" skipped. AXP (a card lender, in
  "Finance") is checked; its cash flow also moves with lending, so its low finding is worth a sceptical look.
- Capital spending isn't an evidence line: filings print it as a negative while the tag is positive.
- Rule test: the definitions were followed even where they cost data (41 companies out because the definition
  says gross profit = the `GrossProfit` tag; revenue minus cost of revenue would have kept more). Changing that now,
  after seeing results, would be a new test, not a fix.
- A sign that disagrees (the document shows a profit where a loss was tagged) is "double-check", not "no match".

## Not checked

- **Phone width and reduced motion** were checked in Chrome only, in a 390 px frame, with reduced motion forced on
  inside the page (the window couldn't be resized, and no system setting was changed). Not on a real phone, not in
  Safari or Firefox.
- **The first real check's findings and summary** were lost when it crashed (see Stage 2). Every later check ran
  to the end.
- **`--serve` and FRED** weren't run: nothing about them changed. **The schedule** (`schedule.py`) and **the notes
  export** weren't run either (`NOTES_FOLDER=off`, as the plan says).
- **The one operating-cash-flow line that doesn't match** (1 of 96) wasn't looked into.
- **USAspending:** only Palantir's subsidiaries were checked against the parent total; Lockheed's and Boeing's
  weren't.
- **The rule test** tried only the app's low threshold and one outcome, on purpose. Other cuts weren't tried.
