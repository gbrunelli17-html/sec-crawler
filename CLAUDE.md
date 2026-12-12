# SEC crawler: rules for AI coding sessions

Claude Code reads this file at the start of every session in this folder. Keep it short and true.

## What this is
A Python tool that watches 61 companies (`watchlist.txt`, read by `watchlist.py` into `SECTORS`), reads their SEC filings and outside data,
finds what stands out, shows it on `dashboard.html`, and exports Markdown notes.
- `sec_crawler.py`: fetching (SEC via `get()`), the main check, the command-line entry points
- `page.py`: formatting and `write_dashboard()` (handed back out as `sec_crawler.write_dashboard`; load it through `sec_crawler`)
- `schedule.py`: `install`/`status`/`remove` a daily launchd job (Mac) that runs `sec_crawler.py --daily` (the check, then the simulated paper step, its weekly summary in `data/paper/weekly/` and a notification); logs in `logs/`
- `server.py`: `--serve`, the local server (127.0.0.1 only) that serves the dashboard and fresh FRED numbers
- `predictions.py`: paper predictions (written RULES table, append-only log, scoring vs "always up" / "repeat the last move");
  shown only by `dashboard/predictions_view.py` on the private page
- `notes.py`: the Markdown notes export (folder from `NOTES_FOLDER` in `.env`); borrows helpers from `sec_crawler.py`
- `findings/`: `rules.py` (filing/insider rules, rarity, `build_findings`), `accounting.py` (quarterly checks),
  `convergence.py` (independent kinds of source lining up; runs last), `alerts.py` (Mac notification for new high findings), `log.py` (append-only findings log; raise `RULE_VERSIONS` when a rule changes), `__main__.py` (`python3 -m findings`)
- `dashboard/site.py` + `site_data.py` + `static/` (`site.js`, `site.css`, `base.css`, `tokens.css`, `web.js`): the site.
  One self-contained `dashboard.html`, hash-routed: hubs Markets, Research, Data, Tools, Crawler; company pages
  (`#company/NVDA/risk`); Inter font, dark/light (`T`). `site_data.build` makes one JSON object the pages draw from;
  private-only parts (Tiingo stats, study, paper, provider names) only go in when `public` is False
- The sections built before live on as blocks (`.blk[data-blk=...]`) that pages show: `crawler.py` (spider, live crawl,
  Read a document, cards, filings list), `workspace.py` (a company's Overview: watchlist, uPlot chart, findings rail;
  prices private only), `view.py` (every chart, findings, deep-dives), `settings.py` (Settings drawer, pop-outs, pins,
  folding; localStorage), `tape.py`, `heatmap.py`, `coverage.py`, `compare.py`, `headlines_view.py` (no Finnhub in
  public), `big_picture.py`, `controls.py` (Run panel), `predictions_view.py` (private only), `themes.py` (spider
  colours and the data shades)
- Quant lab (`docs/quant-plan.md`; report in `docs/quant-report.md`, git-ignored): `quant.py` (stats, stdlib only; maths
  in `docs/quant-math.md`), `timing.py` (`public_at`, first open after it; `LookAhead`), `research/replay.py`
  (rules on the past, point in time), `research/event_study.py` (frozen rules: `docs/event-study-rules.md`; held-out
  2026 run once on 2026-12-12), `paper/` (simulated trading: `strategy.py` rules, `engine.py`, `weekly.py`;
  `python3 -m paper [--backtest]`), `findings/news_flags.py` (stories, 8-K without news, news without 8-K)
