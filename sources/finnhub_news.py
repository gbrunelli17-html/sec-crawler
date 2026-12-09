"""
sources/finnhub_news.py: headlines about each watched company from Finnhub's Company News endpoint
(https://finnhub.io/docs/api/company-news). Needs a free key: FINNHUB_API_KEY in .env.

Checked in Finnhub's docs (Dec 2026, read in a browser):
  - GET https://finnhub.io/api/v1/company-news?symbol=AAPL&from=YYYY-MM-DD&to=YYYY-MM-DD; North American
    companies only; free tier: "1 year of historical news and new updates".
  - each item: category, datetime ("Published time in UNIX timestamp"), headline, id, image, related, source,
    summary, url. We save headline, source, url, datetime and related; never the summary (that's article text).
  - the key can go in a header (X-Finnhub-Token), so it never sits in a URL.
  - over the limit: HTTP 429; on top of each plan's own limit, 30 calls a second. The free plan's per-minute
    number isn't on the page, so this waits WAIT seconds between calls and stops for the check on a 429.
Terms (https://finnhub.io/terms-of-service): every plan is "strictly for personal use"; no redistributing data
"or derived results" without Finnhub's written approval; data must be deleted if the subscription ends. So
Finnhub headlines stay on this Mac: never in the public copy, the README or screenshots (check_public.py
looks for them).
"""

import os
import time
from datetime import date, datetime, timedelta, timezone

import requests

URL = "https://finnhub.io/api/v1/company-news"
WAIT = 1.2          # seconds between calls (50 a minute at most)
DAYS = 3            # each check asks for the last few days (checks are daily, so they overlap)


class Refused(RuntimeError):
    """Finnhub said "too many requests" (HTTP 429)."""


def to_headlines(items, ticker, watched):
    """Finnhub items -> headline dicts for the store. related: other watched tickers the item names."""
    out = []
    for it in items:
        try:
            published = datetime.fromtimestamp(int(it["datetime"]), tz=timezone.utc).isoformat()
        except (KeyError, TypeError, ValueError, OSError):
            continue
        related = {s.strip() for s in str(it.get("related") or "").split(",")} & set(watched)
        out.append({"title": (it.get("headline") or "").strip(), "source": it.get("source") or "", "link": it.get("url") or "",
                    "published": published, "feed": "finnhub", "tickers": sorted({ticker} | related),
                    "commodities": [], "topics": []})
    return out


def fetch(tickers, key=None, get=None, sleep=time.sleep, today=None, say=print):
    """Recent headlines for every ticker. Raises KeyError("key missing") without a key, Refused on a 429
    before anything came back; after a 429 midway it returns what it has (the rest wait for the next check)."""
    key = key if key is not None else os.environ.get("FINNHUB_API_KEY", "").strip()
    if not key:
        raise KeyError("key missing: add FINNHUB_API_KEY to .env (free from finnhub.io)")
    get = get or (lambda params: requests.get(URL, params=params, headers={"X-Finnhub-Token": key}, timeout=30))
    today = today or date.today()
    out = []
    for i, t in enumerate(tickers):
        if i:
            sleep(WAIT)
        symbol = t.replace("-", ".")   # BRK-B is BRK.B at Finnhub
        r = get({"symbol": symbol, "from": (today - timedelta(days=DAYS)).isoformat(), "to": today.isoformat()})
        if r.status_code == 429:
            if not out:
                raise Refused("Finnhub said too many requests (HTTP 429)")
            say(f"  Finnhub said too many requests at {t}; the rest wait for the next check")
            break
        r.raise_for_status()
        out += to_headlines(r.json() or [], t, tickers)
    return out
