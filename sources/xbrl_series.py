"""
sources/xbrl_series.py: quarter-by-quarter history for a company, from the SEC's XBRL "companyfacts" file.

The crawler already downloads companyfacts (https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json)
to read the latest report's numbers. This turns the same file into short histories, so the accounting
checks can look at trends over 8+ quarters, not only "now vs a year ago".

Each fact in companyfacts looks like (checked on AAPL's real file):
    {"start": "2026-03-29", "end": "2026-06-27", "val": 29789000000, "accn": "...", "fy": 2026,
     "fp": "Q3", "form": "10-Q", "filed": "2026-07-31", "frame": "CY2026Q2"}
"start" is missing for balance-sheet numbers (a value on one day, like cash).

No downloading here: sec_crawler.py hands the parsed file in, so tests can use made-up facts.
"""

from datetime import date

VERSION = 3   # bump to rebuild every company's history after changing this file. 3: net income and cash flow
KEEP = 12     # quarters kept per metric (3 years)

# (label, XBRL tags tried in order, unit, kind). Companies switch tags over the years, so each
# quarter takes the first tag in the list that has it. "flow" = over a period, "instant" = on one day.
SERIES = [
    ("Revenue", ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"], "USD", "flow"),
    ("Gross profit", ["GrossProfit"], "USD", "flow"),
    ("Operating income", ["OperatingIncomeLoss"], "USD", "flow"),
    ("Receivables", ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"], "USD", "instant"),
    ("Inventory", ["InventoryNet"], "USD", "instant"),
    # an average over the quarter, so a 4th quarter can't be worked out by subtraction like revenue can
    ("Diluted shares", ["WeightedAverageNumberOfDilutedSharesOutstanding"], "shares", "average"),
    ("Long-term debt", ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"], "USD", "instant"),
    ("Cash", ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"], "USD", "instant"),
    # profit and cash: net income is usually reported per quarter; the cash flow statement only year to date
    ("Net income", ["NetIncomeLoss", "ProfitLoss"], "USD", "ytd"),
    ("Operating cash flow", ["NetCashProvidedByUsedInOperatingActivities",
                             "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"], "USD", "ytd"),
    # a payment, so a positive number is money spent
    ("Capital spending", ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"], "USD", "ytd"),
]


# Impairment-only tags (checked against the 61 watched companies' real files). Left out on purpose:
# "RestructuringSettlementAndImpairmentProvisions" mixes in layoffs and settlements, and the
# "...AccumulatedImpairmentLoss" tags are running totals over many years, not this year's charge.
IMPAIRMENT_TAGS = ["AssetImpairmentCharges", "GoodwillAndIntangibleAssetImpairment", "GoodwillImpairmentLoss",
                   "ImpairmentOfIntangibleAssetsExcludingGoodwill", "ImpairmentOfIntangibleAssetsIndefinitelivedExcludingGoodwill",
                   "ImpairmentOfIntangibleAssetsFinitelived", "ImpairmentOfLongLivedAssetsHeldForUse",
                   "ImpairmentOfLongLivedAssetsToBeDisposedOf", "OtherAssetImpairmentCharges"]


def days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _latest_filed(rows):
    """Several facts can share an end date (later filings repeat or restate them): keep the newest one."""
    best = {}
    for r in rows:
        key = (r.get("start"), r["end"])
        if r.get("form") in ("10-Q", "10-K", "10-Q/A", "10-K/A") and (key not in best or r["filed"] > best[key]["filed"]):
            best[key] = r
    return list(best.values())


def quarters_from_tag(rows, kind):
    """{end date: (value, derived)} for one tag.
    flow: 3-month facts as reported. Companies rarely report the 4th quarter by itself, so it's worked out
    as the full year minus the first nine months (same start date); those points are marked derived.
    ytd: the cash flow statement is year to date (3, 6, 9, 12 months from the same start), so each quarter is that
    number minus the one three months shorter; marked derived. A quarter reported by itself is used as it is."""
    rows = _latest_filed(rows)
    out = {}
    if kind == "ytd":
        for r in rows:   # quarters reported by themselves (and the first quarter, which is 3 months to date)
            if "start" in r and 70 <= days(r["start"], r["end"]) <= 110:
                out[r["end"]] = (r["val"], False)
        by_start = {}
        for r in rows:
            if "start" in r and days(r["start"], r["end"]) > 110:
                by_start.setdefault(r["start"], []).append(r)
        for start, longer in by_start.items():
            shorter = {r["end"]: r for r in rows if r.get("start") == start}
            for r in longer:
                if r["end"] in out:
                    continue
                prev = next((s for e, s in shorter.items() if 70 <= days(e, r["end"]) <= 110), None)
                if prev:
                    out[r["end"]] = (r["val"] - prev["val"], True)
        return out
    if kind == "instant":
        for r in rows:
            if "start" not in r:
                out[r["end"]] = (r["val"], False)
        return out
    three = [r for r in rows if "start" in r and 70 <= days(r["start"], r["end"]) <= 110]
    for r in three:
        out[r["end"]] = (r["val"], False)
    if kind == "flow":
        nine = {r["start"]: r for r in rows if "start" in r and 250 <= days(r["start"], r["end"]) <= 290}
        for y in rows:
            if "start" in y and 340 <= days(y["start"], y["end"]) <= 380 and y["end"] not in out:
                n = nine.get(y["start"])
                if n and 70 <= days(n["end"], y["end"]) <= 110:
                    out[y["end"]] = (y["val"] - n["val"], True)
    return out


def _in_filing(gaap, tags, accession):
    """{(start, end): (value, tag)} for period facts that came from this one filing.
    Where several tags cover the same period, the largest is kept: a total tag (AssetImpairmentCharges)
    often includes the goodwill and intangible parts, so adding them up would count things twice."""
    out = {}
    for tag in tags:
        for r in gaap.get(tag, {}).get("units", {}).get("USD", []):
            key = (r.get("start"), r["end"])
            if r.get("accn") == accession and key[0] and (key not in out or r["val"] > out[key][0]):
                out[key] = (r["val"], tag)
    return out


def impairment(gaap, accession):
    """The impairment charge the latest report tagged for its fiscal year to date (the longest period
    ending on the report's date: 9 months in a 3rd-quarter 10-Q, the full year in a 10-K), with revenue
    over the same months and the same months a year earlier. Only numbers from that one filing are used.
    -> {"status": ...} when there's nothing to use; the dashboard shows that status, never a made-up 0."""
    if not accession:
        return {"status": "no report"}
    imp = _in_filing(gaap, IMPAIRMENT_TAGS, accession)
    if not imp:
        return {"status": "not tagged"}
    end = max(e for _, e in imp)
    start = min(s for s, e in imp if e == end)            # the longest period = fiscal year to date
    value, tag = imp[(start, end)]
    rev = _in_filing(gaap, SERIES[0][1], accession)       # SERIES[0] is Revenue
    n = days(start, end)
    # the comparison column: same length of period, ending about a year earlier, from the same filing
    ago = next(((k, v) for k, v in imp.items() if 350 <= days(k[1], end) <= 380 and abs(days(*k) - n) <= 10), None)
    rev_ago = rev.get(ago[0]) if ago else None
    return {"status": "ok", "start": start, "end": end, "value": value, "tag": tag,
            "revenue": rev[(start, end)][0] if (start, end) in rev else None,
            "year_ago": ago[1][0] if ago else None, "revenue_year_ago": rev_ago[0] if rev_ago else None}


def build(facts, accession=None):
    """-> {"v", "series": {label: [[end, value, derived], ...]}, "tags": {label: [tags used]}, "missing": [labels]}
    Only the last KEEP quarters are kept. A metric the company doesn't tag is listed in "missing", never filled in."""
    gaap = (facts or {}).get("facts", {}).get("us-gaap", {})
    series, tags, missing = {}, {}, []
    for label, concepts, unit, kind in SERIES:
        merged, used = {}, []
        for c in concepts:
            rows = gaap.get(c, {}).get("units", {}).get(unit, [])
            got = quarters_from_tag(rows, kind)
            new = {e: v for e, v in got.items() if e not in merged}
            if new:
                merged.update(new); used.append(c)
        if not merged:
            missing.append(label)
            continue
        ends = sorted(merged)[-KEEP:]
        series[label] = [[e, merged[e][0], merged[e][1]] for e in ends]
        tags[label] = used
    return {"v": VERSION, "series": series, "tags": tags, "missing": missing, "impairment": impairment(gaap, accession)}


def year_ago(points, end):
    """The point about a year before `end` (350 to 380 days), or None."""
    return next((p for p in reversed(points) if 350 <= days(p[0], end) <= 380), None)


def at(points, end, slack=10):
    """The point on (or within `slack` days of) a date, so a balance-sheet value lines up with a quarter end."""
    return next((p for p in points if abs(days(p[0], end)) <= slack), None)
