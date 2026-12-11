"""
timing.py: when could anyone have acted on a finding? The one place that answers it (Stage 5 of docs/quant-plan.md).

A finding's `date` is the EVENT (a trade date, a quarter end). What matters for testing it is when it became
PUBLIC: `public_at`. The event study (research/event_study.py) and paper trading (paper/) both get their first
possible price from earliest_fill() here, so neither can use a price from before the news was out.

public_at is the later of:
  - the end of the filing date (New York time) of the newest filing the finding depends on, and
  - the SEC's acceptance time of that filing, when saved ("accepted", from the submissions list).
The SEC writes acceptanceDateTime with a "Z" (UTC). Checked on AAPL's real list (Dec 2026): Form 4s accepted at
"23:30:25.000Z" carry the same filing date, which only fits UTC (18:30 New York; EDGAR stops at 10 pm), so it's read
as UTC. The SEC insider data sets give a filing date with no time, so those use the end of that day: never earlier
than the truth.

earliest_fill(public_at) = the open (9:30 New York) of the first trading day AFTER public_at's New York date, even
when the filing came out before that day's open. That gives up a few hours on purpose: EDGAR can take a while to
show a filing, and "the next day's open" is easy to check by hand. Trading days are SPY's saved days, so holidays
need no calendar of our own.
"""
from bisect import bisect_right
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
END_OF_DAY = time(23, 59, 59)


class LookAhead(ValueError):
    """A price from before a finding was public was about to be used."""


def to_ny(stamp):
    """An ISO time ("2026-12-10T23:30:25.000Z" or with an offset) -> an aware New York datetime. None if unreadable."""
    if not stamp:
        return None
    try:
        dt = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:   # no zone given: the SEC's times are UTC (see above)
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(NY)


def end_of_day(day):
    """'2026-12-10' -> 23:59:59 that day in New York."""
    return datetime.combine(datetime.fromisoformat(day[:10]).date(), END_OF_DAY, tzinfo=NY)


def public_at(filings):
    """When the newest of these filings was public (see the rule at the top), as a New York datetime.
    filings: dicts with "date" (filing date) and maybe "accepted". None if none of them has a date."""
    best = None
    for f in filings:
        if not f.get("date"):
            continue
        t = end_of_day(f["date"])
        acc = to_ny(f.get("accepted"))
        if acc and acc > t:   # accepted after the end of its own filing date (shouldn't happen): the later time wins
            t = acc
        best = t if best is None or t > best else best
    return best


def earliest_fill(public, trading_days):
    """The first trading day (from the sorted list `trading_days`, 'YYYY-MM-DD') strictly after public's New York
    date: the open of that day is the first price anyone can use. None if no such day is saved yet."""
    if public is None:
        return None
    day = public.astimezone(NY).date().isoformat()
    i = bisect_right(trading_days, day)
    return trading_days[i] if i < len(trading_days) else None


def check_window(fill_day, window_days):
    """Raise LookAhead if any day of a price window comes before the finding's earliest fill."""
    early = [d for d in window_days if d < fill_day]
    if early:
        raise LookAhead(f"price window uses {early[0]}, before the earliest fill {fill_day}")
