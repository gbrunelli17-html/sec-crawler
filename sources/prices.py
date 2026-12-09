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
Each saved day keeps c (that day's close) and pc (the trading day before's close). predictions.py uses pc to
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
KEEP_DAYS = 400            # saved trading days per company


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
    """Save one quote if it's a finished day's close. Returns the day saved, or None."""
    try:
        c, pc, t = float(quote["c"]), float(quote["pc"]), int(quote["t"])
    except (KeyError, TypeError, ValueError):
        return None
    if c <= 0 or t <= 0 or not is_close(t, now):   # 0s: Finnhub doesn't know the symbol
        return None
    day = trading_day(t)
    days = store.setdefault("closes", {}).setdefault(ticker, {})
    days[day] = {"c": c, "pc": pc if pc > 0 else None}
    for old in sorted(days)[:-KEEP_DAYS]:
        del days[old]
    return day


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
        if record(store, t, q, now):
            saved += 1
        elif q.get("t"):
            not_closed += 1
    store["status"] = {"status": "ok" if not problems else "partly",
                       "detail": f"{saved} closes saved" + (f", {not_closed} quotes taken during trading (not saved)" if not_closed else "")
                                 + (f"; {'; '.join(problems)[:300]}" if problems else ""),
                       "checked": now.replace(microsecond=0).isoformat()}
    return saved
