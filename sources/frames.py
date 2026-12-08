"""
sources/frames.py: one number for every company that reports it, from the SEC's XBRL "frames" API.

URL: https://data.sec.gov/api/xbrl/frames/us-gaap/<tag>/USD/<period>.json   (period like CY2026Q3)
Checked on 2026-12-07: the answer is {"tag", "ccp", "uom", "label", "pts", "data": [{"accn", "cik", "entityName",
"loc", "start", "end", "val"}, ...]}, one row per company (OperatingIncomeLoss for CY2026Q3 had 3,822 companies).

What it's used for: placing each watched company among ALL large companies that file with the SEC in US GAAP
(revenue of $1B+ in that quarter), not just among the 61 watched ones.

Things to know:
  - A company is in a quarter's frame only if it reported a ~3-month figure for that calendar quarter. The quarter
    that ends a company's fiscal year is usually only inside its annual figure, so it's missing from that frame
    (Apple is missing from July-September). That's why the two latest quarters are fetched: each company is placed
    in the latest one it appears in.
  - Companies tag revenue differently; the two most common revenue tags are tried, in order.
  - Banks usually tag "Revenues, Net of Interest Expense" instead (checked 2026-12-07: GS, JPM, MS and WFC do).
    It's tried last, only for companies with neither common tag, so everyone else is measured as before.
    Banks don't tag operating income, so they get growth and profit margin only.
  - Some companies are still not placed (Citigroup tagged none of these in 2026). Left out, not guessed.
The requests go through sec_crawler's get() (passed in), so they count toward the SEC's 10-per-second limit.
"""

from datetime import date

REVENUE_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenuesNetOfInterestExpense"]
PROFIT_TAGS = {"op_margin": "OperatingIncomeLoss", "net_margin": "NetIncomeLoss"}
BIG = 1_000_000_000       # "large company": $1B+ revenue in the quarter
MEASURES = {"growth": "Revenue growth from a year earlier", "op_margin": "Operating margin", "net_margin": "Profit margin"}


def recent_quarters(today):
    """The two latest calendar quarters that ended at least 40 days ago (time for most 10-Qs to be filed)."""
    y, q = today.year, (today.month - 1) // 3   # q = quarters fully finished this year
    out = []
    while len(out) < 2:
        if q == 0:
            y, q = y - 1, 4
        end = date(y, 3 * q, 30 if q in (2, 3) else 31)
        if (today - end).days >= 40:
            out.append((y, q))
        q -= 1
    return out


def label(y, q):
    return f"CY{y}Q{q}"


def refresh(cache, get, today=None):
    """Fetch the frames once a day (more companies appear as they file). Returns how many were fetched.
    Saved as cache["frames"]["<tag>|<period>"] = {cik: value}."""
    today = today or date.today()
    if cache.get("fetched") == today.isoformat():
        return 0
    frames, got = {}, 0
    for y, q in recent_quarters(today):
        for tag, period in ([(t, label(y, q)) for t in REVENUE_TAGS + list(PROFIT_TAGS.values())]
                            + [(t, label(y - 1, q)) for t in REVENUE_TAGS]):   # a year earlier, for growth
            try:
                data = get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{period}.json").json()["data"]
            except Exception as e:   # one missing frame shouldn't stop the others
                print(f"  frames: couldn't get {tag} {period}: {e}")
                continue
            frames[f"{tag}|{period}"] = {str(r["cik"]): r["val"] for r in data}
            got += 1
    if got:
        cache.update({"fetched": today.isoformat(), "quarters": [label(y, q) for y, q in recent_quarters(today)], "frames": frames})
    return got


def measures(cache, period):
    """{cik: {"revenue", "growth", "op_margin", "net_margin"}} for every company with $1B+ revenue in the period.
    Growth uses the same revenue tag in both years, so the two numbers mean the same thing."""
    fr = cache.get("frames", {})
    y, q = int(period[2:6]), int(period[-1])
    out = {}
    for tag in REVENUE_TAGS:
        now, before = fr.get(f"{tag}|{period}", {}), fr.get(f"{tag}|{label(y - 1, q)}", {})
        for cik, rev in now.items():
            if cik in out or not rev or rev < BIG:
                continue
            m = {"revenue": rev}
            if before.get(cik, 0) > 0:
                m["growth"] = (rev / before[cik] - 1) * 100
            for key, ptag in PROFIT_TAGS.items():
                v = fr.get(f"{ptag}|{period}", {}).get(cik)
                if v is not None:
                    m[key] = v / rev * 100
            out[cik] = m
    return out


