"""
sources/shorts.py: off-exchange short volume, from FINRA's public daily files.

File: https://cdn.finra.org/equity/regsho/daily/CNMSshvol<YYYYMMDD>.txt (one per trading day, by 6pm ET)
Format (checked on the 2026-12-04 file): pipe-separated, header Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market,
last line = number of records. Volumes can have decimals; Market can list several facilities ("B,Q,N");
BRK-B is written BRK/B. Days without trading (weekends, holidays) answer 403.

IMPORTANT, and said on every chart: this is volume reported to FINRA's off-exchange facilities, NOT short
interest (how many shares are sold short and still open). A high share of short sales here is common,
because market makers sell short to fill buy orders. The finding is only about a company's share
jumping far above its own recent level.

Only the watched tickers' rows are saved (not the whole file), and a day once saved is never fetched again.
"""

from datetime import date, timedelta

import requests

URL = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{day}.txt"
HEADERS = {"User-Agent": "sec-crawler (personal research)"}
LOOKBACK = 40            # calendar days to keep (about 28 trading days)
BASE_DAYS = 20           # the "normal": the average of the 20 trading days before the latest one
MIN_DAYS = 15            # need at least this many earlier days before anything can be flagged
JUMP = (15, 20, 30)      # latest share minus the 20-day average, in % points: low, medium, high


def symbol(ticker):
    return ticker.replace("-", "/")   # BRK-B -> BRK/B, the way FINRA writes it


def parse(text, tickers):
    """{ticker: {"short": x, "total": y}} for the watched tickers in one day's file."""
    want = {symbol(t): t for t in tickers}
    out = {}
    for line in text.splitlines()[1:]:
        parts = line.split("|")
        if len(parts) < 6 or parts[1] not in want:
            continue
        try:
            short, total = float(parts[2]), float(parts[4])
        except ValueError:
            continue
        out[want[parts[1]]] = {"short": short, "total": total}
    return out


def refresh(cache, tickers, today=None, say=print):
    """Fetch any missing days in the lookback window. cache: {"days": {"YYYY-MM-DD": {...} or None}}.
    None marks a day with no file (weekend/holiday), so it isn't asked for again. Never raises."""
    today = today or date.today()
    days = cache.setdefault("days", {})
    got = 0
    for back in range(1, LOOKBACK + 1):   # today's file isn't out until 6pm ET, so start with yesterday
        d = today - timedelta(days=back)
        key = d.isoformat()
        if key in days or d.weekday() >= 5:
            continue
        try:
            r = requests.get(URL.format(day=d.strftime("%Y%m%d")), headers=HEADERS, timeout=30)
            if r.status_code in (403, 404):
                days[key] = None   # market holiday: no file
                continue
            r.raise_for_status()
            days[key] = parse(r.text, tickers); got += 1
        except Exception as e:   # leave it out; it's tried again next check
            say(f"  short volume for {key} not fetched: {str(e)[:120]}")
    for key in [k for k in days if k < (today - timedelta(days=LOOKBACK)).isoformat()]:
        del days[key]   # keep the cache small
    return got


def series(cache, ticker):
    """[(day, short share %, short, total)] oldest first, trading days with data only."""
    out = []
    for day in sorted(cache.get("days", {})):
        row = (cache["days"][day] or {}).get(ticker)
        if row and row["total"] > 0:
            out.append((day, round(row["short"] / row["total"] * 100, 2), row["short"], row["total"]))
    return out


def short_findings(cache, sector_of, make):
    found = []
    for t in sector_of:
        s = series(cache, t)
        if len(s) < MIN_DAYS + 1:
            continue
        base = s[-BASE_DAYS - 1:-1]
        avg = sum(x[1] for x in base) / len(base)
        day, share, short, total = s[-1]
        jump = share - avg
        lv = next((name for name, cut in zip(("high", "medium", "low"), reversed(JUMP)) if jump >= cut), None)
        if not lv:
            continue
        found.append(make(
            "short_volume", f"off-exchange short volume share at least {JUMP[0]} points above its own {BASE_DAYS}-day average",
            t, sector_of, day,
            f"On {day}, {share:.0f}% of {t}'s off-exchange volume reported to FINRA was short sales, "
            f"{jump:.0f} points above its {len(base)}-day average of {avg:.0f}%. This is short volume, not short interest.",
            [["Short share that day", f"{share:.1f}%"], [f"{len(base)}-day average", f"{avg:.1f}%"],
             ["Short volume", f"{short:,.0f}"], ["Off-exchange volume", f"{total:,.0f}"]],
            URL.format(day=day.replace("-", "")), lv,
            f"{lv}: {jump:.0f} points above average ({JUMP[2]}+ = high, {JUMP[1]}+ = medium, {JUMP[0]}+ = low)",
            {"type": "shorts", "points": [[d, sh] for d, sh, _, _ in s[-BASE_DAYS - 1:]], "avg": round(avg, 2)},
            "FINRA counts only trades reported to its off-exchange facilities. Short volume is not short interest: "
            "much of it is market makers filling buy orders."))
    return found
