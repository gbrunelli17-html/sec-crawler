# Overnight plan: SEC crawler

I'm asleep. Do Stages 0 to 7 in order without waiting for me. For this run only, this replaces the CLAUDE.md rule "commit, then stop until told to continue". Every other CLAUDE.md rule still applies.

Goal: make the crawler reliable, make the spider show the real evidence behind findings, then test whether the rules mean anything. No dashboard redesign and no sources that aren't listed here.

## Rules
- Work on a new branch called overnight. Never commit to main, merge, deploy or publish. Push only to origin/overnight (never to main, never force push, no pull requests).
- Commit as you go: one small commit per real piece of work (a fix with its test, a reader, a chart, a docs update). Tests pass at every commit. Clear messages. No squashing, filler commits or changed dates.
- Only change this project folder. No new packages. Never print or edit .env. Don't change the daily schedule or Mac settings.
- Keep NOTES_FOLDER=off and ALERTS=off for every check. Confirm they override .env first.
- SEC requests go through get(), under 10 a second, one check at a time. On a 403 or repeated refusals, stop SEC requests for 30 minutes. After two such stops, work offline and say what wasn't checked.
- Don't wait for answers. Pick the simplest safe choice and list it under "Decisions for Gio". Skip anything that can't be undone.
- After three honest tries at a problem, write it down, leave that part out cleanly and move on. Never weaken a test, loosen a check or make up data.
- For bugs, write a failing test first, then commit it together with the fix.
- Simple code, with comments that say why. I need to be able to explain it.
- After each stage: run python3 -m unittest discover tests, run the changed part for real, update the docs, commit, and update docs/overnight-report.md.
- The report gives each stage's status (done, partly done, skipped or blocked), what changed and why, real results, failures and which files to read first. Keep "Decisions for Gio" and "Not checked" lists. No FINRA or FRED numbers in it.
- If you lose context, reread this plan, CLAUDE.md, the report and git log.

## Stage 0: Safety
- Read CLAUDE.md, docs/how-it-works.md and docs/plan-next-stages.md.
- Never discard or stash uncommitted work. Commit it on overnight as work from before the run, without secrets.
- Copy data/ to data-backup-overnight/ and make sure git ignores the copy.
- Record the starting test result (should be 230 passing) and findings by rule and strength.

## Stage 1: Findings log
- findings.json is overwritten every check. Add a git-ignored, append-only log in data/: first-seen date, ticker, rule, rule version, strength, sentence, key numbers, link and stable ID.
- No duplicates from small wording or median changes. A strength change is a new event. Never edit old rows.
- Mark first-run findings as "already there when logging started". Findings caused by a rule change aren't new company news.
- Keep it local. No FRED values.
- Fix the README's 229 and 230 test counts, and keep them current.

## Stage 2: Crawler reliability
a) fetch_document() sets doc_read_v and f4_retry before downloading, so temporary errors are never retried. Separate "download failed" from "found nothing". Retry failures with a limit, and retry saved filings with an empty doc_read once.
b) get(): retry timeouts, 429s and temporary server errors with growing waits. Respect Retry-After. Don't retry a 403.
c) same_number() ignores sign, allows 0.5% error and accepts three scales. Use the document's stated scale, allow only rounding that scale explains, and tell losses from profits. If unclear, say "double-check". Re-check saved readings and report what changed.
d) Support 10-K/A, 10-Q/A, 8-K/A and 4/A. Link them to the originals and never count anything twice. A partial 10-K/A must not replace the full report's numbers.
e) Collect everything filed since each company's last successful check, so long breaks don't leave gaps.
f) Don't download the latest 10-Q/10-K twice in one check. Don't save the full document.
g) End each check with requests, documents read, retries, failures and what's waiting.

## Stage 3: Spider evidence
- Keep the look, controls, upload and pop-out window.
- "Watch the crawler read it" goes first to the lines behind that finding (inventory finding = inventory and revenue).
- If a number was calculated or came from another filing, say so and show the calculation.
- Add Form 144 and Schedule 13D/13G, checked against saved data.
- End with: lines found, calculation, rule and threshold, strength. Show what wasn't found too.
- Change "LIVE" to "Replay" unless it's really reading at that moment.
- Test AAPL inventory, PLTR Form 144 and BRK-B 13D if still saved. Check desktop, phone width and reduced motion if a browser tool is available. Otherwise list it as not checked.

## Stage 4: Insider history
- Use https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets. Read its documentation and a real file first.
- Get the latest 12 quarters, once each, through get() and behind the crawler lock. Save only watched companies.
- Fetch every Form 4 filed since the last bulk file. Remove duplicates by accession number and handle amendments.
- large_sales must compare a sale only with earlier sales. Show the count and percentile. Do this fix even if the bulk files don't work.
- Check planned_sales, first_buys and insider_clusters. Old trades must not flood the page as current findings.
- Report before/after counts and changed README examples. Don't adjust thresholds to bring examples back. Update the capped-history notes.

## Stage 5: Cash flow
- Add net income, operating cash flow and capital spending to sources/xbrl_series.py.
- 10-Q cash flow is usually year-to-date, so work out Q2, Q3 and Q4 by subtraction and mark them derived.
- Add a check for net income rising while operating cash flow falls, latest four quarters against the four before.
- Show free cash flow in the company panel. Skip banks and others where it doesn't fit, and say why.
- Look at the real spread before choosing thresholds, and explain them in the report. Let the spider show this evidence.

## Stage 6: Test a rule
Question: after inventory grows much faster than revenue, does gross margin fall over the next four quarters more often than for companies that weren't flagged?
- Before any results, write the definitions, comparison group, years and held-out years in docs/rule-test.md and commit it alone. Later changes need a dated note saying why and whether results had been seen.
- Use only numbers public at the time. _latest_filed() can leak later restatements.
- Compare within sector and time period where possible. Don't tune on the final years. Look at the held-out years once.
- Report sample sizes, both rates, the difference and an uncertainty range that accounts for repeated quarters from one company.
- State the limits, including survivorship bias. If there's no clear result, say so.
- No stock prices, returns or advice. Keep this separate from the daily check.
- One clear chart and a short write-up marked "first pass, not reviewed by Gio yet". Leave "My conclusion" empty for me.

## Stage 7: Government contracts, research only
If Stages 1 to 6 are done, try https://api.usaspending.gov/docs/endpoints for Lockheed, Boeing and Palantir. Write name matching, gaps, delays and a recommendation in docs/usaspending-check.md. Don't add it to the app.

## Finish
- Run all tests, one real check and --public. Confirm the public page has no FINRA or FRED data.
- Check the full diff against main for secrets, my email, personal paths, saved data and debugging code.
- Put a summary at the top of the report: what's done, what isn't, the three most important things to review and how to go back to main.
- Confirm git status is clean, you're on overnight, and pushes went only to origin/overnight (which matches the local branch).
