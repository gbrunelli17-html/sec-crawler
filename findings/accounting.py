"""
findings/accounting.py: accounting checks over each company's quarterly history (sources/xbrl_series.py).

Five checks, each comparing the latest quarter with the same quarter a year earlier, so seasons
(a retailer's big 4th quarter) don't look like trends:
  1. Receivables growing much faster than revenue (customers paying later, or sales booked early)
  2. Inventory growing much faster than revenue (goods piling up)
  3. Diluted share count up (dilution) or down (buybacks)
  4. Long-term debt up while cash is down
  5. Gross or operating margin below its year-earlier level several quarters in a row
  6. A large impairment charge (a write-down of goodwill or other assets) in the fiscal year so far
  7. Net income up while operating cash flow is down (latest four quarters against the four before); not for banks

These say what the numbers did. They don't say why, and they aren't a verdict on the company.
Like rules.py, nothing here downloads anything, so the tests can use made-up histories.
"""

from findings.rules import explain, make, money, pct
from sources.xbrl_series import year_ago, at

# ---- thresholds ----
MIN_QUARTERS = 6                         # a check needs this many quarters of its numbers, or it's skipped
GROWTH_GAP = (15, 25, 40)                # receivables/inventory growth minus revenue growth, in % points: low, medium, high
GROWTH_MIN = 10                          # and receivables/inventory must themselves be up at least this %
SHARES = (3, 6, 10)                      # diluted share count change in a year, %: low, medium, high (either way)
DEBT_CASH = (10, 25, 50)                 # debt up AND cash down by at least this %: low, medium, high
MARGIN_RUN, MARGIN_HIGH_RUN, MARGIN_HIGH_DROP = 3, 4, 2   # quarters in a row below a year earlier; high = 4+ and 2+ pts lower
IMPAIRMENT = (2, 5, 10)                  # impairment charges as % of revenue over the same months: low, medium, high
# Net income up and operating cash flow down, each by at least CASH_MOVE % (latest four quarters vs the four before);
# strength from the gap between the two changes. Chosen after looking at the 52 watched non-bank companies on
# 2026-12-07: their four-quarter cash flow changes ran from about -27% to +400%, and moves under 10% either way
# were common, so both have to move 10%+. With these cuts 2 of 52 flagged (one low, one high).
CASH_MOVE = 10
CASH_GAP = (0, 50, 100)                  # profit growth minus cash flow growth, in % points: low (any), medium, high
NO_CASH_CHECK = {"Banks"}                # a bank's operating cash flow includes its trading and lending, so it isn't comparable
CHECKS = ["Receivables vs revenue", "Inventory vs revenue", "Share count", "Debt vs cash", "Margins", "Impairment",
          "Profit vs cash"]
NOTE = "From the numbers the company tagged in its filings (XBRL). Points marked hollow are 4th quarters worked out as the full year minus the first nine months."
# ---------------------


def level(value, cuts):
    """'low' / 'medium' / 'high' for the highest cut reached, or None."""
    return next((name for name, cut in zip(("high", "medium", "low"), reversed(cuts)) if value >= cut), None)


def growth(now, then):
    return (now - then) / abs(then) * 100 if then else None


ZERO_BASE = "not comparable (zero a year earlier)"   # a % change from zero has no value; say so, never make one up


def moved(g):
    """'grew 12.0%' or 'fell 8.4%', never 'grew -8.4%'."""
    return f"grew {g:.1f}%" if g >= 0 else f"fell {abs(g):.1f}%"


def index_points(points, base):
    """Values as an index where the first point = 100, so two different-sized numbers share one axis."""
    return [[e, round(v / base * 100, 1), d] for e, v, d in points] if base else []


def last_common(a, b, n=8):
    """The last n quarter ends present in both series (balance-sheet dates matched within 10 days)."""
    out = [(p, at(b, p[0])) for p in a]
    return [(p, q) for p, q in out if q][-n:]


def source_note(*points):
    """Where the numbers came from, in words: earlier filings, and 4th quarters worked out by subtraction."""
    notes = ["The year-earlier numbers come from the company's earlier filings (its tagged XBRL history), not from this report."]
    if any(p and len(p) > 2 and p[2] for p in points):
        notes.append("At least one quarter here is a 4th quarter worked out as the full year minus the first nine months.")
    return notes


