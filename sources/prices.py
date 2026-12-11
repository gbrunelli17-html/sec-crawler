"""
sources/prices.py: each watched company's daily closing price, from Finnhub's Quote endpoint
(https://finnhub.io/docs/api/quote). Needs FINNHUB_API_KEY in .env (the same key as the company headlines).
Used only to score the paper predictions (predictions.py); never shown on the public copy.

Checked in Finnhub's docs (Dec 2026, the page rendered in a browser):
  - GET /api/v1/quote?symbol=AAPL, "real-time quote data for US stocks". Answer fields: c "Current price",
    d "Change", dp "Percent change", h/l/o the day's high, low, open, pc "Previous close price", and t (a UNIX
    time, in the sample answer).
  - daily candles (price history) are "Premium", so history here builds up one check at a time.
  - over the limit: HTTP 429; on top of each plan's limit, 30 calls a second.
Terms: personal use only (see sources/finnhub_news.py), so prices stay on this Mac.

When is a price a close? The quote's c is a close only once that day's trading is over. So a quote is saved
under its trading day (t, in New York time) only if the check runs after CLOSED_AFTER that day, or on a later
day. A quote taken while the market is open is not saved: it isn't a close.
Each saved day keeps c (that day's close), pc (the trading day before's close), o/h/l (open, high, low) and src
(which source saved it). predictions.py uses pc to
check that two saved days are back to back, so holidays need no calendar.
"""

import os
import time
from datetime import datetime, time as clock, timezone
from zoneinfo import ZoneInfo

import requests

URL = "https://finnhub.io/api/v1/quote"
WAIT = 1.2                 # seconds between calls, the same as the headline calls
NY = ZoneInfo("America/New_York")
CLOSED_AFTER = clock(16, 15)   # regular trading ends at 4 pm New York time; 15 minutes' margin
KEEP_DAYS = 1300           # saved trading days per company: five years and a bit (decision 5)
SAME = 0.011               # two closes within a cent (plus rounding) are the same number
BENCHMARK = "SPY"          # what every return is measured against (Stage 2 of docs/quant-plan.md); saved like a company


def coverage(store, tickers):
    """One row per ticker for the Data page: first and last saved day, days saved, and trading days missing.
    "Missing" counts the benchmark's saved trading days between the ticker's first and last day that the ticker
    lacks, so holidays (no SPY day either) never count as missing. Without SPY it's None: unknown, not zero."""
    closes = store.get("closes") or {}
    spy = sorted(closes.get(BENCHMARK) or {})
    differs = store.get("differs") or {}
    rows = []
    for t in list(tickers) + ([BENCHMARK] if BENCHMARK not in tickers else []):
        days = sorted(closes.get(t) or {})
        if not days:
            rows.append({"ticker": t, "first": None, "last": None, "days": 0, "missing": None, "differs": len(differs.get(t, []))})
            continue
        have = set(days)
        missing = sum(1 for d in spy if days[0] <= d <= days[-1] and d not in have) if spy else None
        rows.append({"ticker": t, "first": days[0], "last": days[-1], "days": len(days), "missing": missing,
                     "volume": sum(1 for d in days if closes[t][d].get("v") is not None),
                     "differs": len(differs.get(t, []))})
    return rows


def merge_day(store, ticker, day, values):
    """Save one company's day, the same way for every source (Finnhub, Tiingo):
    a day already saved is never overwritten, so a number shown once (or a prediction scored on it) never changes.
    Returns "added", "same" (already saved, same close) or "differs" (already saved, a close more than a cent
    away: the caller says so, nothing is written)."""
    days = store.setdefault("closes", {}).setdefault(ticker, {})
    old = days.get(day)
    if old is None:
        days[day] = values
        for gone in sorted(days)[:-KEEP_DAYS]:   # keep the newest KEEP_DAYS only
            del days[gone]
        return "added"
    if abs(old["c"] - values["c"]) > SAME:
        return "differs"
    for k, v in values.items():   # the same close again: fill in what the saved day lacks (older saves had no o/h/l/src)
        if old.get(k) is None and v is not None:
            old[k] = v
    return "same"


