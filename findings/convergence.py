"""
findings/convergence.py: when several independent kinds of evidence line up for one company.

It runs last, on the findings every other rule made. Each finding belongs to a kind of source:
    insider trades · filing text · financials · 8-K · news · short selling (short volume and short interest)
Several findings of the same kind count once (three insider sales are one insider signal), so the
score is the number of DIFFERENT kinds that showed up within WINDOW days of each other. Kinds whose
findings come from the same filing (a 10-Q's numbers and its risk-factor text) also count once.

The "model" is deliberately simple and explainable: score = number of kinds (2 = medium, 3+ = high),
ties broken by how strong each kind's strongest finding was. It says what lined up and when.
It never says why, and it predicts nothing.
"""

from datetime import timedelta

from findings.rules import STRENGTH_RANK, make, to_date

WINDOW = 30                 # days
MEDIUM_KINDS, HIGH_KINDS = 2, 3
RECENT_DAYS = 120           # only windows ending in roughly the last four months count as "now"

KIND = {
    "large_sale": "Insider trades", "insider_cluster": "Insider trades", "first_buy": "Insider trades",
    "planned_sale": "Insider trades",
    "activist_stake": "Ownership", "stake_change": "Ownership",
    "risk_factor_changes": "Filing text", "red_flag": "Filing text",
    "revenue_profit_split": "Financials", "sector_outlier": "Financials", "receivables_vs_revenue": "Financials",
    "inventory_vs_revenue": "Financials", "share_count": "Financials", "debt_vs_cash": "Financials", "profit_vs_cash": "Financials", "margins": "Financials",
    "impairment": "Financials", "market_extreme": "Financials",
    "8k_near_insider_trades": "8-K",
    "news_spike": "News",
    "short_volume": "Short selling", "short_interest": "Short selling",
}
# rules kept out of the score on purpose (each with the reason); a test checks every other rule has a kind
LEFT_OUT = {"fund_count": "13F counts describe a quarter's last day and arrive up to 4.5 months later, so they "
                          "can't line up in time with this week's filings",
            "8k_no_coverage": "says something is ABSENT (no news story), so it isn't a source lining up with the others",
            "coverage_no_8k": "says something is ABSENT (no 8-K); the news spike itself already counts as News"}
KINDS = ["Insider trades", "Ownership", "Filing text", "Financials", "8-K", "News", "Short selling"]


def best_window(fs):
    """The WINDOW-day stretch with the most different kinds (ties: the stronger, then the later one).
    fs: one company's findings. -> (kinds dict kind -> strongest finding, start, end) or None."""
    dated = sorted(((to_date(f["date"]), f) for f in fs if to_date(f["date"]) and f["rule"] in KIND), key=lambda x: x[0])
    best, best_key = None, None
    for end, _ in dated:
        inside = [f for d, f in dated if end - timedelta(days=WINDOW) < d <= end]
        kinds = {}
        for f in inside:
            k = KIND[f["rule"]]
            if k not in kinds or STRENGTH_RANK[f["strength"]] > STRENGTH_RANK[kinds[k]["strength"]]:
                kinds[k] = f
        groups = independent_groups(kinds, inside)
        key = (len(groups), len(kinds), sum(STRENGTH_RANK[f["strength"]] for f in kinds.values()), end)
        if best_key is None or key > best_key:
            start = min(to_date(f["date"]) for f in inside)
            best, best_key = (kinds, start, end, groups), key
    return best


def independent_groups(kinds, inside):
    """Kinds whose findings come from the same filing aren't independent: a 10-Q's revenue numbers and its
    risk-factor text are one event. Kinds that share a filing (accession) are merged into one group."""
    docs = {k: {a for f in inside if KIND[f["rule"]] == k for a in f["docs"]} for k in kinds}
    groups = []
    for k in sorted(kinds, key=KINDS.index):
        joined = [g for g in groups if any(docs[k] & docs[o] for o in g)]
        merged = [k] + [o for g in joined for o in g]
        groups = [g for g in groups if g not in joined] + [sorted(merged, key=KINDS.index)]
    return groups


def convergence(found, sector_of, today):
    """One finding per company where MEDIUM_KINDS+ kinds lined up in a window ending in the last RECENT_DAYS."""
    out, scores = [], {}
    by_ticker = {}
    for f in found:
        by_ticker.setdefault(f["ticker"], []).append(f)
    for t, fs in by_ticker.items():
        w = best_window(fs)
        if not w:
            continue
        kinds, start, end, groups = w
        n = len(groups)
        scores[t] = {"kinds": sorted(kinds, key=KINDS.index), "independent": n, "start": start.isoformat(), "end": end.isoformat()}
        if n < MEDIUM_KINDS or (today - end).days > RECENT_DAYS:
            continue
        level = "high" if n >= HIGH_KINDS else "medium"
        shared = [g for g in groups if len(g) > 1]
        order = sorted(kinds.items(), key=lambda kv: to_date(kv[1]["date"]))
        listing = "; ".join(f"{k if k == '8-K' else k.lower()}: {RULE_WORDS.get(f['rule'], f['rule'])} ({f['date']})" for k, f in order)
        span = (end - start).days
        out.append(make(
            "convergence", f"{MEDIUM_KINDS}+ different kinds of source with findings within {WINDOW} days",
            t, sector_of, end,
            f"Within {span} day{'s' if span != 1 else ''}, {t} had findings from {n} independent kinds of source: {listing}."
            + "".join(f" ({' and '.join(g).lower()} come from the same filing, so they count once.)" for g in shared),
            [["Independent kinds", str(n)], ["From", start.isoformat()], ["To", end.isoformat()]]
            + [[k, f"{f['strength']} · {f['date']}"] for k, f in order],
            order[-1][1]["link"], level,
            f"{level}: {n} independent kinds ({HIGH_KINDS}+ = high, {MEDIUM_KINDS} = medium; several findings of one kind, "
            f"or kinds from the same filing, count once)",
            {"type": "stack", "start": (start - timedelta(days=3)).isoformat(), "end": (end + timedelta(days=3)).isoformat(),
             "rows": [{"kind": k, "points": [{"date": f["date"], "strength": f["strength"], "text": f["text"][:160]}
                                             for f in fs if KIND.get(f["rule"]) == k and start <= to_date(f["date"]) <= end]}
                      for k in KINDS if k in kinds]},
            "Lined up in time only. This doesn't mean one caused another, or that anything will follow.",
            docs=[a for _, f in order for a in f["docs"]][:4]))
    return out, scores


RULE_WORDS = {
    "large_sale": "large insider sale", "insider_cluster": "insider buying cluster", "first_buy": "first insider buy",
    "planned_sale": "planned insider sale", "activist_stake": "Schedule 13D", "stake_change": "5%+ owner change",
    "market_extreme": "far from all large companies",
    "risk_factor_changes": "risk factors changed", "red_flag": "red-flag phrase",
    "revenue_profit_split": "revenue and profit split", "sector_outlier": "revenue growth far from its sector",
    "receivables_vs_revenue": "receivables outgrowing revenue", "inventory_vs_revenue": "inventory outgrowing revenue",
    "share_count": "share count change", "debt_vs_cash": "debt up, cash down", "margins": "margin below a year earlier",
    "impairment": "impairment charge",
    "8k_near_insider_trades": "flagged 8-K near insider trades", "news_spike": "news volume spike",
    "short_volume": "short volume jump", "short_interest": "short interest change",
}