def growth_vs_revenue(t, h, sector_of, label, rule, words):
    s = h["series"]
    rev, other = s.get("Revenue", []), s.get(label, [])
    if len(rev) < MIN_QUARTERS or len(other) < MIN_QUARTERS:
        return None, "not reported"
    pairs = last_common(rev, other)
    if not pairs:
        return None, "not reported"
    (r_now, o_now) = pairs[-1]
    r_then = year_ago(rev, r_now[0])
    o_then = at(other, r_then[0]) if r_then else None
    if not (r_then and o_then) or r_then[1] <= 0:
        return None, "not enough history"
    gr, go = growth(r_now[1], r_then[1]), growth(o_now[1], o_then[1])
    if go is None:
        return None, ZERO_BASE
    gap = go - gr
    lv = level(gap, GROWTH_GAP) if go >= GROWTH_MIN else None
    if not lv:
        return None, "checked"
    days_now, days_then = o_now[1] / r_now[1] * 91 if r_now[1] > 0 else None, o_then[1] / r_then[1] * 91
    base_r, base_o = pairs[0][0][1], pairs[0][1][1]
    calc = [f"{label}: {money(o_now[1])} now vs {money(o_then[1])} a year earlier = {pct(go)}",
            f"Quarterly revenue: {money(r_now[1])} now vs {money(r_then[1])} a year earlier = {pct(gr)}",
            f"Gap: {go:.1f}% − ({gr:.1f}%) = {gap:.1f} points"] + source_note(r_now, r_then, o_now, o_then)
    return explain(make(rule, f"{words} grew at least {GROWTH_GAP[0]} points faster than revenue over a year (and at least {GROWTH_MIN}%)",
                t, sector_of, r_now[0],
                f"{t}'s {words.lower()} {moved(go)} in the year to {r_now[0]}, while quarterly revenue {moved(gr)}.",
                [[f"{label} now", money(o_now[1])], [f"{label} a year earlier", money(o_then[1])],
                 ["Quarterly revenue now", money(r_now[1])], ["A year earlier", money(r_then[1])],
                 [f"{label} as days of revenue", f"{days_then:.0f} → {days_now:.0f}" if days_now else "—"]],
                "", lv, f"{lv}: {label.lower()} growth minus revenue growth = {gap:.0f} points "
                f"({GROWTH_GAP[2]}+ = high, {GROWTH_GAP[1]}+ = medium, {GROWTH_GAP[0]}+ = low)",
                {"type": "lines", "unit": "index (first quarter = 100)",
                 "series": [{"name": label, "hl": True, "points": index_points([p[1] for p in pairs], base_o)},
                            {"name": "Revenue", "hl": False, "points": index_points([p[0] for p in pairs], base_r)}]},
                NOTE), calc, [label, "Revenue"]), "flag"


def share_count(t, h, sector_of):
    sh = h["series"].get("Diluted shares", [])
    if len(sh) < MIN_QUARTERS:
        return None, "not reported"
    now = sh[-1]
    then = year_ago(sh, now[0])
    if not then:
        return None, "not enough history"
    chg = growth(now[1], then[1])
    if chg is None:
        return None, ZERO_BASE
    lv = level(abs(chg), SHARES)
    if not lv:
        return None, "checked"
    what = "rose" if chg > 0 else "fell"
    calc = [f"Diluted shares: {now[1] / 1e6:,.1f}M now ÷ {then[1] / 1e6:,.1f}M a year earlier − 1 = {pct(chg)}"] + source_note(now, then)
    return explain(make("share_count", f"diluted share count changed at least {SHARES[0]}% in a year",
                t, sector_of, now[0],
                f"{t}'s diluted share count {what} {abs(chg):.1f}% in a year, to {now[1] / 1e6:,.0f} million in the quarter ended {now[0]}"
                + (" (more shares, so each one is a smaller slice)." if chg > 0 else " (fewer shares, as from buybacks)."),
                [["Diluted shares now", f"{now[1] / 1e6:,.1f}M"], ["A year earlier", f"{then[1] / 1e6:,.1f}M"], ["Change", pct(chg)]],
                "", lv, f"{lv}: {abs(chg):.1f}% change ({SHARES[2]}%+ = high, {SHARES[1]}%+ = medium, {SHARES[0]}%+ = low)",
                {"type": "lines", "unit": "million shares",
                 "series": [{"name": "Diluted shares", "hl": True, "points": [[e, round(v / 1e6, 1), d] for e, v, d in sh[-8:]]}]},
                "Average diluted shares over each quarter, as the company tagged it."), calc, ["Diluted shares"]), "flag"