class Refused(RuntimeError):
    """Finnhub said "too many requests" (HTTP 429)."""


def trading_day(t):
    """A quote's UNIX time -> its trading day in New York, as 'YYYY-MM-DD'."""
    return datetime.fromtimestamp(int(t), tz=timezone.utc).astimezone(NY).date().isoformat()


def is_close(t, now):
    """True when the trading day of quote time t has ended by `now` (an aware datetime)."""
    day = datetime.fromtimestamp(int(t), tz=timezone.utc).astimezone(NY).date()
    local = now.astimezone(NY)
    return local.date() > day or local.time() >= CLOSED_AFTER


def record(store, ticker, quote, now):
    """Save one quote if it's a finished day's close. Returns (day, "added" / "same" / "differs"), or None
    when the quote isn't a finished day's close."""
    try:
        c, pc, t = float(quote["c"]), float(quote["pc"]), int(quote["t"])
    except (KeyError, TypeError, ValueError):
        return None
    if c <= 0 or t <= 0 or not is_close(t, now):   # 0s: Finnhub doesn't know the symbol
        return None
    day = trading_day(t)
    def num(k):   # open, high and low: a number, or None if the quote left it out
        try:
            return float(quote[k]) if quote.get(k) is not None else None
        except (TypeError, ValueError):
            return None
    result = merge_day(store, ticker, day, {"c": c, "pc": pc if pc > 0 else None, "o": num("o"), "h": num("h"), "l": num("l"), "src": "finnhub"})
    return day, result


def refresh(store, tickers, key=None, get=None, sleep=time.sleep, now=None, say=print):
    """Quote every ticker and save the finished closes. store["status"] says how it went.
    Raises KeyError without a key (the caller shows "key missing"), Refused on a 429 before anything came back."""
    key = key if key is not None else os.environ.get("FINNHUB_API_KEY", "").strip()
    if not key:
        store["status"] = {"status": "key missing", "detail": "Add FINNHUB_API_KEY to .env (free from finnhub.io)"}
        raise KeyError("key missing: add FINNHUB_API_KEY to .env (free from finnhub.io)")
    get = get or (lambda params: requests.get(URL, params=params, headers={"X-Finnhub-Token": key}, timeout=30))
    now = now or datetime.now(timezone.utc)
    saved, not_closed, problems = 0, 0, []
    for i, t in enumerate(tickers):
        if i:
            sleep(WAIT)
        r = get({"symbol": t.replace("-", ".")})   # BRK-B is BRK.B at Finnhub
        if r.status_code == 429:
            if not saved and not not_closed:
                raise Refused("Finnhub said too many requests (HTTP 429)")
            say(f"  Finnhub said too many requests at {t}; the rest wait for the next check")
            problems.append(f"stopped at {t} (HTTP 429)")
            break
        if r.status_code != 200:
            problems.append(f"{t}: HTTP {r.status_code}")
            continue
        q = r.json() or {}
        got = record(store, t, q, now)
        if got and got[1] == "added":   # only a day that wasn't saved before counts
            saved += 1
        elif got and got[1] == "differs":   # a saved day is never overwritten, but the difference is said
            old = store["closes"][t][got[0]]
            say(f"  {t} {got[0]}: Finnhub's close {float(q['c'])} differs from the saved {old['c']} ({old.get('src', '?')}); the saved one stays")
        elif not got and q.get("t"):
            not_closed += 1
    store["status"] = {"status": "ok" if not problems else "partly",
                       "detail": f"{saved} closes saved" + (f", {not_closed} quotes taken during trading (not saved)" if not_closed else "")
                                 + (f"; {'; '.join(problems)[:300]}" if problems else ""),
                       "checked": now.replace(microsecond=0).isoformat()}
    return saved
