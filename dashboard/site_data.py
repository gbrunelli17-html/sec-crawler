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


def quarters(companies_saved):
    """Each company's quarterly numbers from the SEC's XBRL data (sources/xbrl_series.py): {t: {"s": {label:
    [[end, value, derived], ...]}, "link", "filed"}}. "derived" marks a quarter worked out as the year minus the
    first nine months. Public SEC data, so both copies have it."""
    out = {}
    for t, c in companies_saved.items():
        h = c.get("history") or {}
        if h.get("series"):
            out[t] = {"s": {k: [[e, v, 1 if d else 0] for e, v, d in pts[-12:]] for k, pts in h["series"].items() if pts},
                      "link": h.get("link", ""), "filed": h.get("filed", "")}
    return out


def placement(frames_cache, companies_saved):
    """Where each company sits among every large company ($1B+ quarterly revenue) on growth and margins, from the
    SEC's frames (sources/frames.py): {"co": {t: {period, measures: {key: {value, pct, of}}}}, "pools": {...}}.
    The pools (every large company's value, rounded) draw the dot strips."""
    from sources import frames as frames_source
    ciks = {t: c["cik"] for t, c in companies_saved.items() if c.get("cik")}
    if not (frames_cache or {}).get("frames"):
        return None
    co, pools = frames_source.placement(frames_cache, ciks)
    used = {f"{p['period']}|{k}" for p in co.values() for k in p["measures"]}
    return {"co": co, "pools": {k: v for k, v in pools.items() if k in used}}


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


MARKED_FORMS = ("10-K", "10-Q", "8-K")   # the reports and news-type filings; amendments (10-Q/A...) count as the form


def events(filings, since):
    """{ticker: [[date, kind, label]]}: what happened on which day, for the marks under a price chart.
    Filings as filed; open-market insider trades by trade date, one mark per day and kind with the count."""
    out, trades = {}, {}
    for f in filings:
        t, d = f.get("ticker"), str(f.get("date", ""))
        if f.get("form", "").split("/")[0] in MARKED_FORMS and d >= since:
            out.setdefault(t, []).append([d, "filing", f["form"]])
        if f.get("form") == "4" and f.get("insider"):
            for x in f["insider"].get("txs", []):
                if x.get("code") in ("P", "S") and str(x.get("date", "")) >= since:
                    key = (t, str(x["date"]), "buy" if x["code"] == "P" else "sell")
                    trades[key] = trades.get(key, 0) + 1
    for (t, d, kind), n in trades.items():
        word = "buy" if kind == "buy" else "sale"
        out.setdefault(t, []).append([d, kind, f"{n} {word}{'s' if n != 1 else ''}"])
    return {t: sorted(v) for t, v in out.items()}


def build(found, fstats, filings, companies_saved, sector_of, sector_order, outside, public, extra):
    """The whole object. extra: {"prices", "study", "paper_folder", "price_coverage", "sources", "checks"}."""
    data = {
        "public": public, "made": date.today().isoformat(),
        "sectors": sector_order,
        "cos": companies(found, companies_saved, sector_of, filings),
        "findings": findings_list(found),
        "kinds": KIND_NAMES,
        "stories": stories(outside.get("news"), outside.get("headlines"), filings, list(companies_saved), public),
        "q": quarters(companies_saved),
        "place": placement(outside.get("frames"), companies_saved),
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
        # dated filings and insider trades for the marks under each private price chart (the last year and a bit)
        data["ev"] = events(filings, (date.today() - timedelta(days=380)).isoformat())
    return data


def to_script(data):
    """The object as a <script type=application/json>, safe inside HTML."""
    return '<script type="application/json" id="siteData">' + json.dumps(data, separators=(",", ":")).replace("</", "<\\/") + "</script>"
