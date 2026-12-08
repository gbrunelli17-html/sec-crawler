"""
research/rule_test.py: the rule test written down in docs/rule-test.md, before any result was computed.

Question: after inventory grows much faster than revenue (the inventory_vs_revenue check's low threshold), does gross
margin fall over the next four quarters more often than for company-quarters that weren't flagged?

Run from the project folder:
    python3 research/rule_test.py              # development years (2011-2021) only
    python3 research/rule_test.py --held-out   # the held-out years too: run ONCE, after the development write-up

It downloads each watched company's companyfacts through sec_crawler.get() while holding the crawler lock (so it
never runs next to a check), keeps everything in memory, and writes only the computed company-quarter rows to
data/rule_test_rows.json (git-ignored) and a chart to docs/rule-test-chart.svg. Nothing here is used by the app.
"""

import argparse
import fcntl
import json
import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler   # noqa: E402  (after the path line above)
from findings.accounting import GROWTH_GAP, GROWTH_MIN   # noqa: E402  the app's own thresholds, not tuned here
from sources.xbrl_series import SERIES   # noqa: E402

REVENUE_TAGS = SERIES[0][1]
INVENTORY_TAGS = ["InventoryNet"]
GROSS_TAGS = ["GrossProfit"]
MARGIN_DROP = 1.0            # percentage points: "margin fell" = at least this much lower four quarters later
DEV_YEARS = range(2011, 2022)
HELD_OUT_FROM = 2022
DRAWS, SEED = 2000, 2026
ROWS_FILE = sec_crawler.DATA / "rule_test_rows.json"
CHART_FILE = Path(__file__).resolve().parent.parent / "docs" / "rule-test-chart.svg"
REPORT_FORMS = ("10-Q", "10-K", "10-Q/A", "10-K/A")


def days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def first_filed(rows):
    """{(start, end): (value, filed)} with the value AS FIRST FILED for each period: the earliest 'filed' date wins,
    so a number restated later never leaks back into a quarter that was judged before the restatement."""
    best = {}
    for r in rows:
        if r.get("form") not in REPORT_FORMS:
            continue
        key = (r.get("start"), r["end"])
        if key not in best or r["filed"] < best[key][1]:
            best[key] = (r["val"], r["filed"])
    return best


def merged(gaap, tags, unit="USD"):
    """The first tag in the list that has a period wins (the same order as the app's series)."""
    out = {}
    for tag in tags:
        for k, v in first_filed(gaap.get(tag, {}).get("units", {}).get(unit, [])).items():
            out.setdefault(k, v)
    return out


def quarterly(facts):
    """{end: (value, public_on)} for a flow: 3-month facts, and a 4th quarter as the full year minus the first nine
    months (both as first filed), public only once both were filed."""
    out = {}
    for (start, end), (v, filed) in facts.items():
        if start and 70 <= days(start, end) <= 110:
            out[end] = (v, filed)
    nine = {s: (e, v, f) for (s, e), (v, f) in facts.items() if s and 250 <= days(s, e) <= 290}
    for (start, end), (v, filed) in facts.items():
        if start and 340 <= days(start, end) <= 380 and end not in out and start in nine:
            e9, v9, f9 = nine[start]
            if 70 <= days(e9, end) <= 110:
                out[end] = (v - v9, max(filed, f9))
    return out


def instants(facts):
    return {end: (v, filed) for (start, end), (v, filed) in facts.items() if not start}


def near(series, end, lo, hi):
    """The point lo..hi days after `end` (negative = before), closest to the middle of the range."""
    mid = (lo + hi) / 2
    hits = [(abs(days(end, e) - mid), e) for e in series if lo <= days(end, e) <= hi]
    return series[min(hits)[1]] if hits else None


