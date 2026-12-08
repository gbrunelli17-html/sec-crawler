# Rule test: does inventory growing much faster than revenue come before falling gross margins?

**First pass, not reviewed by Gio yet.**

This file was written and committed on its own on 2026-12-07, **before any result was computed**. Any later change
to the definitions below gets a dated note saying why, and whether results had been seen at that point.

## The question

After a company's inventory grows much faster than its revenue (what the `inventory_vs_revenue` check flags), does
its gross margin fall over the next four quarters more often than for company-quarters that weren't flagged?

This asks whether the flag is *followed by* a margin drop more often. It does not ask why, and a difference would not
show that one causes the other. No stock prices, returns or advice are involved.

## Data

- The SEC's XBRL `companyfacts` file for each company (`https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`),
  fetched through `sec_crawler.get()` behind the crawler lock, by a separate script (`research/rule_test.py`), never
  by the daily check.
- Tags: revenue = the same list as `sources/xbrl_series.py` (`RevenueFromContractWithCustomerExcludingAssessedTax`,
  `Revenues`, `SalesRevenueNet`); inventory = `InventoryNet`; gross profit = `GrossProfit`.
- **Point in time.** `_latest_filed()` keeps the newest value for each period, so it can use restated numbers that
  weren't public at the time. The test does not use it. For each period it uses the value **as first filed** (the
  fact with the earliest `filed` date), and a quarter's flag only uses facts filed on or before that quarter's own
  report was filed.
- Quarterly revenue and gross profit: 3-month facts as reported. A 4th quarter is the full year minus the first nine
  months, both as first filed, and only once both were public.

## Universe

The 61 companies in `watchlist.txt` (today's list). Companies that don't tag inventory or gross profit (most banks and
insurers, some service companies) drop out on their own. This is a small, hand-picked list of large companies that
exist today, so it has **survivorship bias**: companies that failed or shrank out of view aren't in it.

## Definitions

For each company and fiscal quarter end E (a "company-quarter"):

- **Inventory growth** = inventory at E ÷ inventory about a year earlier (350–380 days) − 1.
- **Revenue growth** = quarterly revenue for the quarter ending E ÷ the same quarter a year earlier − 1.
- **Flagged** = inventory growth − revenue growth ≥ **15 percentage points** AND inventory growth ≥ **10%**. These are
  today's `inventory_vs_revenue` low-strength thresholds (`GROWTH_GAP[0]`, `GROWTH_MIN`), fixed here and not tuned.
- **Gross margin** = gross profit ÷ revenue for the quarter.
- **Outcome: margin fell** = gross margin in the quarter four quarters later (same fiscal quarter a year later, so
  seasons cancel out) is at least **1.0 percentage point** lower than the gross margin at E.
- A company-quarter is used only if all of these exist: inventory at E and a year earlier, revenue at E and a year
  earlier, gross profit and revenue at E and four quarters later, and revenue > 0 in both margin quarters.

## Comparison group

Unflagged company-quarters with the same data available. Two comparisons:

1. Overall: the share of flagged company-quarters whose margin fell, against the share of unflagged ones.
2. Within sector and year: the difference is worked out inside each (sector from `watchlist.txt`, calendar year of E)
   group that has at least one flagged and one unflagged company-quarter, then averaged with weights equal to the
   number of flagged company-quarters in the group. This keeps a bad year for one sector from looking like a rule effect.

## Uncertainty

Quarters from the same company aren't independent (a company flagged one quarter is often flagged the next). The
range is a **cluster bootstrap by company**: draw companies with replacement (2,000 draws, fixed random seed 2026),
keep all of each drawn company's quarters, and recompute the difference. The 95% range is the 2.5th to 97.5th
percentile of those draws. Sample sizes are reported as company-quarters and as distinct companies.

## Years

- **Development years:** quarters ending in 2011 to 2021. Everything is looked at and checked on these.
- **Held-out years:** quarters ending in 2022 up to the last quarter whose four-quarters-later margin has been
  filed. They are computed **once**, after the development results and this file are final, and reported as they
  come out. Nothing is changed after seeing them.

## What counts as a clear result

A "clear" difference here means the 95% range of the within-sector-and-year difference doesn't include 0, in both
the development and the held-out years. Anything else is reported as "no clear result" with the numbers.

## Results

### Development years (2011-2021), computed 2026-12-07

- Company-quarters used: **553**, from **20 companies** (779 in all years). 41 of the 61 watched companies give no
  usable quarter: banks and service companies have no inventory, and many large companies don't tag `GrossProfit`
  (QCOM, WMT, LLY, PFE, CVX, DIS) or tag it only now and then (GM in 12 scattered quarters, COST in 3). They were
  left out as the definitions above say, not filled in another way.
- Flagged: **110** company-quarters from 16 companies; unflagged: **443**.
- Gross margin 1+ point lower four quarters later: **flagged 36.4%**, **unflagged 28.9%**.
- Difference: **+7.5 points**, 95% range (company-clustered bootstrap, 2,000 draws) **−7.4 to +22.0 points**.
- Within sector and year: **+9.6 points**, 95% range **−7.2 to +21.4 points**.
- Both ranges include 0, so the development years give **no clear result**: flagged quarters were followed by a
  margin drop somewhat more often, but with 20 companies that could easily be chance.

Nothing in the definitions was changed after seeing these numbers.

### Held-out years (2022 to the quarter ending 2025-11-02), computed once, 2026-12-07

- Company-quarters used: **188**, from **14 companies**. Flagged: **47** (13 companies); unflagged: **141**.
- Gross margin 1+ point lower four quarters later: **flagged 19.1%**, **unflagged 25.5%**.
- Difference: **−6.4 points**, 95% range **−24.7 to +12.8 points**.
- Within sector and year: **−25.0 points**, 95% range **−41.7 to −2.0 points**.

The held-out years point the other way from the development years: flagged quarters were followed by a margin drop
*less* often. The within-sector-and-year range doesn't include 0 there, but it has the opposite sign to the
development years, so by the rule written above (a clear result needs both periods) this is **no clear result**.
The re-run gave the same development numbers. (38 company-quarters from before 2011 were in neither period.)

## Overall, in plain words

Over about 15 years of 20 large, still-listed companies, inventory growing much faster than revenue was not
reliably followed by falling gross margins. One period leaned one way and the other period leaned the other way.
This is a first pass, not reviewed by Gio yet; it describes what happened in this data and doesn't say why.
![Share of company-quarters whose gross margin was 1+ point lower four quarters later](rule-test-chart.svg)

## Limits

- **Survivorship bias.** Only today's 61 watched companies, all large and still listed. Companies that shrank,
  merged or failed after a flagged quarter aren't here, and that may be exactly where margins fell most.
- **Small and uneven sample.** 20 companies in the development years and 14 in the held-out years; Chips & AI and
  consumer companies make up much of it. 41 companies drop out because they don't tag inventory or `GrossProfit`.
- **Tag changes.** A company switching revenue tags can create a jump between two quarters; the first tag in the
  list wins for each period, as in the app.
- **One threshold, one outcome.** Only the app's low threshold (15 points, 10%) and a 1-point drop four quarters
  later were tested; other cuts weren't tried, on purpose, so nothing was tuned to the data.
- **Point in time, mostly.** Values are as first filed, and the flag only uses numbers public when the quarter's
  report was filed. A 4th quarter needs both the full year and the nine months, so it becomes public with the 10-K.
- **Not causal.** A difference either way wouldn't show that inventory build-ups cause margin changes.

## My conclusion

(Left empty for Gio.)
