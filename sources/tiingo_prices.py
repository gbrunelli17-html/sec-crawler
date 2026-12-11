"""
sources/tiingo_prices.py: each watched company's PAST daily prices, from Tiingo's end-of-day API
(https://www.tiingo.com/documentation/end-of-day). Needs a free key: TIINGO_API_KEY in .env.
Finnhub's quote (sources/prices.py) adds each new day after this; Tiingo fills the year before and any gaps.

Checked in Tiingo's docs (Dec 2026):
  - daily prices: https://api.tiingo.com/tiingo/daily/<ticker>/prices?startDate=...&endDate=... (JSON).
  - the key can go in the URL ("?token=") or in the header 'Authorization: Token <key>'. We use the header,
    so the key never sits in a URL (and every error text is scrubbed of it anyway).
  - fields: date, open, high, low, close (raw), adjOpen ... adjClose (adjusted for splits and dividends),
    volume, divCash, splitFactor. We save the raw open/high/low/close, the same kind of number as Finnhub's
    quote, and mark a split day so its jump isn't mistaken for a move.
  - "Most US Equity prices are available at 5:30 PM EST, however exchanges may send corrections until 8 PM EST".
  - free "Starter" plan: 50 requests an hour, 1,000 a day, 500 symbols a month. So at most BUDGET requests a check.
  - the docs don't say how "date" is written; the first real answer (Dec 8 2026) had dates starting YYYY-MM-DD,
    found BRK-B under that name, and marked NFLX's 10-for-1 split on 2025-11-17 (splitFactor 10). Its Dec 5
    closes matched Finnhub's previous close for Dec 8 for all 40 companies filled.
Terms (https://www.tiingo.com/about/pricing): "Internal Use Only": "you may only use the data for your own
personal use and you may not display or share the data with another person or organization." So prices stay
on this Mac: never in the public copy, the README or screenshots (check_public.py looks for "tiingo").

Rule for what's asked (Stage 2 of docs/quant-plan.md: five years, decision 5):
  - each company's whole past (PAST_DAYS before today up to the last weekday before today) is asked for once, in
    one request; store["tiingo_full"][ticker] = PAST_DAYS remembers that it was (a young company may simply have
    no older prices). Asking the whole stretch, not just the part before the oldest saved day, also fills
    volume, dividends and splits into days saved earlier, but only where the closes agree (prices.merge_day).
  - SPY, the benchmark, is asked for the same way (sec_crawler passes it with the watched tickers).
  - after that, only gaps: more than GAP_WEEKDAYS weekdays with no saved day (the Mac asleep, a missed check).
  - a stretch Tiingo has answered (even with nothing) is remembered in store["tiingo_asked"] and not asked again,
    so a gap it can't fill (a delisted company) doesn't use up the hourly limit check after check.
  - a day already saved is never overwritten (prices.merge_day): Tiingo only adds missing days.
"""

import os
import time
from datetime import date, timedelta

import requests

from sources.prices import merge_day

URL = "https://api.tiingo.com/tiingo/daily/{}/prices"
PAST_DAYS = 1830     # calendar days of history: five years (decision 5), one request per ticker
GAP_WEEKDAYS = 3     # a longer run of weekdays with no saved price is a gap worth filling (holidays are shorter)
BUDGET = 40          # requests a check, under the free plan's 50 an hour
WAIT = 1.2           # seconds between requests


class Refused(RuntimeError):
    """Tiingo said "too many requests" (HTTP 429)."""


def scrub(text, key):
    """Take the key out of any text before it's printed or saved."""
    text = str(text)
    return text.replace(key, "***") if key else text


def to_days(rows):
    """Tiingo's rows (oldest first) -> [(day, values), ...]. pc is the row before's close (the first row's is None:
    refresh() fills it from the saved day before, if there is one). Rows without a close are left out."""
    out, prev = [], None
    for r in sorted(rows or [], key=lambda r: str(r.get("date", ""))):
        try:
            day, close = str(r["date"])[:10], float(r["close"])
            date.fromisoformat(day)
        except (KeyError, TypeError, ValueError):
            continue
        def num(k):
            try:
                return float(r[k]) if r.get(k) is not None else None
            except (TypeError, ValueError):
                return None
        values = {"c": close, "pc": prev, "o": num("open"), "h": num("high"), "l": num("low"), "src": "tiingo",
                  "v": num("volume"), "ac": num("adjClose")}
        split, div = num("splitFactor"), num("divCash")
        if split and split != 1:
            values["split"] = split
        if div:   # most days pay nothing: saved only when there was a dividend, to keep the file small
            values["div"] = div
        out.append((day, values))
        prev = close
    return out


def weekdays_between(a, b):
    """Weekdays strictly between two dates."""
    n, d = 0, a + timedelta(days=1)
    while d < b:
        n += d.weekday() < 5
        d += timedelta(days=1)
    return n


