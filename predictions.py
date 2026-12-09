"""
predictions.py: paper predictions, a research record only (the owner's decision of 2026-12-08, in CLAUDE.md).

What it does, each check:
  1. For every watched company with a saved close (sources/prices.py), it makes one call for the next 1 and 5
     trading days: "up", "down" or "no clear signal", from the written table RULES below and the company's
     high findings dated in the WINDOW_DAYS calendar days up to that close.
  2. Each call is added to data/predictions_log.jsonl BEFORE the result can be known: only while the next
     trading session hasn't opened yet. The file is append-only: a call is never changed or taken out.
  3. score() checks the logged calls against the closes saved later, next to two plain baselines on the same
     days: "always up" and "repeat the last move" (the basis day's own move). Counts are always shown;
     percentages only once MIN_SCORED calls of that horizon are scored.

What it is not: advice, a reason anything moved, or a forecast anyone should act on. No trades, no brokerage.
It never goes into the notes, the public copy or the README, and FRED never feeds it.

The table is a guess written down in advance, to be tested, not a claim that a finding moves a price.
"""

import json
import re
from datetime import date, datetime, time as clock, timedelta, timezone

from sources.prices import NY

RULES_VERSION = 1      # raise when RULES or the way calls are made changes (each logged call keeps its version)
WINDOW_DAYS = 7        # high findings dated in the last 7 calendar days (about 5 trading days) count
HORIZONS = (1, 5)      # trading days ahead
MIN_SCORED = 30        # scored calls of a horizon before a percentage is shown
OPENS = clock(9, 30)   # regular trading opens 9:30 am New York time
SAME = 0.011           # two prices within a cent (plus rounding) are the same close


def _num(f, label):
    """A finding's number by its label, as a float: '+41.4%' -> 41.4, '-41 points' -> -41. None if missing."""
    for k, v in f.get("numbers", []):
        if k == label:
            m = re.search(r"[-+−]?\d[\d,]*\.?\d*", str(v))
            if m:
                return float(m.group().replace(",", "").replace("−", "-"))
    return None


def _sign(x, up_when_positive=True):
    if x is None or x == 0:
        return None
    return "up" if (x > 0) == up_when_positive else "down"


# rule -> (what the table says, a function from the finding to "up" / "down" / None)
RULES = {
    "insider_cluster": ("up: several insiders bought", lambda f: "up"),
    "first_buy": ("up: an insider's first open-market buy", lambda f: "up"),
    "large_sale": ("down: an unusually large insider sale", lambda f: "down"),
    "planned_sale": ("down: a large planned insider sale (Form 144)", lambda f: "down"),
    "receivables_vs_revenue": ("down: receivables outgrowing revenue", lambda f: "down"),
    "inventory_vs_revenue": ("down: inventory outgrowing revenue", lambda f: "down"),
    "profit_vs_cash": ("down: profit growing faster than cash from operations", lambda f: "down"),
    "debt_vs_cash": ("down: debt up while cash fell", lambda f: "down"),
    "margins": ("down: margin below a year earlier", lambda f: "down"),
    "impairment": ("down: a large impairment charge", lambda f: "down"),
    "short_volume": ("down: off-exchange short volume jumped", lambda f: "down"),
    "short_interest": ("down if short interest rose, up if it fell", lambda f: _sign(_num(f, "Change"), False)),
    "fund_count": ("up if more funds reported holding it, down if fewer", lambda f: _sign(_num(f, "Change"))),
    "sector_outlier": ("up if revenue growth was above its sector's median, down if below", lambda f: _sign(_num(f, "Difference"))),
    "market_extreme": ("up if in the top of all large companies, down if in the bottom",
                       lambda f: "up" if str(dict(f.get("numbers", [])).get("Place", "")).startswith("top") else
                       "down" if str(dict(f.get("numbers", [])).get("Place", "")).startswith("bottom") else None),
    "share_count": ("up if the share count fell, down if it rose", lambda f: _sign(_num(f, "Change"), False)),
}
# no direction in the table (they count for nothing): news spikes, risk-factor changes, red-flag phrases, 5%+ owner
# filings, 8-Ks near insider trades, revenue/profit splits, and "several sources lined up" (it repeats the others)


def direction(f):
    rule = RULES.get(f.get("rule"))
    try:
        return rule[1](f) if rule else None
    except Exception:
        return None