def company_rows(ticker, sector, facts):
    gaap = facts.get("facts", {}).get("us-gaap", {})
    rev, gp = quarterly(merged(gaap, REVENUE_TAGS)), quarterly(merged(gaap, GROSS_TAGS))
    inv = instants(merged(gaap, INVENTORY_TAGS))
    rows = []
    for end, (r_now, r_filed) in sorted(rev.items()):
        r_then = near(rev, end, -380, -350)
        i_now, i_then = near(inv, end, -10, 10), near(inv, end, -380, -350)
        g_now, g_next = gp.get(end), near(gp, end, 350, 380)
        r_next = near(rev, end, 350, 380)
        if not all((r_then, i_now, i_then, g_now, g_next, r_next)) or r_now <= 0 or r_next[0] <= 0 \
                or r_then[0] <= 0 or i_then[0] <= 0:
            continue
        # point in time: the flag only uses numbers that were public when this quarter's own report was filed
        known_by = max(r_filed, i_now[1], g_now[1])
        if r_then[1] > known_by or i_then[1] > known_by:
            continue
        inv_g = (i_now[0] / i_then[0] - 1) * 100
        rev_g = (r_now / r_then[0] - 1) * 100
        m_now, m_next = g_now[0] / r_now * 100, g_next[0] / r_next[0] * 100
        rows.append({"ticker": ticker, "sector": sector, "end": end, "year": int(end[:4]), "known_by": known_by,
                     "inventory_growth": round(inv_g, 2), "revenue_growth": round(rev_g, 2),
                     "flagged": inv_g - rev_g >= GROWTH_GAP[0] and inv_g >= GROWTH_MIN,
                     "margin_now": round(m_now, 2), "margin_next": round(m_next, 2),
                     "margin_fell": m_now - m_next >= MARGIN_DROP})
    return rows


def rates(rows):
    f = [r for r in rows if r["flagged"]]
    u = [r for r in rows if not r["flagged"]]
    rf = sum(r["margin_fell"] for r in f) / len(f) if f else None
    ru = sum(r["margin_fell"] for r in u) / len(u) if u else None
    return f, u, rf, ru


def within(rows):
    """The flagged-minus-unflagged difference inside each (sector, year), weighted by the flagged count."""
    groups = {}
    for r in rows:
        groups.setdefault((r["sector"], r["year"]), []).append(r)
    total, weight = 0.0, 0
    for g in groups.values():
        f, u, rf, ru = rates(g)
        if f and u:
            total += (rf - ru) * len(f)
            weight += len(f)
    return total / weight if weight else None


def summarize(rows):
    f, u, rf, ru = rates(rows)
    by_company = {}
    for r in rows:
        by_company.setdefault(r["ticker"], []).append(r)
    rnd = random.Random(SEED)
    names = sorted(by_company)
    overall, inside = [], []
    for _ in range(DRAWS):   # cluster bootstrap: draw companies, keep all of each one's quarters
        sample = [r for t in (rnd.choice(names) for _ in names) for r in by_company[t]]
        _, _, a, b = rates(sample)
        if a is not None and b is not None:
            overall.append(a - b)
        w = within(sample)
        if w is not None:
            inside.append(w)

    def ci(xs):
        xs = sorted(xs)
        return (xs[int(0.025 * len(xs))], xs[int(0.975 * len(xs)) - 1]) if len(xs) >= 100 else None
    return {"company_quarters": len(rows), "companies": len(by_company),
            "flagged": len(f), "flagged_companies": len({r["ticker"] for r in f}), "unflagged": len(u),
            "rate_flagged": rf, "rate_unflagged": ru, "difference": (rf - ru) if rf is not None and ru is not None else None,
            "difference_95": ci(overall), "within_sector_year": within(rows), "within_95": ci(inside),
            "draws_used": len(overall)}


def pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def pts(x):
    return "n/a" if x is None else f"{x * 100:+.1f} points"


def show(name, s):
    print(f"\n== {name} ==")
    print(f"  company-quarters: {s['company_quarters']} from {s['companies']} companies")
    print(f"  flagged: {s['flagged']} (from {s['flagged_companies']} companies), unflagged: {s['unflagged']}")
    print(f"  margin fell 1+ point four quarters later: flagged {pct(s['rate_flagged'])}, unflagged {pct(s['rate_unflagged'])}")
    lo_hi = s["difference_95"]
    print(f"  difference: {pts(s['difference'])}" + (f", 95% range {pts(lo_hi[0])} to {pts(lo_hi[1])}" if lo_hi else ""))
    lo_hi = s["within_95"]
    print(f"  within sector and year: {pts(s['within_sector_year'])}" + (f", 95% range {pts(lo_hi[0])} to {pts(lo_hi[1])}" if lo_hi else ""))