- `sources/`: `tiingo_prices.py` (past daily prices, needs `TIINGO_API_KEY`; "Internal Use Only": private page only;
  five years per ticker plus SPY (the benchmark), then gaps; `prices.merge_day` never overwrites a saved day), `sec_documents.py` (reads the actual filing documents; fetches via `sec_crawler.get`), `sec_text.py` (press releases, risk factors, red flags), `xbrl_series.py` (quarterly history),
  `news.py` (GDELT), `shorts.py` (FINRA off-exchange short volume), `short_interest.py` (FINRA short interest, twice a month), `macro.py` (FRED, needs `FRED_API_KEY`; in memory only),
  `frames.py` (SEC frames: every large company's revenue and margins, to place the watched ones),
  `insider_history.py` (SEC insider data sets, 12 quarters, watched companies only; history for the insider rules)
  `holdings_13f.py` (SEC Form 13F data sets: big funds' holdings, newest two quarters; CUSIPs from each company's own 13G/13Ds)
  `headlines.py` (one store for all headlines: titles and links only, copies merged), `fed_rss.py` (Fed RSS),
  `gdelt_topics.py` (GDELT oil/gas/economy/world searches), `finnhub_news.py` (needs `FINNHUB_API_KEY`; personal use only,
  never public), `prices.py` (daily closes from Finnhub's quote, same key; a close is saved only after the session ends),
  `eia.py` (oil and gas prices and stocks; needs `EIA_API_KEY`; the key is in EIA's URL, so errors are scrubbed)
- Caches (git-ignored) in `data/`: `filings.json`, `findings.json`, `news.json`, `shorts.json`, `short_interest.json`, `frames.json`,
  `tickers_cache.json`, `insider_history.json`, `replay_findings.json`, `event_study.json`, `study/`, `paper/`, `holdings_13f.json`, `headlines.json`, `energy.json`, `prices.json`, `predictions_log.jsonl` (append-only), `crawler.lock`, `findings_log.jsonl` (append-only, never rewritten). Paths are set once near the top of `sec_crawler.py`.
The plan and what was checked about each API are in `docs/plan-next-stages.md`.

## How the owner works
- Learning Python: simple code, comment the *why*, and explain what you built in plain words after each stage.
- One stage at a time: run it for real, show the actual output, commit, then stop until told to continue.
- Data-heavy UI: real charts, colorblind-checked colors (buys/up `#2bb3a3`, sales/down `#f0703c`, highlight amber, the rest gray).
  Light mode uses darker shades of the same hues (`tokens.css`, `themes.DATA`); `tests/test_themes_contrast.py` checks them.

## Hard rules
- Never make up data. If something is missing, leave it out or say it's missing.
- Say what happened, not what to do: no buy/sell advice, no claiming one thing caused another.
- Predictions (owner's decision, 2026-12-08) are paper research only: up / down / "no clear signal" over 1 and 5
  trading days, from simple written rules, logged append-only before the result is known, scored against
  "always up" and "repeat the last move" with the count shown. No buy/sell wording, no confidence % until enough are
  scored, no brokerage or trades. Never in notes, the public copy or the README. FRED never feeds them.
- Paper trading (owner's decision, 2026-12-11, `docs/quant-plan.md`) is simulated research only: fake money in
  `data/paper/`, no brokerage, no real orders, ever. Labelled "simulated" wherever it shows; backtest and live paper
  kept apart. Written as "the strategy's simulated position", never "buy X". Never in notes, the public copy or the
  README; its weekly summary stays in `data/paper/` and the Paper page. No fill before the first open after a
  signal's `public_at`.
- Check each API's current official docs (and a real response) before coding against it.
- Official APIs and public data files only. No scraping sites that block bots, no paywalls/logins, no saving news article text.
- SEC requests go through `get()` in `sec_crawler.py` (under 10 per second, contact from `.env`). `check()` holds
  `data/crawler.lock`, so two checks never run at once; keep any new SEC-fetching entry point behind it.
- One broken source must never crash the crawler: catch, print one line, carry on.
- Don't break the spider animation, document upload, pop-out window, filings list or sector filter.
- Notes: only write between `<!-- crawler:start -->` and `<!-- crawler:end -->` in company notes. Never touch anything outside them.
  Notes are marked `sensitivity: public`: public sources only (`notes.is_private` keeps FINRA-based findings out; no
  Tiingo/Finnhub prices or headlines, no FRED, no predictions). `notes.company_detail` writes the "In depth" part.
- The notes folder is the owner's own: its path lives in `.env` (`NOTES_FOLDER`), never in code, docs or commits.
- Every finding: ticker, date, one plain-English sentence, the actual numbers, a source link, strength low/medium/high with the rule that set it.
- FRED numbers are never saved: no cache file, nothing in findings.json, dashboard.html or notes. Fetched fresh
  by `server.py` when the page is viewed, kept in memory only. Keep FRED's notice on the page; the key never reaches it.
- Insider history is the SEC data sets' last 12 quarters plus every Form 4 since; saved Form 4s (tape, charts) are
  fewer before that. Never describe either as a complete history.
- The dashboard is private: nothing goes online (no GitHub Pages, no hosting) unless the owner asks, and then only
  visible to the owner.
- Secrets live in `.env` only (git-ignored). Never put the owner's email or keys in code, commands or commits.

## Commands
- `python3 sec_crawler.py` (check once), `python3 sec_crawler.py --loop` (keep checking),
  `python3 sec_crawler.py --serve` (dashboard at http://127.0.0.1:8000 with fresh FRED numbers; add `--loop` to keep checking)
- `python3 -m findings` (print findings from saved data, no internet)
- `python3 sec_crawler.py --public` (public/index.html for a website: no FINRA, no FRED; it refuses to save if FINRA gets in)
- `python3 check_public.py` (builds the public copy and checks it for anything private; never uploads)
- `python3 readme_numbers.py` (refresh the README's "What it found" counts; counts only, never FINRA/FRED values)
- `python3 -m paper` (live paper, simulated), `python3 -m paper --backtest`, `python3 research/event_study.py`
- `python3 -m unittest discover tests -v` (tests use made-up data only)

## Known limits
- GDELT often refuses requests (HTTP 429). News fills in over several checks; never show "not fetched" as "no news".
- Two FINRA numbers, never mixed up: `shorts.py` is daily off-exchange "short volume" (never call it short interest);
  `short_interest.py` is "short interest" (shares sold short on a settlement date). FINRA short interest is for
  personal use only: save only watched rows, and never put its numbers in the README, screenshots or anything public.
