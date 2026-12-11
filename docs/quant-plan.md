# Quant plan: from "describe what happened" to a small research lab

Written 2026-12-11 on the `quant` branch, before any code. **The owner approved it on 2026-12-11 and took all six
recommendations in section 0. Stage 1 Step A started the same day.**

The goal: a full UI redesign, a news finder, price and stats data, an event study, and a paper trading account that
tests the crawler's own findings. **Paper money only. No brokerage, no real orders, ever.**

---

## 0. Decisions (all six decided 2026-12-11: each as recommended; a seventh on the look)

Some of the brief clashes with the current hard rules in `CLAUDE.md`, or with what the data can actually support.
These are the owner's calls, not mine. My recommendation comes first in each.

1. **Paper trading against the "no buy/sell" rule.** `CLAUDE.md` says "no buy/sell advice". The predictions rule
   (2026-12-08) says "no brokerage or trades". A paper portfolio that "buys" on findings stretches both.
   *Recommendation:* add a dated owner decision to `CLAUDE.md`, the way predictions got one. It would say: paper
   trades are simulated research, labelled "simulated" everywhere, never in notes, the README's findings or the
   public copy, and written as "the strategy's simulated position", never "buy X".
2. **Weekly digest with paper results (Stage 7).** The weekly digest is a *note*, and notes are
   `sensitivity: public`. They can't hold Tiingo prices (Internal Use Only) or anything simulated, the same rule
   that keeps predictions out of notes. *Recommendation:* put paper-vs-SPY in a separate private weekly summary:
   a section on the Paper page plus `data/paper/weekly/<Monday>.md`, not in the notes folder. The notes digest
   stays as it is.
3. **Green/red vs the current teal/orange.** `CLAUDE.md` fixes up = teal `#2bb3a3` and down = orange `#f0703c`
   because they were checked for colour blindness. Pure green/red is the hardest pair for the most common colour
   blindness. *Recommendation:* keep teal-green and orange-red. They read as "green and red" to most people, and
   they still always carry a + or − sign.
4. **The 32 themes and the Pixel terminal.** The brief says to replace the whole look, including the Pixel
   terminal, but also to keep every feature. The colour picker (32 themes) and the three layouts (Tabs, one long
   page, Pixel terminal) are features. *Recommendation:* one new layout replaces all three. Whatever worked in the
   Pixel terminal moves into the new Company page: chart overlays, the event lane under the chart, strength
   badges, Start + progress + "Check complete", the dock's run log. Its arcade pieces (Silkscreen font, rarity
   names, the Legendary drop, CRT, 8-bit sounds) go. The theme picker shrinks to **dark / light** plus the
   highlight-colour choice. The old themes could come back later as extra token sets in the one CSS file, but only
   ones that pass the contrast test.