def placement(cache, ciks):
    """For each watched ticker (ciks: {ticker: cik}): the latest quarter it's in, its value on each measure, and
    where that sits among all large companies (percentile: the share of them with a lower value).
    Also each measure's values for every large company, rounded, for the charts."""
    out, pools = {}, {}
    for period in cache.get("quarters", []):
        ms = measures(cache, period)
        for key in MEASURES:
            pools[(period, key)] = sorted(round(m[key], 1) for m in ms.values() if key in m)
        for t, cik in ciks.items():
            m = ms.get(str(int(cik)))
            if t in out or not m:
                continue
            out[t] = {"period": period, "revenue": m["revenue"], "measures": {}}
            for key in MEASURES:
                if key not in m:
                    continue
                pool = pools[(period, key)]
                mine = round(m[key], 1)
                below = sum(1 for v in pool if v < mine)
                tied = sum(1 for v in pool if v == mine)   # ties share the middle of their range, not the bottom
                out[t]["measures"][key] = {"value": m[key], "pct": (below + tied / 2) / len(pool) * 100, "of": len(pool)}
    return out, {f"{p}|{k}": v for (p, k), v in pools.items()}


def why_not_placed(cache, cik):
    """A plain reason a watched company isn't among the large companies, from what the frames hold for it."""
    cik = str(int(cik))
    fr = cache.get("frames", {})
    revs = [fr.get(f"{tag}|{q}", {}).get(cik) for q in cache.get("quarters", []) for tag in REVENUE_TAGS]
    revs = [r for r in revs if r is not None]
    if revs:
        return f"its quarterly revenue (${max(revs) / 1e9:.2f}B at most) is under the $1B used for \"large company\""
    return ("the SEC's frames have no quarterly revenue for it in these calendar quarters: it may report revenue "
            "another way, or its fiscal quarters may not line up with calendar quarters")


EXTREME_MEDIUM, EXTREME_LOW = 1, 2   # top or bottom 1% of large companies = medium, 2% = low


def quarter_words(period):
    """'CY2026Q3' -> 'July-September 2026'."""
    y, q = period[2:6], int(period[-1])
    return f"{['January-March', 'April-June', 'July-September', 'October-December'][q - 1]} {y}"


def market_findings(cache, ciks, sector_of, make):
    """A watched company in the top or bottom 2% of ALL large companies on a measure, in the latest quarter it's in.
    make: findings.rules.make, passed in so this file doesn't import the findings package."""
    place, pools = placement(cache, ciks)
    found = []
    for t, p in place.items():
        for key, m in p["measures"].items():
            top = m["pct"] >= 100 - EXTREME_LOW
            edge = (100 - m["pct"]) if top else m["pct"]
            if edge > EXTREME_LOW:
                continue
            level = "medium" if edge <= EXTREME_MEDIUM else "low"
            name = MEASURES[key].lower()
            value = f"{m['value']:+.1f}%" if key == "growth" else f"{m['value']:.1f}%"
            share = 100 - m["pct"] if top else m["pct"]
            pool = pools[f"{p['period']}|{key}"]
            mine = round(m["value"], 1)
            beyond = sum(1 for v in pool if (v > mine if top else v < mine))   # companies even further out
            where = (f"the {'highest' if top else 'lowest'} of the {m['of']}" if beyond == 0
                     else f"{'higher' if top else 'lower'} than {100 - share:.1f}% of the {m['of']}")
            text = (f"{t}'s {name} was {value} in {quarter_words(p['period'])}, {where} companies with $1B+ revenue "
                    f"that reported it to the SEC for that quarter.")
            found.append(make(
                "market_extreme", f"in the top or bottom {EXTREME_LOW}% of all large companies on a measure",
                t, sector_of, cache.get("fetched"), text,
                [[MEASURES[key], value], ["Place", f"{'top' if top else 'bottom'} {max(share, 0.1):.1f}%"],
                 ["Companies compared", str(m["of"])], ["Quarter", quarter_words(p["period"])],
                 ["Revenue that quarter", f"${p['revenue'] / 1e9:.1f}B"]],
                f"https://data.sec.gov/api/xbrl/frames/us-gaap/{PROFIT_TAGS.get(key, REVENUE_TAGS[1])}/USD/{p['period']}.json",
                level, f"{level}: {'top' if top else 'bottom'} {max(share, 0.1):.1f}% ({EXTREME_MEDIUM}% or less = medium, "
                       f"{EXTREME_LOW}% or less = low)",
                {"type": "market", "values": pools[f"{p['period']}|{key}"], "this": round(m["value"], 1), "ticker": t,
                 "label": MEASURES[key], "growth": key == "growth"},
                "Compared with every company that tags this number for the same calendar quarter, with $1B+ revenue. "
                "Fiscal quarters are matched to the nearest calendar quarter by the SEC. Being far from most companies "
                "is a fact about the numbers, not a sign of anything to come."))
    return found