def call_for(ticker, found, basis_day):
    """('up' / 'down' / 'no clear signal', [the findings that counted]) for one company on one basis day."""
    end = date.fromisoformat(basis_day)
    start = end - timedelta(days=WINDOW_DAYS - 1)
    reasons = []
    for f in found:
        if f.get("ticker") != ticker or f.get("strength") != "high":
            continue
        try:
            d = date.fromisoformat(str(f.get("date"))[:10])
        except ValueError:
            continue
        way = direction(f) if start <= d <= end else None
        if way:
            reasons.append({"rule": f["rule"], "date": d.isoformat(), "way": way, "link": f.get("link", "")})
    ways = {r["way"] for r in reasons}
    return (ways.pop() if len(ways) == 1 else "no clear signal"), reasons


def next_open(basis_day):
    """The earliest the next session can open after basis_day: 9:30 New York time on the next weekday.
    (A holiday only makes the real opening later, so this is on the safe side.)"""
    d = date.fromisoformat(basis_day) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return datetime.combine(d, OPENS, tzinfo=NY)


def read_log(path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue   # a damaged line is skipped, never rewritten
    return rows


def last_move(day):
    if not day or not day.get("pc"):
        return None
    return move(day["pc"], day["c"])


def move(a, b):
    return "up" if b - a > SAME else "down" if a - b > SAME else "flat"


def make(prices, found, tickers, path, now=None):
    """Log today's calls (append-only). Returns how many were added. A company gets a call only for its newest
    saved close, only once per basis day, and only before the next session can open."""
    now = now or datetime.now(timezone.utc)
    done = {(r["ticker"], r["basis_day"]) for r in read_log(path)}
    new = []
    for t in tickers:
        days = (prices.get("closes") or {}).get(t) or {}
        if not days:
            continue
        basis = max(days)
        if (t, basis) in done or now >= next_open(basis):
            continue
        call, reasons = call_for(t, found, basis)
        new.append({"made_at": now.replace(microsecond=0).isoformat(), "ticker": t, "basis_day": basis,
                    "basis_close": days[basis]["c"], "last_move": last_move(days[basis]), "call": call,
                    "horizons": list(HORIZONS), "reasons": reasons, "rules_version": RULES_VERSION})
    if new:
        with path.open("a") as out:   # "a": add to the end, never rewrite
            for row in new:
                out.write(json.dumps(row) + "\n")
    return len(new)


def after(days, basis, n):
    """The close n trading days after `basis`, or None if it isn't saved yet or a day in between is missing.
    Two saved days are back to back when the later one's previous close (pc) is the earlier one's close."""
    order = sorted(d for d in days if d > basis)
    prev_close = days[basis]["c"]
    for k in range(n):
        if k >= len(order):
            return None
        d = order[k]
        pc = days[d].get("pc")
        if pc is None or abs(pc - prev_close) > SAME:
            return "gap"   # a trading day in between wasn't saved, so this can't be scored
        prev_close = days[d]["c"]
    return prev_close


def score(rows, prices):
    """For each horizon: the rule calls (up/down only) and the two baselines on exactly the same company-days.
    Returns {h: {"scored", "rule", "always_up", "repeat", "repeat_n", "waiting", "gaps", "no_signal"}}."""
    out = {}
    for h in HORIZONS:
        s = {"scored": 0, "rule": 0, "always_up": 0, "repeat": 0, "repeat_n": 0, "waiting": 0, "gaps": 0, "no_signal": 0}
        for r in rows:
            if h not in r.get("horizons", []):
                continue
            if r["call"] not in ("up", "down"):
                s["no_signal"] += 1
                continue
            days = (prices.get("closes") or {}).get(r["ticker"]) or {}
            end = after(days, r["basis_day"], h) if r["basis_day"] in days else "gap"
            if end is None:
                s["waiting"] += 1
                continue
            if end == "gap":
                s["gaps"] += 1
                continue
            actual = move(r["basis_close"], end)
            s["scored"] += 1
            s["rule"] += actual == r["call"]
            s["always_up"] += actual == "up"
            if r.get("last_move") in ("up", "down"):   # "repeat the last move" needs a last move
                s["repeat_n"] += 1
                s["repeat"] += actual == r["last_move"]
        out[h] = s
    return out


def outcome(r, prices, h):
    """One logged call's result for horizon h: 'right', 'wrong', 'waiting', 'missing day' or None (no call)."""
    if r["call"] not in ("up", "down"):
        return None
    days = (prices.get("closes") or {}).get(r["ticker"]) or {}
    end = after(days, r["basis_day"], h) if r["basis_day"] in days else "gap"
    if end is None:
        return "waiting"
    if end == "gap":
        return "missing day"
    return "right" if move(r["basis_close"], end) == r["call"] else "wrong"