def chart(parts):
    """One small SVG: share of company-quarters whose margin fell, flagged (amber) vs not flagged (gray)."""
    w, h, left, top, bar_h = 620, 96 + 84 * len(parts), 110, 40, 18
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="system-ui, sans-serif" font-size="12">',
           f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
           '<text x="16" y="22" font-size="14" font-weight="600" fill="#1f1f1f">Gross margin 1+ point lower four quarters later</text>']
    scale = (w - left - 70) / 100
    for i, (name, s) in enumerate(parts):
        y = top + 28 + i * 84
        out.append(f'<text x="16" y="{y - 8}" font-weight="600" fill="#1f1f1f">{name}</text>')
        for j, (label, rate, n, color) in enumerate((("flagged", s["rate_flagged"], s["flagged"], "#e0a526"),
                                                    ("not flagged", s["rate_unflagged"], s["unflagged"], "#9a9a9a"))):
            yy = y + j * (bar_h + 6)
            out.append(f'<text x="{left - 8}" y="{yy + 13}" text-anchor="end" fill="#555">{label}</text>')
            if rate is not None:
                out.append(f'<rect x="{left}" y="{yy}" width="{rate * 100 * scale:.1f}" height="{bar_h}" fill="{color}"/>')
                out.append(f'<text x="{left + rate * 100 * scale + 6:.1f}" y="{yy + 13}" fill="#1f1f1f">{rate * 100:.0f}% (n={n})</text>')
    out.append(f'<text x="16" y="{h - 28}" fill="#777" font-size="11">First pass, not reviewed by Gio. Watched companies only (survivorship bias).</text>')
    out.append(f'<text x="16" y="{h - 12}" fill="#777" font-size="11">Source: SEC companyfacts, values as first filed. Flag: inventory growth 15+ points above revenue growth.</text>')
    out.append("</svg>")
    CHART_FILE.write_text("\n".join(out) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--held-out", action="store_true", help="also compute the held-out years (run once)")
    ap.add_argument("--chart-only", action="store_true", help="redraw the chart from the saved rows (both periods); no downloads")
    args = ap.parse_args()
    if args.chart_only:
        rows = json.loads(ROWS_FILE.read_text())
        held = [r for r in rows if r["year"] >= HELD_OUT_FROM]
        chart([("Development 2011-2021", summarize([r for r in rows if r["year"] in DEV_YEARS])),
               (f"Held out 2022-{max(r['end'] for r in held)[:4]}", summarize(held))])
        return
    saved = json.loads(sec_crawler.DATA_FILE.read_text())
    sector_of = sec_crawler.SECTOR_OF
    ciks = {t: c["cik"] for t, c in saved["companies"].items() if t in sector_of and c.get("cik")}
    rows, missing = [], []
    with open(sec_crawler.LOCK_FILE, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("A check is running; try again when it's done.")
        for n, (t, cik) in enumerate(sorted(ciks.items()), 1):
            print(f"  [{n}/{len(ciks)}] {t}", end="\r", flush=True)
            try:
                facts = sec_crawler.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
            except Exception as e:
                missing.append(f"{t} ({e})")
                continue
            got = company_rows(t, sector_of[t], facts)
            if not got:
                missing.append(f"{t} (no usable quarters: inventory or gross profit not tagged, or too little history)")
            rows += got
    ROWS_FILE.write_text(json.dumps(rows))
    print(f"\n{len(rows)} company-quarters saved to {ROWS_FILE.name}. Left out: {len(missing)}")
    for m in missing:
        print("  -", m)
    dev = [r for r in rows if r["year"] in DEV_YEARS]
    parts = [("Development 2011-2021", summarize(dev))]
    show(parts[0][0], parts[0][1])
    if args.held_out:
        held = [r for r in rows if r["year"] >= HELD_OUT_FROM]
        last = max((r["end"] for r in held), default=None)
        parts.append((f"Held out 2022-{last[:4] if last else ''}", summarize(held)))
        show(parts[1][0] + f" (last quarter {last})", parts[1][1])
    chart(parts)
    print(f"\nChart: {CHART_FILE}")


if __name__ == "__main__":
    main()