5. **How far back prices go.** Today Tiingo fills ~400 calendar days, `prices.py` keeps the newest 400 trading
   days, and no adjusted close or volume is saved. The event study needs findings *and* prices from the same past,
   and insider history goes back 12 quarters. *Recommendation:* 5 years of prices (one request per ticker, well
   inside Tiingo's free limits), with the 400-day trim lifted for Tiingo-backed history.
6. **Where event-study examples come from.** There are **199 findings in `findings.json` today**. Only
   `large_sale` (40) has 30 or more. Every other kind has between 1 and 21. Measured as they stand, almost every
   kind would say "sample too small". *Recommendation:* Stage 5 first **replays the rules on past data, point in
   time**: each past date sees only what was public that day, the way `research/rule_test.py` already uses "as
   first filed" XBRL. This works for the insider rules (12 quarters of SEC insider data sets plus saved Form 4s)
   and the accounting rules (XBRL). Rules built on short-lived sources (GDELT's 3 months, FINRA, 13F with two
   quarters, risk-factor text) stay "live only" and will say "too small" for a long time. That's honest, and the
   report will say it.

7. **The look (owner, 2026-12-11).** The owner picked direction 4, "the web" (`docs/design/direction-4-web.html`),
   which follows a reference site closely (`docs/design/reference-study.md`; its name stays out of the repo). This
   changes decision 4 in one way: **a thin top bar with sections replaces the sidebar.** The rest of decision 4
   stands (one layout, dark/light, the Pixel arcade pieces go). Inter is vendored (SIL OFL).

### The order from here (owner, 2026-12-11)
"Develop the tools and add the crawler back, then get rid of old stuff, then update GitHub completely."

1. **Step B, design system:** direction 4's tokens, Inter, and the web drawing as shared pieces in `dashboard/`.
2. **Step C, the new site from real data:** the four hubs and their pages, plus a fifth section, **Crawler**:
   the live crawl with the spider, Read a document, the filings list, the pop-out and the Run panel (the hard
   rule's five things, restyled, never dropped). Pages whose tool isn't built yet say so ("comes in Stage 4"),
   never sample numbers.
3. **Stages 2 to 6, the tools:** prices, news finder, stats (Lab), event study, paper account and replay, league.
   Each fills its page in the new site.
4. **Clean-up:** the old shell goes (tabs, one long page, Pixel terminal, 32 themes, their tests), after the
   feature inventory is ticked off. README, CLAUDE.md and screenshots updated.
5. **Stage 7 (daily routine)** and `docs/quant-report.md`.
6. **GitHub:** the `quant` branch pushed and merged into `main` by the owner (the brief: never push to main or
   force push myself; the owner pushes with `!`).

---

## What already exists (so it isn't rebuilt)

| Need in the brief | Already here | What's missing |
| --- | --- | --- |
| Daily prices | `sources/tiingo_prices.py` (raw o/h/l/c, split days marked), `sources/prices.py` (Finnhub closes, `merge_day` never overwrites), `data/prices.json`: 61 tickers, 2025-11-03 → 2026-12-10, ~278 days each | adjusted close / dividends, volume, **SPY**, longer history, a coverage view |
| News | `sources/news.py` (GDELT headlines + an existing **spike rule**, 14-day window), `sources/finnhub_news.py`, `sources/headlines.py` (one store, copies merged), `dashboard/headlines_view.py` | per-company News page, 8-K ↔ news matching, news near insider trades/filings, story clustering across outlets |
| Stats | Pixel terminal works out 50/200-day averages, return, 20-day volatility and drawdown **in the browser**. A designed but unbuilt Quant tab (`docs/superpowers/specs/2026-12-09-quant-tab-design.md`, `plans/2026-12-09-quant-tab.md`): correlation heatmap, beta vs the watched basket, drawdown | the maths in tested Python, beta vs **SPY**, Sharpe, `docs/quant-math.md`. **That Quant tab plan is folded into Stage 4 and replaced by this one.** |
| Event study | `research/rule_test.py` + `docs/rule-test.md`: written down before results, as-first-filed data, development/held-out years, company-clustered bootstrap | price-based outcomes, every finding kind, a Research page |
| Something like paper trading | `predictions.py`: up/down calls logged append-only *before* the result is known, scored against "always up" and "repeat the last move" | a portfolio, sizing, costs, an equity curve, a backtest |
| Look-ahead guard | `predictions.py` only logs before the next open. `findings_log.jsonl` records when each finding was **first seen** | **acceptance timestamps aren't saved.** `filings.json` keeps only the filing date, and a finding's `date` is the *event* date (trade date, quarter end), not when it became public |
| Daily routine / alerts | `schedule.py` (launchd → `--daily`), `findings/alerts.py` (high findings), `notes.write_digest` (weekly note) | prices/news/stats/paper steps, paper-trade alerts |
| Charts | uPlot (MIT) already saved in `dashboard/vendor/` with its licence | nothing: Stage 1 keeps uPlot (decision below) |
| Public copy | `--public`, `check_public.py` (refuses FINRA, FRED, "tiingo", the Run panel) | refuse paper, backtest and price-stat keys too |

The page today: 10 sections (Workspace, Big picture, Findings, Insider tape, Live crawl, Read a document,
Companies, Compare, Filings, Data coverage) built from `dashboard/*.py` into one self-contained `dashboard.html`.
That's about 6,000 lines of Python/HTML/CSS/JS. Settings, pins, pop-outs and folding live in localStorage. ⌘K
command bar, `?` help, `/` filings search. 544 tests (the README still says 423).

---

## Rules for the whole thing (from the brief, plus how I'll keep them)

- Branch `quant`. One commit per real piece. `python3 -m unittest discover tests` before every commit, and
  `python3 check_public.py` once the public copy is touched. Never push to main, never force push.
- After every stage: what I built in plain words, the files changed, one small thing to try yourself. Then stop.
- Keys only through `envfile.py`/`.env`. Before coding against a source: read its current docs, terms and rate
  limits, and one real response. Write what I found in the module's docstring, like `tiingo_prices.py` does.
- No made-up data. A failed fetch shows **"missing"**. Stage 1 mockups use sample data, labelled
  **"sample data"** on every screen.
- **No look-ahead.** Every signal gets a `public_at` time. The earliest a paper trade can fill is the **first
  regular-session open strictly after `public_at`**. One shared function, `timing.earliest_fill(public_at,
  trading_days)`, is the only way any backtest, event study or paper trade gets a fill date, and a test proves it.
- Everything simulated carries the word **"simulated"** wherever it shows up. Backtest and live-paper results get
  different labels and different colours, and they never share a chart without a legend.
- `--public` leaves out: prices and anything computed from them (Tiingo is Internal Use Only), paper, backtests,
  event-study results (they're built from prices), Finnhub, FINRA, FRED. `check_public.py` gets a pattern for each
  new data key.
- Works offline from `data/` and with `--serve`. No npm/React/build step. One vendored chart library (uPlot,
  already here).
- Keep the hard rules that aren't changed by section 0: spider animation, document upload, pop-out window,
  filings list and sector filter keep working; FRED is never saved; notes rules unchanged.

---

## Stage 1: full UI redesign (Steps A to E, stopping after A and after B)

### Step A: three directions (stop for the owner to pick)
- First, `docs/design/feature-inventory.md`: every feature, number, key, setting and pop-out the page has today,
  as a checklist. Step E ticks it off, so "keep every feature" can be checked rather than hoped for.
- Three static HTML mockups in `docs/design/`, each showing **Overview, a Company page and the Paper tab**, every
  screen stamped "sample data":
  1. `direction-1-research.html`: **clean research notebook.** Calm, lots of white space, serif headings, numbers
     in mono. Reads like a well-set report.
  2. `direction-2-terminal.html`: **dense pro terminal.** Tight grid, small type, many panels on one screen,
     keyboard-first.
  3. `direction-3-ledger.html`: **"evidence ledger"**, my own pick for this project. Every number sits next to
     its source and its timestamp ("public at 16:42 ET, accession …"), with a timeline spine down the Company page.
     It fits a tool whose whole stance is "show the proof".
- Each is one file with inline CSS, opens offline, no libraries. Screenshots of all three in dark and light.

### Step B: design system (after the pick)
- `docs/design-system.md` + `dashboard/static/tokens.css`. Colours, fonts, spacing, radii, borders and shadows
  are all CSS variables, so the whole look changes from one place.
- Dark by default. The light toggle is remembered in localStorage.
- Numbers in a monospace font with `font-variant-numeric: tabular-nums`. The font is a system stack; I'd vendor a
  font only with your OK and an open licence.
- Gain/loss colours only for gains and losses, always with a + or − sign (see decision 3). One accent colour.
  Strength badges for low / medium / high that differ by shape and text, not just colour.
- `tests/test_themes_contrast.py` is rewritten for the new tokens: every text/background pair meets WCAG AA
  (4.5:1 for body text, 3:1 for large text and chart marks) in both modes.

### Step C: new layout with a sidebar
Sections (yours, with three changes, and why):

| Section | Holds (from today) | Note |
| --- | --- | --- |
| Overview | Big picture: new since last look, pinned, where to look first, recent checks, newest high; FRED (with `--serve`), SPY, paper summary | |
| Findings | Findings cards + overview charts + findings-by-week heatmap | |
| News | Headlines (Big picture's tiles move here) + Stage 3 | empty state until Stage 3 |
| Insiders | Insider tape + insider-by-week chart | |
| Companies | the Companies cards as an index; **one page per company** = today's Workspace (chart, findings rail, number/insider/owner/news/filings tabs) + stats | Workspace becomes the Company page, not a separate section |
| Compare | Compare + Stage 4 stats | |
| Research | Stage 5 event study; `docs/rule-test.md`'s result as its first entry | |
| Paper | Stage 6 | **private only**; labelled simulated |
| Crawler | Live crawl, Read a document, Filings list, **Run panel** | Run moves here (still reachable from ⌘K and `R`) |
| Data | Data coverage + source status + price coverage (Stage 2) | |

Changes from the suggestion: the Run panel lives under Crawler instead of floating; Research opens with the
existing rule test so it isn't empty; Paper is left out of the sidebar entirely on the public copy, not just
emptied.

How: the section builders in `dashboard/*.py` keep producing their data and HTML pieces. The shell
(`template.py`'s page, `tabs.py`, `terminal.py`, `settings.py` layout parts, `themes.py`) is what gets replaced.
The test that keeps `template.py` frozen since the Pixel terminal is retired on purpose, in its own commit.

### Step D: feel
- ⌘K palette (extend `command_bar.py`: companies, sections, finding kinds) and a `?` help popup listing every key.
  A test checks no two keys collide (as `terminal.KEYS` does today).
- One small table helper: click a header to sort, a filter box, and rows drawn only when visible (windowed) for
  long lists (filings, tape), so nothing freezes.
- Charts: **uPlot**, already vendored, **MIT licence** (`dashboard/vendor/uPlot-LICENSE`). Nothing new to
  download. Price charts get marker lanes for filings, insider trades and news.
- Every panel has a loading, an empty ("no insider trades saved for X") and an error/missing state, from one
  shared helper.
- Laptop first. On a phone the sidebar folds into a menu and panels stack (checked at 390 px wide).

### Step E: check it
- Rebuild from real data. Headless Chrome screenshots of every section in dark and light, at laptop and phone
  width. Look at each one and fix what's broken or ugly. Tick every line of the feature inventory.
- `--public` + `check_public.py` pass. README screenshots (public-safe sections only: no prices) and the
  structure section updated. CLAUDE.md lines updated.

---

## Stage 2: prices
- Re-read Tiingo's EOD docs and terms (pricing page, "Internal Use Only", 50 requests/hour, 1,000/day, 500
  symbols/month) and record them. Caching is already allowed for personal internal use. Saved on this Mac only,
  never shown publicly.
- Add **SPY** as the benchmark, plus open/high/low/close, `adjClose`, `volume`, `divCash`, `splitFactor` for every
  ticker. History back to the length decided in decision 5.
- Existing days keep their close (`merge_day` still never overwrites `c`). New fields are *added* to saved days
  only when Tiingo's close for that day matches the saved one within a cent. Otherwise the day is flagged
  "differs" and left alone.
- Returns use our own total-return series built from raw close + dividends + splits, not Tiingo's `adjClose`
  (which changes back in time whenever a new dividend is paid). `adjClose` is kept as a cross-check.
- Data section: one row per ticker with first day, last day, days saved, missing weekdays, and last error.
- Tests: fake Tiingo rows, splits, a dividend, a "differs" day, the budget cap, SPY included.

## Stage 3: news finder
- Sources: GDELT headlines (`news.py`), Finnhub company news (private), 8-K filings (`filings.json` items). Titles,
  outlet, time and link only. Never article text.
- **Story merging:** headlines about the same company within 24 h whose normalised titles share most of their
  words (word-overlap ≥ a fixed threshold, written down and tested) become one story, listing every outlet.
- Flags, each written as a rule with the same finding format (ticker, date, sentence, numbers, link, strength +
  why):
  - **news spike:** reuse `news.py`'s existing spike rule (recent daily average vs the company's own normal),
    extended to Finnhub counts where saved;
  - **8-K, no coverage:** an 8-K with no headline for the company from 1 day before to 2 days after;
  - **coverage, no 8-K:** a high spike with no 8-K in the 5 days around it;
  - **near insider trades/filings:** a story within 2 trading days of a Form 4 trade or a 10-Q/10-K/8-K.
- "Missing" is shown when GDELT refused (429), never "no news". No sentiment scores.

## Stage 4: stats (replaces the 2026-12-09 Quant tab plan)
- `quant.py` (standard library only) + `tests/test_quant.py`: daily returns (split- and dividend-aware), 30- and
  90-day volatility (annualised, ×√252), beta vs SPY, max drawdown with dates, Sharpe (excess over the 3-month
  T-bill; FRED can't be saved, so the rate used is written next to the number. If it's missing, Sharpe is shown
  with a 0% rate and labelled so), correlation with each company in the sector (≥120 shared days or blank).
- `docs/quant-math.md`: each formula in plain words, with a five-day worked example you can check with a
  calculator. The tests use the same example numbers.
- Shown on the Company page and in Compare (side by side), plus the correlation heatmap from the old plan.
  Private only.

## Stage 5: event study
1. **Point-in-time groundwork (the look-ahead fix):**
   - Save each filing's **`acceptanceDateTime`** from the SEC's submissions JSON (and backfill saved filings the
     same way, through `get()` behind the lock).
   - For the SEC insider data sets, which have a filing date but no time, `public_at` is that date's end of day,
     which is never earlier than the truth.
   - Every finding gets a `public_at`: the acceptance time of the newest filing it depends on (accounting rules:
     the 10-Q/10-K; insider rules: the Form 4, not the trade date). The finding's `date` stays as it is.
   - `timing.py`: `earliest_fill(public_at)` = the first 9:30 ET open strictly after `public_at` on a trading
     day.
   - **Test:** a Form 4 for a trade on Monday, accepted Wednesday 17:10 ET, can't fill before Thursday's open. One
     accepted Wednesday 09:00 fills at Thursday's open, never Wednesday's close. A finding whose price window
     touches any day before its `earliest_fill` makes the study raise an error.
2. **Replay:** run the insider and accounting rules as of each past date on as-first-filed data, to get a history
   of findings (decision 6). Each one is tagged replayed or live.
3. **Freeze first:** `docs/event-study-rules.md` is committed **before any result is computed**, like
   `rule-test.md`: finding kinds, rule versions (`RULE_VERSIONS`), windows (1, 5, 20 trading days from the
   `earliest_fill` open), the outcome (return minus SPY over the same window), development/held-out years, tests.
   Any later change gets a dated note saying whether results had been seen.
4. **Results per kind:** n (findings and distinct companies), average and median excess return, hit rate (share
   above SPY), and a significance check: a company-clustered bootstrap 95% range (reusing `rule_test.py`'s
   method), explained as "if this range includes 0, it could easily be chance". **Under 30 examples: "sample too
   small", with no average shown as a conclusion.** Overlapping events in the same company are counted once per
   window.
5. Research page: one row per kind, the frozen-rules link, and survivorship bias stated (today's 61 large
   companies).

## Stage 6: paper trading (simulated)
- `paper/strategy.py`: written rules as a table, like `predictions.RULES`. Which finding kinds open a simulated
  position and in which direction (long only to start; shorting is your call), size (e.g. 5% of equity),
  max 10% per position, max 25% per sector, exit after N trading days or on a stop, cash never below 0.
- Costs: commission $0 + **slippage 5 bps** each way + the spread proxy, written in the rules file and applied to
  every fill.
- `data/paper/`: `trades.jsonl` (append-only: time decided, finding id, rule, why in one sentence, fill price,
  costs), `state.json` (cash, positions), `equity.jsonl` (each day's equity and SPY).
- **Live paper:** after the close, new findings → orders decided and logged; filled at the next open (by
  `earliest_fill`) once that open price is saved. Never filled on a price known when it was decided.
- **Backtest mode:** `python3 -m paper --backtest` runs the same strategy and the same `earliest_fill` on replayed
  findings into `data/paper/backtest/`. It's labelled **"Backtest (simulated, past data)"** in a different colour
  from **"Live paper (simulated)"**, and the two are never merged.
- Paper page: positions, trade log (why + finding link), equity curve vs SPY, Sharpe, max drawdown, all labelled
  simulated. Private only.

## Stage 7: daily routine
- `--daily` (what `schedule.py` runs), after the crawl: prices → news → stats → paper strategy. Each step catches
  its own failure, prints one line and carries on.
- The weekly paper summary goes where decision 2 says.
- Mac notifications (`findings/alerts.py`): new high findings (as now) and "simulated paper trade: …". Nothing
  else.

## At the end
`docs/quant-report.md`: what got built, what the event study found (including "nothing beat SPY" or "samples too
small" if that's what it says), weak spots (survivorship, small samples, replayed vs live, costs guessed), and what
to try next.

---

## Risks I see

- **Stage 1 is the biggest and riskiest by far:** about 6,000 lines of page code reshaped, with a hard rule to
  keep everything working. The feature inventory and per-section screenshots are how I'll keep it honest. It may
  take several sessions inside Step C.
- **Small samples.** Even with replay, many finding kinds will stay under 30 for months. That's the expected,
  honest outcome.
- **Point-in-time data is easy to get subtly wrong** (restatements, 4th quarters worked out from year totals,
  late Form 4s). Every rule's `public_at` gets its own test.
- **Tiingo's "Internal Use Only" terms** mean screenshots in the README can't show prices, stats, research
  results or paper.
