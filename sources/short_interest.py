"""
sources/short_interest.py: short interest, from FINRA's public twice-a-month files.

Short interest is the number of shares sold short and not yet bought back, as brokers report them on a settlement
date. It's a different number from short VOLUME (sources/shorts.py: how much of one day's trading was short sales).

File: https://cdn.finra.org/equity/otcmarket/biweekly/shrt<YYYYMMDD>.csv, one per settlement date.
Checked on 2026-12-07 (the 2026-11-13 file, 22,538 rows): pipe-separated with quoted fields; columns include
symbolCode, currentShortPositionQuantity, previousShortPositionQuantity, averageDailyVolumeQuantity,
daysToCoverQuantity, changePercent, revisionFlag and settlementDate. It covers exchange-listed stocks (NYSE, Nasdaq)
as well as OTC ones. Share classes have no separator: Berkshire B is BRKB.
Settlement dates are the 15th and the last business day of each month (the business day before, if that day
isn't one); FINRA publishes on the 7th business day after. Days to cover is shown as 1.00 when it's 1 or less.

FINRA's terms allow personal, non-commercial use and forbid redistributing the data, so only the watched
companies' rows are saved, on this computer, and none of it goes into the README or screenshots.
"""

import csv
import io
from datetime import date, timedelta

import requests

URL = "https://cdn.finra.org/equity/otcmarket/biweekly/shrt{day}.csv"
HEADERS = {"User-Agent": "sec-crawler (personal research)"}
KEEP = 6                     # settlement dates to keep: about three months
WAIT_DAYS = 12               # calendar days after settlement before a file is expected (7 business days + slack)
CHANGE = (30, 50, 100)       # % change in shares short since the previous report: low, medium, high


def symbol(ticker):
    return ticker.replace("-", "")   # BRK-B -> BRKB, the way these files write it


def candidate_dates(today, n=KEEP):
    """The last n settlement dates whose files should be out by today, newest first. Each is the 15th or the
    last day of a month, moved back over weekends; a holiday is handled when fetching (it tries the day before)."""
    out = []
    y, m = today.year, today.month
    while len(out) < n:
        last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        for d in (last, date(y, m, 15)):
            while d.weekday() >= 5:
                d -= timedelta(days=1)
            if (today - d).days >= WAIT_DAYS and len(out) < n:
                out.append(d)
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out


def parse(text, tickers):
    """{ticker: {...}} for the watched tickers in one file."""
    want = {symbol(t): t for t in tickers}
    out = {}
    for row in csv.DictReader(io.StringIO(text), delimiter="|"):
        t = want.get(row.get("symbolCode"))
        if not t:
            continue
        try:
            out[t] = {"short": int(row["currentShortPositionQuantity"]), "before": int(row["previousShortPositionQuantity"] or 0),
                      "avg_volume": int(row["averageDailyVolumeQuantity"] or 0),
                      "days_to_cover": float(row["daysToCoverQuantity"] or 0), "revised": bool(row.get("revisionFlag"))}
        except (KeyError, ValueError):
            continue
    return out


def refresh(cache, tickers, today=None, say=print):
    """Fetch any settlement dates not saved yet. cache: {"dates": {"YYYY-MM-DD": {ticker: {...}}}}. Never raises.
    A missing file (holiday, or not out yet) is tried a day earlier, up to 3 days, then left for the next check."""
    today = today or date.today()
    dates = cache.setdefault("dates", {})
    got = 0
    for d in candidate_dates(today):
        if any(abs((date.fromisoformat(k) - d).days) <= 3 for k in dates):
            continue   # this settlement date (or the holiday-shifted one) is saved already
        for back in range(4):
            day = d - timedelta(days=back)
            if day.weekday() >= 5:
                continue
            try:
                r = requests.get(URL.format(day=day.strftime("%Y%m%d")), headers=HEADERS, timeout=60)
                if r.status_code in (403, 404):
                    continue
                r.raise_for_status()
                dates[day.isoformat()] = parse(r.content.decode("utf-8", "replace"), tickers)
                got += 1
                break
            except Exception as e:
                say(f"  short interest for {day} not fetched: {str(e)[:120]}")
                break
    for k in sorted(dates)[:-KEEP]:
        del dates[k]   # keep the cache small
    return got


def series(cache, ticker):
    """[(settlement date, shares short, days to cover)] oldest first."""
    return [(d, row[ticker]["short"], row[ticker]["days_to_cover"])
            for d, row in sorted(cache.get("dates", {}).items()) if ticker in row]


def findings(cache, sector_of, make):
    """Shares sold short rose or fell a lot from the previous report (the file's own previous figure)."""
    found = []
    dates = sorted(cache.get("dates", {}))
    if not dates:
        return found
    latest = dates[-1]
    for t, row in cache["dates"][latest].items():
        if t not in sector_of or not row["before"]:
            continue
        change = (row["short"] / row["before"] - 1) * 100
        lv = next((name for name, cut in zip(("high", "medium", "low"), reversed(CHANGE)) if abs(change) >= cut), None)
        if not lv:
            continue
        way = "rose" if change > 0 else "fell"
        found.append(make(
            "short_interest", f"shares sold short changed {CHANGE[0]}%+ from the previous report",
            t, sector_of, latest,
            f"Shares of {t} sold short and not yet bought back {way} {abs(change):.0f}% in two weeks, to "
            f"{row['short']:,} on {latest} ({row['days_to_cover']:.2f} days of average trading volume).",
            [["Shares sold short", f"{row['short']:,}"], ["Previous report", f"{row['before']:,}"],
             ["Change", f"{change:+.1f}%"], ["Days to cover", f"{row['days_to_cover']:.2f}"],
             ["Average daily volume", f"{row['avg_volume']:,}"]],
            URL.format(day=latest.replace("-", "")), lv,
            f"{lv}: {abs(change):.0f}% change ({CHANGE[2]}%+ = high, {CHANGE[1]}%+ = medium, {CHANGE[0]}%+ = low)",
            {"type": "short_interest", "points": series(cache, t), "flagged": True},
            "Short interest as brokers reported it to FINRA for the settlement date"
            + (" (FINRA marked this report as revised)" if row["revised"] else "")
            + ". It says how many shares are sold short, not why."))
    return found
