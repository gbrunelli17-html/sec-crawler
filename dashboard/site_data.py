"""
dashboard/site_data.py: the numbers the new site's own pages draw (Stage 1 Step C), as one JSON object.

Everything comes from what's already saved. A number that isn't there is left out (or None), never made up.
Private-only parts (Tiingo prices and the stats built on them, the event study, simulated paper trading, FINRA)
are added only when public=False; check_public.py makes sure none of it reaches the public copy.
"""
import json
from datetime import date, timedelta

import quant
from dashboard.view import RULE_TITLES
from dashboard.workspace import KIND, KIND_NAMES

STRENGTH_ORDER = {"high": 0, "medium": 1, "low": 2}
RETURN_DAYS = 252          # the Lab works on the last year of daily returns
EQUITY_POINTS = 400        # the paper equity curves are thinned to about this many points


def r(x, n=4):
    return None if x is None else round(x, n)


def insider_counts(filings, since):
    """{ticker: [buys, sales]}: open-market Form 4 buys (P) and sales (S) with a trade date since `since`."""
    out = {}
    for f in filings:
        if f.get("form") != "4" or not f.get("insider"):
            continue
        for t in f["insider"].get("txs", []):
            if t.get("code") in ("P", "S") and str(t.get("date", "")) >= since:
                c = out.setdefault(f["ticker"], [0, 0])
                c[0 if t["code"] == "P" else 1] += 1
    return out


def companies(found, companies_saved, sector_of, filings):
    year_ago = (date.today() - timedelta(days=365)).isoformat()
    ins = insider_counts(filings, year_ago)
    n, top = {}, {}
    for f in found:
        n[f["ticker"]] = n.get(f["ticker"], 0) + 1
        if f["ticker"] not in top or STRENGTH_ORDER[f["strength"]] < STRENGTH_ORDER[top[f["ticker"]]]:
            top[f["ticker"]] = f["strength"]
    out = []
    for t, c in companies_saved.items():
        dl = c.get("deadline") or {}
        out.append({"t": t, "name": c.get("name", t), "sector": sector_of.get(t, "Other"), "n": n.get(t, 0),
                    "top": top.get(t), "buys": ins.get(t, [0, 0])[0], "sales": ins.get(t, [0, 0])[1],
                    "due": dl.get("due"), "dueForm": dl.get("form"), "duePeriod": dl.get("period_end")})
    return out


def findings_list(found):
    return [{"rule": f["rule"], "title": RULE_TITLES.get(f["rule"], f["rule"]), "kind": KIND_NAMES.get(KIND.get(f["rule"], "F")),
             "t": f["ticker"], "d": str(f["date"])[:10], "pub": f.get("public_at"), "s": f["strength"],
             "text": f.get("text", ""), "link": f.get("link", ""), "why": f.get("strength_why", ""),
             "nums": f.get("numbers", [])[:5]} for f in found]


def stats(prices, tickers):
    """Per ticker: quant.stats_for, plus the last year of daily returns and closes on SPY's days for the Lab and the
    Price and risk tab. Private only (Tiingo)."""
    spy_rows = quant.closes(prices, quant.BENCHMARK)
    days = [d for d, *_ in spy_rows][-(RETURN_DAYS + 1):]
    out = {"days": days, "spy": [r(c, 2) for d, c, *_ in spy_rows][-(RETURN_DAYS + 1):], "co": {}}
    for t in tickers:
        s = quant.stats_for(prices, t)
        rets = quant.daily_returns(quant.closes(prices, t))
        closes = {d: c for d, c, *_ in quant.closes(prices, t)}
        out["co"][t] = {k: (r(v) if isinstance(v, float) else v) for k, v in s.items() if k not in ("drawdown_1y", "drawdown_all")}
        for k in ("drawdown_1y", "drawdown_all"):
            dd = s[k]
            out["co"][t][k] = {"dd": r(dd["drawdown"]), "peak": dd["peak"], "trough": dd["trough"]} if dd else None
        out["co"][t]["ret"] = [r(rets.get(d), 5) for d in days[1:]]
        out["co"][t]["px"] = [r(closes.get(d), 2) for d in days]
    return out


def thin(rows, n=EQUITY_POINTS):
    step = max(1, len(rows) // n)
    return rows[::step] + ([rows[-1]] if rows and (len(rows) - 1) % step else [])


def paper(folder):
    """Live paper and the backtest, kept apart. Missing files: that part is None."""
    def lines(p):
        return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
    live_state = json.loads((folder / "state.json").read_text()) if (folder / "state.json").exists() else None
    bt = folder / "backtest"
    bt_sum = json.loads((bt / "summary.json").read_text()) if (bt / "summary.json").exists() else None
    keep = ("kind", "day", "ticker", "rule", "why", "text", "link", "shares", "price", "costs", "pnl", "skip", "source", "decided_at", "public_at")
    return {
        "live": {"state": live_state, "equity": thin(lines(folder / "equity.jsonl")),
                 "trades": [{k: t.get(k) for k in keep} for t in lines(folder / "trades.jsonl")][-200:]} if live_state else None,
        "backtest": {"summary": bt_sum, "equity": thin(lines(bt / "equity.jsonl")),
                     "trades": [{k: t.get(k) for k in keep} for t in lines(bt / "trades.jsonl") if t["kind"] != "skipped"][-300:]} if bt_sum else None,
    }


def stories(news, headlines, filings, tickers, public):
    """Each company's newest news stories (titles and links only), with the filings near each one."""
    from findings import news_flags
    out = {}
    for t in tickers:
        ss = news_flags.stories(t, news, headlines, private=not public)[:12]
        for s in ss:
            s["near"] = news_flags.near_filings(s, filings, t)[:4]
            s["links"] = s["links"][:6]
            s["outlets"] = s["outlets"][:8]
        if ss:
            out[t] = ss
    return out


def build(found, fstats, filings, companies_saved, sector_of, sector_order, outside, public, extra):
    """The whole object. extra: {"prices", "study", "paper_folder", "price_coverage", "sources", "checks"}."""
    data = {
        "public": public, "made": date.today().isoformat(),
        "sectors": sector_order,
        "cos": companies(found, companies_saved, sector_of, filings),
        "findings": findings_list(found),
        "kinds": KIND_NAMES,
        "stories": stories(outside.get("news"), outside.get("headlines"), filings, list(companies_saved), public),
        "sources": extra.get("sources") or [],
        "checks": extra.get("checks") or [],
    }
    if not public:
        data["names"] = {"px": "Tiingo", "news": "Finnhub"}   # the providers' names: private copy only (site.js)
        prices = extra.get("prices") or {}
        if (prices.get("closes") or {}).get(quant.BENCHMARK):
            data["stats"] = stats(prices, list(companies_saved))
        data["study"] = extra.get("study")
        data["paper"] = paper(extra["paper_folder"]) if extra.get("paper_folder") else None
        data["priceCoverage"] = extra.get("price_coverage")
    return data


def to_script(data):
    """The object as a <script type=application/json>, safe inside HTML."""
    return '<script type="application/json" id="siteData">' + json.dumps(data, separators=(",", ":")).replace("</", "<\\/") + "</script>"
