# Feature inventory: everything the dashboard does before the redesign

Written 2026-12-11 from the page at commit `5ce69a6` (README, `dashboard/*.py`, `SETTING_DEFAULTS`). Stage 1 Step E
ticks every box, so "keep every feature and every number" gets checked against a list. A feature that the redesign
drops on purpose (owner's decision 4) is marked **dropped**, with the reason.

## Whole page
- [ ] Header counts (filings, companies, findings by strength) and the big headline with key figures (`hero` setting)
- [ ] Sector filter that applies to every section, with counts that follow it
- [ ] Section counts on each tab (`tabCounts`)
- [ ] Open section kept in the address (`#filings`, `#big`): back button, bookmarks, reopen on the last one (`startTab`)
- [ ] Self-contained `dashboard.html`: opens offline from disk; `--serve` adds FRED, the Run buttons and auto-refresh
- [ ] Auto-refresh of the open page when a check finishes (`--loop` / `--serve`)
- [ ] Public copy (`--public`): same page without FINRA, FRED, prices, Finnhub, predictions, Run panel, findings log
- [ ] One tooltip for every chart, which follows the mouse or sits on the mark when you tab to it
- [ ] Every finding: ticker, date, sentence, numbers, source link, strength + the rule's reason

## Sections
**Workspace → becomes the Company page**
- [ ] Watchlist (↑/↓, `j`/`k`), ordered by how much there is to look at; sort by strongest, A–Z or count
- [ ] Daily price chart (private) with findings flagged on their dates; findings on a time axis on the public copy
- [ ] Overlays: 50/200-day averages, daily return, 20-day volatility, drawdown (private)
- [ ] Quarterly fundamentals chart: revenue, net income, operating margin, free cash flow (both copies), with the
      "worked out from year-to-date totals" note
- [ ] Event lane: insider buys ▲ / sales ▼, Form 144s, 13G/13D, findings, each linking to its filing
- [ ] Timeframes 1Y / 3Y / All
- [ ] Findings rail
- [ ] Panels: numbers by quarter, insiders, owners (5%+), news, headlines, filings
- [ ] Meters: the company's findings, independent kinds lining up, which public sources have data
- [ ] Esc from any section comes back here

**Big picture → Overview**
- [ ] New since you last looked + Mark as seen (localStorage)
- [ ] My pinned companies
- [ ] Where to look first (`bpTop` 3–12; top six per sector when a sector is picked)
- [ ] Recent checks, 7 days (from the findings log; private)
- [ ] Newest high findings
- [ ] Across the market: sector revenue growth, place among all large companies, insider buying/selling 12 months,
      kinds of finding last 30 vs 30 before
- [ ] Oil and gas tiles (EIA) and the headline list (Fed RSS, GDELT topics; Finnhub private only)
- [ ] Paper predictions panel (`bpPaper`, private only)
- [ ] FRED economy box with FRED's notice (only with `--serve`, never saved)
- [ ] Each panel can be switched on/off (`bp*` settings)

**Findings**
- [ ] Overview charts (`charts`, `chartCols`): convergence, findings by week (click a square → company), insider
      trades by week per sector, sector margins vs the market middle, revenue growth by sector, revenue vs net
      income, accounting checks, news, short volume
- [ ] Cards, strongest first; filters by strength, kind, sector; `findFirst` then "Show all"
- [ ] Company deep-dive panel: findings timeline, quarterly trends, free cash flow, insider trades, 5%+ owners,
      place among large companies

**Insider tape** — [ ] every saved open-market buy/sale, newest first, log-scale size bar, Buys/Sales filter, sector filter

**Live crawl** — [ ] spider walks a real filing, highlights each line used; report with each number ✓ or
"double-check it"; autoplay, speed, spider colours (16); Space pauses; crawler pop-out takes the report too

**Read a document** — [ ] drop in your own filing; the spider reads it in the browser

**Companies** — [ ] a card per company: insider buys/sales last year, next report due; click to filter; pin ☆;
sort (default / findings / due / name); cards or compact

**Compare** — [ ] two companies side by side: latest revenue, net income, operating income and margin, cash (with
period, and a warning when one is a year and the other a quarter), insider trades, findings by strength, strongest findings

**Filings** — [ ] everything saved, newest first, search (`/`), paging (`rows`)

**Data coverage** — [ ] each source's saved data as bars on one time axis, counts and limits

## Run panel (`--serve`)
- [ ] Check now, Keep checking (5/15/30/60), Fill in news, Rebuild the page, Fill in all news, Check every day
      (launchd on/off + time), Companies watched (add/remove with Undo), Stop
- [ ] Live output of the running job; notification when a run finishes (`runNotify`)
- [ ] Start + block progress bar + "Check complete" results screen + Last check (Pixel terminal, private) —
      **kept, restyled**, moved to the Crawler section and the Overview

## Settings and customisation (localStorage)
- [ ] Section order and which sections show; folding a section to its heading
- [ ] Text size s/m/l, density roomy/compact, page width, sticky bar, motion on/off
- [ ] Pins
- [ ] Pop-out any section or chart (⧉): size, reopen where left, keep on top, forget places; `+ − 0` text size inside
- [ ] Browser notifications for new filings (all / pinned only)
- [ ] Save settings to a file, load from a file, reset
- [ ] Layouts: Tabs / One long page / Pixel terminal — **dropped (decision 4)**: one sidebar layout replaces them
- [ ] 32 colour themes — **dropped (decision 4)**: dark/light; old themes may return as token sets that pass AA
- [ ] Highlight colour (8) — kept as the accent choice, if the picked direction allows it
- [ ] Pixel terminal arcade pieces (Silkscreen, rarity names, Legendary drop, CRT, 8-bit sounds) — **dropped (decision 4)**

## Keys
- [ ] `1`–`9` sections, `←`/`→` between tabs, `R` Run, `T` colours (becomes the dark/light toggle), `/` filings
      search, `⌘K`/`Ctrl K` jump, `Space` pause crawl, `,` settings, `?` keys, `Esc` close
- [ ] `j`/`k` watchlist; `[` `]` watchlist / findings; `⇧1` `⇧3` `A` timeframes; `D` dock (dock → run log in Crawler)
- [ ] A test that no two keys collide
