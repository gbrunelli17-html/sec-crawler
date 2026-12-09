# Quant tab: which companies move together, and how risky each one is

Approved by the owner in chat, 2026-12-09.

## Why
The owner wants "very quant" charts that answer two questions about the 61 watched companies:
**which ones move together**, and **how risky each one is**. Charts describe what happened over the saved
prices; they are not advice and make no predictions.

## Goals
- A new **Quant** tab on the private page with: a correlation heatmap, a "moves with" panel for one company,
  a sortable risk table, and a risk map.
- The maths in plain, commented Python (`quant.py`), tested with made-up prices, readable by an owner learning Python.

## Non-goals
- No new data sources, no index (S&P etc.) data: "the market" here means the other watched companies.
- No predictions, signals, "safe/risky to own", or buy/sell wording; nothing claiming one company moves another.
- Nothing in notes, the README's counts, screenshots, or the public copy (prices are Tiingo "Internal Use Only" and
  Finnhub personal use).

## Anti-goals (a failure even if it works)
- A stock split showing up as a crash or a spike.
- A correlation shown from too few shared days, or a missing value shown as 0.
- Teal/orange used for anything but buys/sales (up/down); amber for anything but highlights.

## Approaches (owner picked A)
- **A. Maths in Python at build time, drawn in the browser** (picked): readable, tested, interactive and themed,
  no new installs (pure Python is fast enough: 61 companies × ~275 days).
- B. Everything in browser JavaScript: same charts, harder to read and test.
- C. matplotlib PNGs: needs numpy + matplotlib, static pictures, no themes or hover.

## Decided
- **Data**: `data/prices.json` closes (`{ticker: {date: {c, pc, o, h, l, src, split?}}}`), ~Nov 2025 onward.
  Daily return = close / previous close − 1, only when the company's previous saved day is the previous market day
  (the market days are every date any company has saved); a gap gives no return rather than a two-day one
  (builder's call, written down here). On a split
  day (`split: f`, marked on its first day) the return is close × f / previous close − 1, so splits are no moves.
- **Correlation** (Pearson) of daily returns for every pair, over the dates both have. Under **120** shared returns:
  no value (blank cell, the hover says why).
- **Heatmap order**: similar companies side by side (simple average-linkage clustering on 1 − correlation, pure
  Python); a sector colour strip along the edge; hover shows the pair, the correlation and the days used.
- **Moves with**: pick a company; its 5 highest and 5 lowest correlations; a 60-day rolling correlation line with a
  chosen partner (a point needs at least 40 shared returns in its 60 days; builder's call).
- **Risk numbers per company** (all from saved closes, "past ~13 months"):
  - volatility: standard deviation of daily returns × √252 (annualised, %);
  - beta vs the equal-weight average return of the other watched companies that day;
  - worst drop from a high (max drawdown, %, with the high's and the low's dates);
  - worst day (%, date);
  - "on 5% of days it fell more than X%" (5th percentile of daily returns).
- **Risk map**: volatility (x) × beta (y), one dot per company, hover names it.
- **Colours**: the heatmap uses its own diverging pair with a gray middle, checked with the dataviz validator in
  dark and light themes; not teal/orange.
- **Private only**: the tab and its data are left out of `--public`; `check_public.py` refuses a page with the
  quant data key.
- **Stages**, stopping after each: 1) `quant.py` + tests; 2) the tab with heatmap and "moves with";
  3) risk table, risk map, README section.

## Left to the builder
- Exact panel layout and sizes within the tab, the clustering's tie-breaking, the diverging colours (as long as
  they pass the validator), and the tab's place in the order (after Compare is suggested).