def debt_vs_cash(t, h, sector_of):
    s = h["series"]
    debt, cash = s.get("Long-term debt", []), s.get("Cash", [])
    if len(debt) < MIN_QUARTERS or len(cash) < MIN_QUARTERS:
        return None, "not reported"
    pairs = last_common(debt, cash)
    if not pairs:
        return None, "not reported"
    d_now, c_now = pairs[-1]
    d_then = year_ago(debt, d_now[0])
    c_then = at(cash, d_then[0]) if d_then else None
    if not (d_then and c_then):
        return None, "not enough history"
    gd, gc = growth(d_now[1], d_then[1]), growth(c_now[1], c_then[1])
    if gd is None or gc is None:
        return None, ZERO_BASE
    lv = level(min(gd, -gc), DEBT_CASH)
    if not lv:
        return None, "checked"
    calc = [f"Long-term debt: {money(d_now[1])} now vs {money(d_then[1])} a year earlier = {pct(gd)}",
            f"Cash: {money(c_now[1])} now vs {money(c_then[1])} a year earlier = {pct(gc)}",
            f"The smaller of the two moves (debt up {gd:.1f}%, cash down {-gc:.1f}%) = {min(gd, -gc):.1f}%"] + source_note(d_then, c_then)
    return explain(make("debt_vs_cash", f"long-term debt up and cash down, each by at least {DEBT_CASH[0]}% in a year",
                t, sector_of, d_now[0],
                f"{t}'s long-term debt rose {gd:.1f}% in the year to {d_now[0]} while its cash fell {abs(gc):.1f}%.",
                [["Long-term debt now", money(d_now[1])], ["A year earlier", money(d_then[1])],
                 ["Cash now", money(c_now[1])], ["A year earlier", money(c_then[1])]],
                "", lv, f"{lv}: the smaller of the two moves is {min(gd, -gc):.0f}% ({DEBT_CASH[2]}%+ = high, {DEBT_CASH[1]}%+ = medium, {DEBT_CASH[0]}%+ = low)",
                {"type": "lines", "unit": "index (first quarter = 100)",
                 "series": [{"name": "Long-term debt", "hl": True, "points": index_points([p[0] for p in pairs], pairs[0][0][1])},
                            {"name": "Cash", "hl": False, "points": index_points([p[1] for p in pairs], pairs[0][1][1])}]},
                "Cash here is cash and cash equivalents only; short-term investments aren't included."), calc, ["Long-term debt", "Cash"]), "flag"


def cash_vs_profit(t, h, sector_of):
    """Net income over the latest four quarters against the four before, and the same for operating cash flow.
    Profit rising while the cash it brings in falls is worth a look (it can be timing, working capital, or
    non-cash income). Sums of four quarters, so seasons cancel out."""
    if sector_of.get(t) in NO_CASH_CHECK:
        return None, "skipped for banks"
    s = h["series"]
    ni, ocf = s.get("Net income", []), s.get("Operating cash flow", [])
    pairs = last_common(ni, ocf)
    if len(pairs) < 8:
        return None, "not reported" if len(ni) < 8 or len(ocf) < 8 else "not enough history"
    before, now = pairs[:4], pairs[4:]
    ni0, ni1 = sum(p[1] for p, _ in before), sum(p[1] for p, _ in now)
    cf0, cf1 = sum(q[1] for _, q in before), sum(q[1] for _, q in now)
    if ni0 <= 0 or ni1 <= 0 or cf0 <= 0:
        return None, "not comparable (a loss)"
    g_ni, g_cf = growth(ni1, ni0), growth(cf1, cf0)
    if g_ni < CASH_MOVE or g_cf > -CASH_MOVE:
        return None, "checked"
    gap = g_ni - g_cf
    lv = level(gap, CASH_GAP)
    first, last = now[0][0][0], now[-1][0][0]
    derived = [q[0] for _, q in pairs if q[2]] + [p[0] for p, _ in pairs if p[2]]
    calc = [f"Net income, 4 quarters to {last}: {money(ni1)}; the 4 quarters before: {money(ni0)} = {pct(g_ni)}",
            f"Operating cash flow, same quarters: {money(cf1)} vs {money(cf0)} = {pct(g_cf)}",
            f"Gap: {g_ni:.1f}% − ({g_cf:.1f}%) = {gap:.1f} points"]
    if derived:
        calc.append(f"{len(set(derived))} of these quarters are worked out from year-to-date numbers (a cash flow "
                    f"statement is year to date, so a quarter is that number minus the one three months shorter).")
    calc.append("The report itself prints operating cash flow year to date, so its line won't equal one quarter.")
    return explain(make("profit_vs_cash", f"net income up {CASH_MOVE}%+ while operating cash flow fell {CASH_MOVE}%+ "
                        "(latest four quarters against the four before)",
                t, sector_of, last,
                f"{t}'s net income over the four quarters to {last} {moved(g_ni)} on the four before, while its "
                f"operating cash flow {moved(g_cf)}.",
                [["Net income, last 4 quarters", money(ni1)], ["The 4 before", money(ni0)],
                 ["Operating cash flow, last 4 quarters", money(cf1)], ["The 4 before", money(cf0)],
                 ["Cash flow ÷ net income now", f"{cf1 / ni1:.2f}"]],
                "", lv, f"{lv}: net income growth minus cash flow growth = {gap:.0f} points "
                f"({CASH_GAP[2]}+ = high, {CASH_GAP[1]}+ = medium; both moving {CASH_MOVE}%+ = low)",
                {"type": "lines", "unit": "USD per quarter",
                 "series": [{"name": "Net income", "hl": True, "points": [p for p, _ in pairs]},
                            {"name": "Operating cash flow", "hl": False, "points": [q for _, q in pairs]}]},
                f"Quarters from {first} on are the latest four. " + NOTE.replace("Points marked hollow are 4th quarters worked out as the full year minus the first nine months.", "Points marked hollow are worked out by subtraction.")),
                calc, ["Net income", "Operating cash flow"]), "flag"