def prev_weekday(d):
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def wanted(store, tickers, today):
    """[(ticker, start, end), ...]: the stretches of days to ask Tiingo for (see the rule at the top)."""
    out = []
    full = store.get("tiingo_full") or {}
    for t in tickers:
        if full.get(t) != PAST_DAYS:   # the whole past, once (never today: its row may be corrected until 8 PM New York)
            out.append((t, (today - timedelta(days=PAST_DAYS)).isoformat(), prev_weekday(today).isoformat()))
            continue   # that one request covers every gap too
        days = sorted(date.fromisoformat(d) for d in ((store.get("closes") or {}).get(t) or {}))
        # gaps between saved days, and from the newest saved day to the last weekday before today
        edges = days + ([prev_weekday(today) + timedelta(days=1)] if days else [])
        for a, b in zip(edges, edges[1:]):
            if weekdays_between(a, b) > GAP_WEEKDAYS:
                out.append((t, (a + timedelta(days=1)).isoformat(), (b - timedelta(days=1)).isoformat()))
    asked = (store.get("tiingo_asked") or {})
    return [w for w in out if f"{w[1]}..{w[2]}" not in asked.get(w[0], [])]   # a stretch already asked isn't asked again


def full_stretch(start, today):
    """True when a stretch starting at `start` was the whole-past request (not a gap)."""
    return start == (today - timedelta(days=PAST_DAYS)).isoformat()


def refresh(store, tickers, key=None, get=None, sleep=time.sleep, today=None, say=print, budget=BUDGET):
    """Ask for every wanted stretch, up to `budget` requests; the rest wait for the next check.
    Returns the number of days added. Raises KeyError without a key (store["tiingo_status"] says so)."""
    key = key if key is not None else os.environ.get("TIINGO_API_KEY", "").strip()
    if not key:
        store["tiingo_status"] = {"status": "key missing", "detail": "Add TIINGO_API_KEY to .env (free from tiingo.com)"}
        raise KeyError("key missing: add TIINGO_API_KEY to .env (free from tiingo.com)")
    get = get or (lambda url, params, headers: requests.get(url, params=params, headers=headers, timeout=30))
    headers = {"Authorization": f"Token {key}", "Content-Type": "application/json"}
    today = today or date.today()
    todo = wanted(store, tickers, today)
    added, asked, problems, companies = 0, 0, [], set()
    for t, start, end in todo:
        if asked >= budget:
            problems.append(f"{len(todo) - asked} stretches wait for the next check (budget {budget})")
            break
        if asked:
            sleep(WAIT)
        asked += 1
        remember = store.setdefault("tiingo_asked", {}).setdefault(t, [])
        try:
            r = get(URL.format(t), {"startDate": start, "endDate": end}, headers)
            if r.status_code == 429:
                problems.append("Tiingo said too many requests (HTTP 429); the rest wait for the next check")
                break
            if r.status_code == 404:
                say(f"  Tiingo has no prices for {t}")
                problems.append(f"{t}: not found")
                store.setdefault("tiingo_full", {})[t] = PAST_DAYS   # asked; don't ask for the past again
                remember.append(f"{start}..{end}")
                continue
            if r.status_code != 200:
                problems.append(f"{t}: HTTP {r.status_code}")
                continue
            days = to_days(r.json())
        except Exception as e:   # a broken answer: say so, stop Tiingo for this check
            problems.append(f"{t}: {scrub(e, key)[:120]}")
            break
        remember.append(f"{start}..{end}")   # answered: a gap Tiingo can't fill isn't asked for again
        del remember[:-50]
        saved = (store.get("closes") or {}).get(t) or {}
        before = [d for d in saved if d < start]
        if days and days[0][1]["pc"] is None and before:   # the day before this stretch is already saved
            days[0][1]["pc"] = saved[max(before)]["c"]
        for day, values in days:
            result = merge_day(store, t, day, values)
            if result == "added":
                added += 1
                companies.add(t)
            elif result == "differs":
                kept = store["closes"][t][day]   # looked up in the store: a new company's dict is made by merge_day
                say(f"  {t} {day}: Tiingo's close {values['c']} differs from the saved {kept['c']} "
                    f"({kept.get('src', '?')}); the saved one stays")
                flagged = store.setdefault("differs", {}).setdefault(t, [])   # shown on the Data page
                if day not in flagged:
                    flagged.append(day)
        if full_stretch(start, today):   # the whole past came back: not asked again
            store.setdefault("tiingo_full", {})[t] = PAST_DAYS
    status = "failed" if problems and not added else "partly" if problems else "ok"
    store["tiingo_status"] = {"status": status, "detail": (f"{added} days added for {len(companies)} companies"
                                                           + (f"; {'; '.join(problems)}" if problems else ""))[:400]}
    return added
