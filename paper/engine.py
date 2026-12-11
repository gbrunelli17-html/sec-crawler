"""
paper/engine.py: the simulation itself. SIMULATED: fake money, no brokerage, no real orders, ever.

One function, simulate(), plays the written rules (paper/strategy.py) day by day over saved prices. Live paper and
the backtest both call it, so they can't drift apart; only their inputs and where they save differ (paper/__main__.py).

Each trading day D (SPY's saved days), in this order:
  1. close what is due at D's open: held HOLD_DAYS trading days, or the last close was STOP or more under the entry;
  2. open what is due at D's open: each order fills at timing.earliest_fill(public_at), the first open after the
     finding was public, never earlier, at the open plus slippage and spread;
  3. at D's close: dividends paid into cash, splits applied to share counts, and equity marked at the close.
Whole shares only. Cash never goes below 0: an order that doesn't fit is skipped, with the reason logged.
"""
import math

import timing
from paper import strategy as S


def finding_id(f):
    """A short, stable name for a finding: rule, company and source filings (or its link)."""
    docs = ",".join(sorted(f.get("docs") or [])) or f.get("link", "")
    return f"{f['rule']}|{f['ticker']}|{docs}"


def plan_orders(findings, trading_days):
    """[order, ...] for every finding the rules act on, each with its earliest fill day.
    An order whose fill day isn't saved yet waits (fill None)."""
    orders, seen = [], set()
    for f in findings:
        r = S.rule_for(f)
        if not r:
            continue
        fid = finding_id(f)
        if fid in seen:
            continue
        seen.add(fid)
        public = timing.to_ny(f.get("public_at"))
        orders.append({"id": fid, "ticker": f["ticker"], "sector": f.get("sector", "Other"), "rule": f["rule"],
                       "side": r["side"], "why": r["why"], "text": f.get("text", ""), "link": f.get("link", ""),
                       "public_at": f.get("public_at"), "fill_day": timing.earliest_fill(public, trading_days),
                       "source": f.get("source", "live")})
    return sorted(orders, key=lambda o: (o["fill_day"] or "9999", o["id"]))


def simulate(orders, store, trading_days, start=None, cash=S.START_CASH):
    """-> {"trades": [...], "equity": [...], "positions": {...}, "cash": x}. Nothing is saved here."""
    closes = store.get("closes") or {}
    days = [d for d in trading_days if not start or d >= start]
    by_day = {}
    for o in orders:
        if o["fill_day"]:
            by_day.setdefault(o["fill_day"], []).append(o)
    positions, trades, equity_rows, last_close = {}, [], [], {}
    cost = S.cost_rate()

    def price(t, d, k):
        return ((closes.get(t) or {}).get(d) or {}).get(k)

    def equity_now():
        return cash + sum(p["shares"] * last_close.get(t, p["entry"]) for t, p in positions.items())

    for i, d in enumerate(days):
        # 1. closes at the open
        for t in list(positions):
            p = positions[t]
            due = i - p["opened_i"] >= S.HOLD_DAYS
            stopped = last_close.get(t) is not None and last_close[t] <= p["entry"] * (1 + S.STOP)
            o = price(t, d, "o")
            if (due or stopped) and o:
                fill = o * (1 - cost)
                cash += p["shares"] * fill - S.COMMISSION
                trades.append({"kind": "close", "day": d, "ticker": t, "id": p["id"], "shares": p["shares"],
                               "price": round(fill, 4), "open": o, "costs": round(p["shares"] * o * cost + S.COMMISSION, 2),
                               "why": "stop: last close 15%+ under the entry" if stopped and not due else f"held {S.HOLD_DAYS} trading days",
                               "pnl": round(p["shares"] * (fill - p["entry"]) - S.COMMISSION * 2, 2)})
                del positions[t]
        # 2. opens at the open
        for o_ in by_day.get(d, []):
            t, o = o_["ticker"], price(o_["ticker"], d, "o")
            base = {"kind": "open", "day": d, "ticker": t, "id": o_["id"], "rule": o_["rule"], "why": o_["why"],
                    "text": o_["text"], "link": o_["link"], "public_at": o_["public_at"], "source": o_["source"]}
            eq = equity_now()
            in_sector = sum(p["shares"] * last_close.get(x, p["entry"]) for x, p in positions.items() if p["sector"] == o_["sector"])
            skip = ("no open price saved for that day" if not o else
                    "already holding a simulated position in this company" if t in positions else
                    f"the sector would pass {S.MAX_SECTOR:.0%} of equity" if in_sector + eq * S.SIZE > eq * S.MAX_SECTOR else None)
            fill = o * (1 + cost) if o else None
            spend = min(eq * S.SIZE, eq * S.MAX_POSITION, cash - S.COMMISSION)
            shares = math.floor(spend / fill) if fill and spend > 0 else 0
            if not skip and shares < 1:
                skip = "not enough simulated cash"
            if skip:
                trades.append({**base, "kind": "skipped", "skip": skip})
                continue
            cash -= shares * fill + S.COMMISSION
            positions[t] = {"id": o_["id"], "shares": shares, "entry": fill, "opened": d, "opened_i": i, "sector": o_["sector"]}
            trades.append({**base, "shares": shares, "price": round(fill, 4), "open": o,
                           "costs": round(shares * o * cost + S.COMMISSION, 2)})
        # 3. at the close: dividends, splits, marks
        for t, p in positions.items():
            day = (closes.get(t) or {}).get(d) or {}
            if day.get("split") and day["split"] != 1:
                p["shares"] *= day["split"]
                p["entry"] /= day["split"]
            if day.get("div"):
                cash += p["shares"] * day["div"]
            if day.get("c"):
                last_close[t] = day["c"]
        equity_rows.append({"day": d, "equity": round(equity_now(), 2), "cash": round(cash, 2),
                            "positions": len(positions), "spy": price("SPY", d, "c")})
    return {"trades": trades, "equity": equity_rows, "cash": cash,
            "positions": {t: {k: v for k, v in p.items() if k != "opened_i"} for t, p in positions.items()}}


def summary(result):
    """Headline numbers for the Paper page: return vs SPY over the same days, Sharpe, max drawdown, trade counts."""
    import quant
    eq = result["equity"]
    if len(eq) < 2:
        return {"days": len(eq)}
    rets = {b["day"]: b["equity"] / a["equity"] - 1 for a, b in zip(eq, eq[1:]) if a["equity"]}
    spy = [r for r in eq if r["spy"]]
    closed = [t for t in result["trades"] if t["kind"] == "close"]
    return {"days": len(eq), "first": eq[0]["day"], "last": eq[-1]["day"],
            "start": S.START_CASH, "equity": eq[-1]["equity"], "return": eq[-1]["equity"] / S.START_CASH - 1,
            "spy_return": spy[-1]["spy"] / spy[0]["spy"] - 1 if len(spy) >= 2 else None,
            "sharpe": quant.sharpe(rets, 0.0, last=len(rets), min_days=20), "drawdown": quant.max_drawdown(rets),
            "opened": sum(1 for t in result["trades"] if t["kind"] == "open"), "closed": len(closed),
            "skipped": sum(1 for t in result["trades"] if t["kind"] == "skipped"),
            "won": sum(1 for t in closed if t["pnl"] > 0), "open_now": len(result["positions"])}
