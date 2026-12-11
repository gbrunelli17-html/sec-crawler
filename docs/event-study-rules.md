# Event study: the rules, frozen before any result

Written and committed on 2026-12-11, **before any event-study result was computed** (Stage 5 of
`docs/quant-plan.md`). Any later change gets a dated note below saying why, and whether results had been seen.

## The question

After each kind of finding becomes public, how did the company's stock do against SPY over the next 1, 5 and 20
trading days? This asks what happened *after*. It does not say why, a difference would not show that the finding
caused it, and none of it is advice.

## Which findings

- **Live findings:** today's `data/findings.json`, built by the app's own rules.
- **Replayed findings** (decision 6), from `research/replay.py`, run with today's rule code (rule versions:
  `large_sale` 3, `planned_sale` 2, `insider_cluster` 2, `first_buy` 2, every other rule 1, from
  `findings/log.py`'s `RULE_VERSIONS`):
  - **insider rules** (`large_sale`, `first_buy`, `insider_cluster`, `planned_sale`): for every day on which a
    watched company had a Form 4 or Form 144 filed, the rules run as of that day on that company's filings with a
    filing date up to that day (the SEC insider data sets' last 12 quarters plus saved Form 4s and 144s). Nothing filed
    later is visible.
  - **accounting rules** (`receivables_vs_revenue`, `inventory_vs_revenue`, `share_count`, `debt_vs_cash`, `margins`,
    `impairment`, `profit_vs_cash`): for every 10-Q and 10-K filing date since 2021-06-01, the checks run on the
    company's XBRL facts with a `filed` date up to that day, so a later restatement can't leak back.
  - a finding counts once, the first day it would have appeared (same rule, company and source filings).
- Every finding is tagged **replayed** or **live**. When the same finding is both, it counts once, as live.
- Rules built on short-lived sources (news, short volume, short interest, 13F, risk-factor text, red flags,
  ownership filings, sector and market comparisons, convergence) are **live only** and will read "sample too small"
  for a long time. That's expected.

## When a finding could be acted on

`timing.py`: `public_at` = the end of the newest source filing's filing date (New York), or its SEC acceptance time if
later. The **entry** is the open of the first trading day strictly after that date (`earliest_fill`), even if the
filing came out before that day's open. Trading days are SPY's saved days. A price window that touches any day
before the entry makes the study stop with an error (`timing.LookAhead`).

## The outcome

- Windows: **1, 5 and 20 trading days**, counting the entry day as day 1.
- Stock return: from the entry day's **open** to the close of the window's last day, as total return (dividends
  and splits, `quant.py`).
- **Excess return** = the stock's return minus SPY's return over exactly the same days (SPY also from that open).
- An event whose window isn't fully saved (too recent, or a missing day) is left out of that window and counted
  as "window not complete".
- **Overlap:** within one kind and one company, an event whose entry falls inside the window of the event kept
  before it is dropped from that window, so one stretch of prices is counted once.

## Per kind and window

- n (events) and distinct companies;
- average and median excess return;
- hit rate: the share of events that beat SPY;
- a **company-clustered bootstrap 95% range** for the average (2,000 draws, seed 2026, the method in
  `research/rule_test.py`): draw companies with replacement and keep all of each one's events. If the range
  includes 0, the average could easily be chance.
- **Under 30 events: "sample too small".** The average is still listed, but greyed out and never as a conclusion.

## Development and held-out

- **Development:** entries before 2026-01-01. **Held-out:** entries in 2026.
- `python3 research/event_study.py` reports development only. `--held-out` adds the held-out year. It is run
  once, after the development numbers are written down, and the result is written down whatever it says.

## Known weak spots

- **Survivorship bias:** the universe is today's 61 large watched companies.
- **Small samples** for most kinds, even with replay.
- **Replayed is not live:** the rules are today's code applied to the past. A rule tuned after looking at a
  past event would flatter itself. The insider thresholds were set before this study; none are changed for it.
- Insider history is the SEC data sets' last 12 quarters plus saved Form 4s: never a complete history.
- Prices are Tiingo's (Internal Use Only): results show on the private page only.

## Changes after freezing

(none yet)