def margin_series(rev, top):
    """[[end, margin %, derived]] for quarters where both numbers exist and revenue is positive."""
    out = []
    for e, v, d in top:
        r = at(rev, e, slack=3)
        if r and r[1] > 0:
            out.append([e, round(v / r[1] * 100, 2), d or r[2]])
    return out


def margins(t, h, sector_of):
    s = h["series"]
    rev = s.get("Revenue", [])
    best, status = None, "not reported"
    for name, label in (("Gross margin", "Gross profit"), ("Operating margin", "Operating income")):
        m = margin_series(rev, s.get(label, []))
        if len(m) < MIN_QUARTERS:
            continue
        status = "checked" if status != "flag" else status
        run, first_drop = 0, None
        for p in reversed(m):   # count back from the latest quarter while each is below its year-earlier level
            ago = year_ago(m, p[0])
            if not ago or p[1] >= ago[1]:
                break
            run += 1
        if run < MARGIN_RUN:
            continue
        now, ago = m[-1], year_ago(m, m[-1][0])
        drop = ago[1] - now[1]
        lv = "high" if run >= MARGIN_HIGH_RUN and drop >= MARGIN_HIGH_DROP else "medium" if drop >= 1 else "low"
        calc = [f"{name} = {label.lower()} ÷ revenue for the quarter: {now[1]:.1f}% now, {ago[1]:.1f}% a year earlier",
                f"Change: {now[1]:.1f}% − {ago[1]:.1f}% = {-drop:.1f} points",
                f"Quarters in a row below the year before: {run}"] + source_note(now, ago)
        f = make("margins", f"gross or operating margin below its year-earlier level {MARGIN_RUN}+ quarters in a row",
                 t, sector_of, now[0],
                 f"{t}'s {name.lower()} has been below its year-earlier level for {run} quarters in a row; "
                 f"it was {now[1]:.1f}% in the quarter ended {now[0]}, vs {ago[1]:.1f}% a year earlier.",
                 [[f"{name} now", f"{now[1]:.1f}%"], ["A year earlier", f"{ago[1]:.1f}%"], ["Quarters in a row lower", str(run)]],
                 "", lv, f"{lv}: {run} quarters lower, latest {drop:.1f} points lower "
                 f"({MARGIN_HIGH_RUN}+ quarters and {MARGIN_HIGH_DROP}+ points = high, 1+ point = medium, else low)",
                 {"type": "lines", "unit": "% of revenue", "run": run,
                  "series": [{"name": name, "hl": True, "points": m[-8:]}]}, NOTE)
        explain(f, calc, [label, "Revenue"])
        status = "flag"
        if not best or ("high", "medium", "low").index(lv) < ("high", "medium", "low").index(best["strength"]):
            best = f
    return best, status


