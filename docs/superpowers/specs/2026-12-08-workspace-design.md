# Design: the company workspace (dashboard redesign)

Date: 2026-12-08. Status: approved by the owner 2026-12-08 (reviewed by a builder; the owner's answers are in).

## Intent and why

The owner wants to open the dashboard in the morning and **see one company's charts and findings at a glance**.
Today the page is nine tabs of report-style sections: a company's picture is spread across the Companies tab, its
deep dive, the Findings tab, the Tape and the Filings list. The new default view is a dense trading-style
workspace (dark by default, following the chosen theme): a watchlist on the left, one company in the middle with its price chart and its findings pinned on the
dates they happened, and that company's findings listed on the right.

The owner chose layout A ("Workspace") from three mockups, and chose to rebuild the page as a JavaScript app with a
chart library rather than keep drawing charts as SVG in Python.

## Goals

- One company's price, findings and supporting charts visible together, without scrolling, on a laptop screen.
- Move through companies fast: arrow keys in the watchlist, ⌘K to jump to any company, a sector filter.
- A real price chart: about a year of daily prices from the first day, candles or a line, drag to zoom, a crosshair
  with the numbers under the cursor, range buttons (1M, 3M, 6M, 1Y, All).
- Findings pinned on the chart as flags on their dates; clicking one highlights it in the findings list and the
  reverse.
- The page still opens by double-clicking `dashboard.html` (no server needed); `--serve` adds what it adds today.

## Non-goals

- No live or intraday prices, no streaming. Daily closes only.
- No drawing tools, indicators or technical analysis (moving averages, RSI and the like).
- No new kinds of finding in this project, and no changes to the finding rules.
- No hosting. The dashboard stays private.

## Anti-goals (a failure even if it works)

- Any made-up number. Days without a saved price are gaps in the chart, never filled in.
- Anything that reads as advice or a reason: no "buy"/"sell", no "because", no arrows suggesting where a price goes.
- Breaking the spider animation, document upload, pop-out window, filings list or sector filter.
- A copy of another product's look: no logos, names, colour schemes or icons lifted from any trading site. The names of
  sites that inspired the look never appear in commits, code or docs.
- Price data, Finnhub data, FINRA data or paper predictions reaching the public copy.

## Constraints (from CLAUDE.md and the owner)

- Hard rules in CLAUDE.md apply unchanged: no invented data, no advice or causation, FRED never saved, secrets only in
  `.env`, one broken source never crashes the crawler, SEC requests only through `get()`.
- Colours: buys/up `#2bb3a3`, sales/down `#f0703c`, highlight amber `#f0b45a`, everything else gray; colorblind-checked
  (run the dataviz validator on any new categorical colours).
- The owner is learning Python and now some JavaScript: plain, commented code; no build step, no npm, no framework.
  JavaScript files are loaded as ordinary `<script>` files or inlined by Python when the page is written.
- **Tiingo terms: "Internal Use Only"** ("you may only use the data for your own personal use and you may not display or
  share the data with another person or organization"). **Finnhub terms: personal use only.** So prices are on the
  private page only.
- All 30 themes (22 dark, 8 light) keep working, in the workspace too (owner's decision). Settings choices
  (localStorage) keep working where they still make sense (see Builder's calls).

## Approaches considered

1. **New default view inside the current Python-generated page**, charts still SVG from Python. Lowest risk, but
   charts stay static (no drag-zoom). Not chosen.
2. **A separate workspace page next to the old dashboard.** Clean slate, but two pages to keep in sync. Not chosen.
3. **Rewrite the page as a JavaScript app with a chart library (chosen by the owner).** The most trading-terminal feel
   (drag to zoom, crosshair, panning). Costs: a large rewrite and one outside library.

Chart library (owner: "whatever you want"; builder's call, recorded here):
- **uPlot (chosen)**, MIT licence, ~50 KB, one file saved into the repo (`dashboard/vendor/uplot.min.js` and its CSS,
  with its licence file). Fast time-series charts with zoom and crosshair; candles and finding flags are small plugins
  written for this project.
- A trading-site library was ruled out: its licence asks for a visible credit naming the site, which clashes with the
  owner's rule about never naming borrowed-from sites on GitHub.
- Apache ECharts was ruled out: about 1 MB and a generic default look.

Price history (owner chose "do both"):
- **Tiingo end-of-day** (free "Starter" plan: 50 requests an hour, 1,000 a day, 500 symbols a month, "30+ Years" of
  history) fills about a year of daily open/high/low/close once per company. Needs `TIINGO_API_KEY` in `.env`.
- **Finnhub quote** (already built in `sources/prices.py`) keeps it current: each check saves the finished day's open,
  high, low and close (today only `c` and `pc` are saved; add `o`, `h`, `l`).

## The design

### Screen

```
┌ [menu] BA  Boeing · Industrials & defense  163.92 −1.07 (−0.6%) Dec 8 close     [Jump to… ⌘K] ┐
├─────────────┬──────────────────────────────────────────────────┬───────────────────────┤
│ Sector ▾    │ [1M 3M 6M 1Y All] [Candles|Line]                   │ Findings 7 │ Lined up │
│ BA  −0.6% 2H│   price chart, drag to zoom, crosshair             │ high Nov 18  3 kinds…  │
│ QCOM +0.5% 4H│      ▲R          ▲O        ▲I ▲3                  │ high Nov 17  3 insid… │
│ PLTR +3.9% 1H│ ──────────────────────────────────────────────  │ low  Nov 13  …         │
│ …           │ [Insider trades][Numbers by quarter][Filings]      │                       │
│             │ [Headlines][Owners & funds][Short data][Paper]     │                       │
│             │   the chosen tab's chart or list                   │                       │
└─────────────┴──────────────────────────────────────────────────┴───────────────────────┘
```

- **Top bar:** a menu button (the other views), the selected company's ticker, name, sector, last close, change and
  its date; the Jump to box (⌘K). Run, Colors and Settings buttons stay at the right as today.
- **Watchlist (left):** all watched companies, ordered as Big picture orders them today (independent kinds of source
  lined up, then high, then medium findings); each row shows ticker, last daily change (up teal, down orange, with ▲/▼
  so colour is never the only cue) and its high-finding count. The sector filter sits above it and filters the list.
  ↑/↓ move the selection; the selection is remembered (localStorage) and in the address (`#BA`).
- **Price chart (centre):** candles by default, a line on request; range buttons; drag to zoom, double-click to reset;
  crosshair readout of date, open, high, low, close. Up candles teal, down orange. Finding flags sit under the price on
  their dates: amber for high, gray for medium and low, one letter for the kind of source; several on one day stack.
  Days with no saved price are gaps. Splits: Tiingo's raw prices are used (they match Finnhub's raw quote); a day with
  a split (Tiingo `splitFactor` ≠ 1) gets a small "split 1:N" mark so the jump isn't mistaken for a move.
  With no prices saved (no keys, or the public copy) the chart area shows the findings on a time axis without prices,
  and says why.
- **Tabs under the chart:** the company's existing deep-dive pieces, redrawn with uPlot where they are charts:
  Insider trades (the trades chart), Numbers by quarter (revenue, margins, the accounting checks' lines), Filings
  (this company's rows of the filings list), Headlines (company headlines and news volume), Owners & funds (5%+
  owners, 13F), Short data (private only: FINRA short volume and short interest, never mixed up), Paper (private
  only: this company's logged calls and results).
- **Findings rail (right):** this company's findings, strongest first then newest: strength, date, the plain-English
  sentence, the numbers, the source link, the rule that set the strength (as today's finding cards). A second tab,
  "Lined up", shows the convergence detail.

### The crawler stays (owner, 2026-12-08: "we need to keep the crawler too")

The crawler itself (sec_crawler.py, its checks, the daily job, the Run panel) does not change in this project.
The spider stays visible: while a check runs, the top bar shows a small spider status (the spider and the company
it's on); clicking it opens the full Live crawl view, which keeps its own menu entry and pop-out window.

### The other views

Big picture, Findings, Tape, Live crawl (the spider), Read a document, Compare, Filings and Coverage move into the
menu. Each opens full width in place of the workspace (Esc or the menu returns to it). In this project they keep
their current content, restyled to the new look; rebuilding them in JavaScript is later work. The spider, document
upload, pop-out windows and the filings list keep working exactly as now.

### Data flow

- Python still writes the whole page. Instead of drawing charts, it writes one JSON block
  (`<script type="application/json" id="data">`) holding companies, findings, filings rows, insider trades, quarterly
  series, headlines, prices and so on, and the app (`dashboard/app/*.js`, inlined by `page.py`) draws everything from it.
- `server.py` is unchanged in role: fresh FRED numbers and the Run panel when served.
- Page size matters (today ~10 MB, served gzipped): the JSON should carry only what the views use; prices are about
  61 × 260 days × 5 numbers.

### New and changed sources

- `sources/tiingo_prices.py`: one request per company for the last ~400 days of daily prices
  (`/tiingo/daily/<ticker>/prices?startDate=...`), into `data/prices.json` alongside Finnhub's days; runs only for
  companies without enough history, so it's a one-time fill (61 requests, inside the 50-an-hour limit over two checks).
  Before coding: read Tiingo's "connecting" docs for how the key is sent (header or URL) and check a real answer.
- `sources/prices.py`: also save `o`, `h`, `l` from the quote. Where Tiingo and Finnhub both report a day, the
  value saved first stays; if the other differs by more than a cent, the difference is printed (never silently merged).
- `predictions.py` keeps reading only `c` and `pc`.

### Public copy

`--public` builds the same app with no prices (Tiingo and Finnhub are personal use), no FINRA, no Finnhub headlines,
no paper predictions; the chart area shows findings on a time axis. `PUBLIC_NEVER` and `check_public.py` gain checks
for Tiingo data (for example the word "tiingo" and the prices block's id).

### Stages (each run for real, shown, committed, then stop)

1. Prices: Tiingo backfill and Finnhub open/high/low; the merged `prices.json`; tests with made-up prices.
2. App shell: the JSON block, the three-column layout, watchlist with keyboard and sector filter, findings rail, menu
   with the old views still reachable; the spider and upload checked.
3. Price chart: uPlot vendored, candles and line, ranges, zoom, crosshair, finding flags linked to the rail.
4. Tabs under the chart, ported to uPlot one by one.
5. Look: the new tokens across the old views, themes reconciled, colorblind check, keyboard and screen-reader pass.
6. Public copy and its checks; README screenshots (with the economy box and private data hidden).

## Decided by the owner

- Layout A (workspace) over a grid of companies or a company page.
- Rebuild as a JavaScript app with a chart library.
- Past prices from a second free source plus Finnhub going forward ("do both").
- Tiingo is fine: the owner makes the free account and adds `TIINGO_API_KEY` to `.env`, and accepts that its
  "Internal Use Only" terms keep the price chart on the private page.
- The workspace follows all 30 themes, light ones included. So from stage 2 on, every colour in the app (panels,
  uPlot axes and grid, candles, flags) comes from the theme's CSS variables, never a fixed hex in JavaScript, and
  every theme gets the colorblind and contrast check. Up/down stay teal/orange in every theme, as today.

## Builder's calls (the owner can overrule)

- uPlot as the chart library; Tiingo as the history source.
- Data embedded in the page so it opens without a server.
- Old views kept as they are inside a menu for this project.
- Candles by default; raw (not split-adjusted) prices with split marks.
- Watchlist order as Big picture's.

- Tiingo also refills gaps: each check, a company whose saved days have a gap of more than 3 weekdays (Mac asleep,
  a missed day) gets one Tiingo request for that stretch, within a budget of 40 requests per check (under the
  50-an-hour limit). A gap Tiingo can't fill stays a gap.
- Each saved day records its source (`"src": "finnhub"` or `"tiingo"`). A Tiingo day never overwrites a day Finnhub
  already saved, so a prediction result shown once never changes; Tiingo only adds days that are missing.
  Paper predictions are scored from any saved day (both sources are the company's real close), and the Paper tab
  says which source each scored close came from.
- The Companies tab is replaced by the workspace. Company pop-outs keep working: "Own window" opens the same page in
  a new window locked to that company (`dashboard.html#BA&solo`), so two companies can sit side by side. The other
  pop-outs (crawler, document reader) are untouched.
- The workspace sits outside the BLOCKS/ANCHOR section system: it is the home view. The menu views keep their
  BLOCKS/ANCHOR entries and order, and "One long page" stays as an option for the menu views only. The 1–9 keys
  open menu views as today; 0 or Esc returns to the workspace.

## Left to the builder

File layout inside `dashboard/app/`, exact sizes and spacing, the palette's exact steps (validated), how JSON is
trimmed for size, the order the tabs are ported in, and test approach for the JavaScript (at minimum: Python tests
that the JSON block holds what the app needs, and a headless-browser screenshot per stage).
