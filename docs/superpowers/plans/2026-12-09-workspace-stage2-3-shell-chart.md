# Workspace Stages 2+3: Shell and Price Chart Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The page opens on a new Workspace view: watchlist left, the selected company's price chart (candles/line, ranges, drag-zoom, crosshair, finding flags) in the middle with its existing deep-dive panels under it, and its findings on the right.

**Architecture:** `dashboard/workspace.py` builds one JSON payload (companies in watchlist order, findings per company, daily prices per company) and the Workspace section's HTML/CSS/JS; `page.py` puts it in a new section `ws` (first in the tab order, so BLOCKS/ANCHOR/order apply as CLAUDE.md requires). The chart is uPlot (vendored, `dashboard/vendor/`), inlined by `page.py`. Tabs under the chart reuse the existing deep-dive panel (`<template id="dd-T">`) until stage 4 ports them.

**Tech Stack:** Python 3.13, plain JavaScript (no build), uPlot 1.6.32 (MIT), unittest, headless Chrome screenshots.

**Spec:** `docs/superpowers/specs/2026-12-08-workspace-design.md`

## Global Constraints

- No made-up numbers: days without a saved price are gaps; the public copy has no prices at all.
- Prices (Tiingo/Finnhub) only on the private page; `PUBLIC_NEVER`/`check_public.py` already catch "tiingo"/"finnhub"; the payload's prices key is `px` and is omitted when `public=True`.
- Colours come from the theme's CSS variables (`--bg --card --card2 --line --line2 --text --dim --faint --amber --lit`); up `#2bb3a3`, down `#f0703c`, high flags amber, others gray. Never a fixed hex for surfaces in JS.
- No advice words, no "because". Flags say what was found and when.
- The spider, document upload, pop-outs, filings list and sector filter keep working; the Companies tab stays reachable this stage (removed in stage 5).
- Plain, commented code.

## Review Focus

- A company with no prices (public copy, or not filled yet): the chart area says so; flags still list on a date axis.
- A company with no findings: an empty rail that says "No findings for X yet."
- Sector filter set to a sector, or to pinned companies: the watchlist follows it, and the selection moves to the first shown company if the selected one is filtered out.
- Theme switched while the page is open: the chart redraws in the new colours.
- An address like `#ws/NVDA` or a saved selection for a company no longer watched: falls back to the first company.

---

### Task 1: The payload (`dashboard/workspace.py: payload()`)

**Files:** Create `dashboard/workspace.py`; Test `tests/test_workspace.py`.

**Interfaces — Produces:** `payload(found: list, stats: dict, companies: dict, sector_of: dict, prices: dict, public: bool) -> dict` with keys:
- `cos`: list in watchlist order (ranked as `big_picture.ranked_companies`, then the rest by ticker): `{"t", "name", "sector", "high", "medium", "low", "lined"}`.
- `fd`: `{ticker: [{"d", "s", "rule", "title", "text", "nums", "link", "why"}]}` strongest then newest.
- `px` (private only): `{ticker: {"d": [days], "o": [...], "h": [...], "l": [...], "c": [...], "split": {day: factor}}}`, oldest first, numbers rounded to 4 places, a missing o/h/l is `null`.

- [ ] Tests: `test_watchlist_order_ranked_then_rest`, `test_findings_strongest_then_newest`, `test_prices_oldest_first_with_gaps_kept` (a missing weekday stays missing, no extra day appears), `test_public_has_no_prices` (`"px" not in payload(..., public=True)` and the JSON text has no "tiingo"/"finnhub"), `test_missing_ohl_is_null`.
- [ ] Run, see them fail; implement; run the suite; commit `Workspace payload: companies, findings and daily prices for the new view`.

### Task 2: The Workspace section (HTML, CSS, JS shell) and wiring

**Files:** Modify `dashboard/workspace.py` (`render(payload) -> str`, `CSS`, `JS`), `page.py`, `dashboard/settings.py` (BLOCKS/ANCHOR/order/startTab, migration for saved settings), `dashboard/tabs.py`, `dashboard/template.py` (the `ws` block, `wsFilter()` call in `apply()`), `dashboard/controls.py` (`data-running` on `<html>`). Test `tests/test_workspace.py`, `tests/test_dashboard_page.py`.

- `render()` returns `<div class="sec-h" id="workspace">…</div>` plus `<script type="application/json" id="wsData">` (with `</` escaped).
- Layout: top bar (ticker, name, sector, last close, change, date, spider status shown while `html[data-running="1"]`, "Own window" → `openDeepWindow(t)`), three columns (watchlist 200px / centre / rail 300px), stacking under 1000px.
- Watchlist rows: ticker, daily change with ▲/▼, high count; ↑/↓ and j/k move, Enter opens; selection saved in `S.wsTicker` and in the address `#ws/T`.
- Centre: chart area (task 3) and under it the company's deep-dive panel cloned from `#dd-T`.
- Rail: findings cards (strength, date, sentence, numbers, link, rule).
- Saved settings migration: if `"ws"` isn't in `S.order`, put it first and open on it once (`S.wsIntro`).
- [ ] Tests: `test_render_has_data_and_columns`; page test that `data-blk="ws"` exists, `wsData` parses, and `ANCHOR` has `ws`.
- [ ] Headless screenshot of `#ws` in a dark and a light theme; spider, upload, filings tab still render (screenshot of `#crawl`, `#filings`).
- [ ] Commit `Workspace view: watchlist, company bar, findings rail and the company's panels; opens first`.

### Task 3: The price chart

**Files:** Modify `dashboard/workspace.py` (chart JS), `page.py` (inline `dashboard/vendor/uPlot.iife.min.js` and `uPlot.min.css`); Test `tests/test_workspace.py`.

- uPlot with one series (close) for the line and the scale; candles drawn in a `draw` hook from `o/h/l/c` (body from open to close, wick high–low; up teal, down orange; a day with null o/h/l draws as a tick at the close).
- Ranges 1M 3M 6M 1Y All (default 6M) set the x scale; drag-select zooms, double-click resets to the range.
- Crosshair readout above the plot: date, O H L C, change from the previous close.
- Flags: one marker per finding date under the price, amber for high, gray otherwise, letter of the kind of source; hover shows the finding sentence; click scrolls the rail to that card and highlights it (and clicking a rail card moves the crosshair to that date).
- Split days: a small "split 1:N" label at that date.
- No prices: no uPlot; a note "No prices on this copy" (public) or "No prices saved for T yet" and the flags in date order.
- Theme change redraws (MutationObserver on `<html>` attributes and `style`).
- [ ] Tests: page contains the vendored uPlot only on pages with the workspace, and its licence line; `px` absent on public.
- [ ] Headless screenshots: a company with a split (NFLX), one with findings (BA), a light theme; console has no errors.
- [ ] Commit `Workspace price chart: candles or line, ranges, zoom, crosshair, findings flagged on their dates`.

### Task 4: Real build and checks

- [ ] `python3 sec_crawler.py --rebuild`, `python3 check_public.py`, full test suite; screenshots shown to the owner; stop.