def impairment(t, h, sector_of):
    """Check 6. A write-down says the company now values some assets (often what it paid for an
    acquisition) lower than before. Sized against revenue over the same months, because a $500M charge
    means something very different at a $10B company than at a $400B one. Uses only the latest report's
    year-to-date figure, so an old charge repeated in a comparison column never flags."""
    imp = h.get("impairment")
    if imp is None:
        return None, "not checked yet"             # a history saved before this check existed; rebuilt on the next check
    if imp.get("status") != "ok":
        return None, "not reported"                # the report tags no impairment figure
    if not imp.get("revenue") or imp["revenue"] <= 0:
        return None, "no revenue to compare"       # banks mostly: they don't tag a revenue line
    if imp["value"] <= 0:
        return None, "checked"                     # zero, or a reversal of an earlier charge
    share = imp["value"] / imp["revenue"] * 100
    lv = level(share, IMPAIRMENT)
    if not lv:
        return None, "checked"
    months = round(days_between(imp["start"], imp["end"]) / 30.4)
    ago, rev_ago = imp.get("year_ago"), imp.get("revenue_year_ago")
    ago_share = ago / rev_ago * 100 if ago is not None and rev_ago and rev_ago > 0 else None
    then = (f" The same {months} months a year earlier: {money(ago)}" + (f" ({ago_share:.1f}% of revenue)." if ago_share is not None else ".")
            if ago is not None else " The report doesn't tag a figure for the same months a year earlier.")
    calc = [f"Impairment charges ÷ revenue over the same {months} months: {money(imp['value'])} ÷ {money(imp['revenue'])} = {share:.1f}%",
            "Both numbers are from the latest report itself (its fiscal year to date)."]
    return explain(make("impairment", f"impairment charges of at least {IMPAIRMENT[0]}% of revenue in the fiscal year so far",
                t, sector_of, imp["end"],
                f"{t} tagged impairment charges of {money(imp['value'])} in the {months} months to {imp['end']}, "
                f"{share:.1f}% of its revenue over the same months.{then}",
                [["Impairment charges", money(imp["value"])], ["Revenue, same months", money(imp["revenue"])],
                 ["Share of revenue", f"{share:.1f}%"], ["Period", f"{imp['start']} to {imp['end']}"],
                 ["Same months a year earlier", money(ago) if ago is not None else "not tagged"], ["XBRL tag", imp["tag"]]],
                "", lv, f"{lv}: charges = {share:.1f}% of revenue ({IMPAIRMENT[2]}%+ = high, {IMPAIRMENT[1]}%+ = medium, {IMPAIRMENT[0]}%+ = low)",
                {"type": "share", "unit": "% of revenue", "items": [
                    {"label": f"{months} months to {imp['end']}", "pct": round(share, 2), "value": imp["value"], "hl": True}]
                    + ([{"label": "Same months a year earlier", "pct": round(ago_share, 2), "value": ago, "hl": False}]
                       if ago_share is not None else [])},
                "From the latest report's own XBRL numbers. Where several standard impairment tags cover the same months the "
                "largest is used (a total often includes the parts); charges a company tags only under its own custom names "
                "aren't counted. A write-down is an accounting charge, not cash spent in the period."), calc, ["Impairment", "Revenue"]), "flag"


def days_between(a, b):
    from datetime import date
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def accounting_findings(companies, sector_of, coverage=None):
    """Run the six checks for every watched company that has a history.
    coverage (a dict, filled in if given): ticker -> check -> 'flag:<strength>' / 'checked' / 'not reported' / ...
    so the dashboard can show where a check couldn't run, instead of leaving a silent gap."""
    found = []
    for t, c in companies.items():
        h = c.get("history")
        if t not in sector_of or not h:
            continue
        results = [
            growth_vs_revenue(t, h, sector_of, "Receivables", "receivables_vs_revenue", "Receivables"),
            growth_vs_revenue(t, h, sector_of, "Inventory", "inventory_vs_revenue", "Inventory"),
            share_count(t, h, sector_of), debt_vs_cash(t, h, sector_of), margins(t, h, sector_of),
            impairment(t, h, sector_of), cash_vs_profit(t, h, sector_of)]
        row = {}
        for name, (f, status) in zip(CHECKS, results):
            if f:
                # the source is the company's XBRL facts file; the latest report is what the spider can read
                f["link"] = h.get("link", "")
                if h.get("filed"):   # dated when the numbers became public, like the other rules (the quarter is in the sentence)
                    f["date"] = h["filed"]
                f["docs"] = [h["accession"]] if h.get("accession") else []
                found.append(f)
            row[name] = f"flag:{f['strength']}" if f else status
        if coverage is not None:
            coverage[t] = row
    return found
