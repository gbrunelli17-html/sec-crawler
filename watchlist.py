"""
watchlist.py: reads watchlist.txt, the list of companies the crawler watches.

The file looks like this:

    # a line starting with # is a note
    [Big tech]
    AAPL
    MSFT
    [Travel]
    ABNB = Airbnb      # optional: "= name" is what to search the news for

Only companies that file 10-Qs/10-Ks with the SEC work (foreign filers like TSMC use other forms).
Share classes are written with a dash, like BRK-B.
"""

import re
from pathlib import Path

TICKER = re.compile(r"[A-Z][A-Z0-9.-]{0,9}")   # AAPL, BRK-B, BF.B


class WatchlistError(ValueError):
    """Something in watchlist.txt can't be read; the message says which line and why."""


def parse(text):
    """Returns (sectors, news_names): {sector: [tickers]} in file order, and {ticker: name} for '= name' lines."""
    sectors, names, seen = {}, {}, {}
    sector = "Other"   # tickers above the first [Sector] line
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()   # drop notes
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            sector = line[1:-1].strip()
            if not sector:
                raise WatchlistError(f"line {n}: a sector needs a name, like [Big tech]")
            continue
        ticker, _, name = (part.strip() for part in line.partition("="))
        ticker = ticker.upper()
        if not TICKER.fullmatch(ticker):
            raise WatchlistError(f"line {n}: {raw.strip()!r} isn't a ticker (letters, like AAPL or BRK-B)")
        if ticker in seen:
            raise WatchlistError(f"line {n}: {ticker} is already listed on line {seen[ticker]}")
        seen[ticker] = n
        sectors.setdefault(sector, []).append(ticker)
        if name:
            names[ticker] = name
    if not seen:
        raise WatchlistError("no companies listed")
    return sectors, names


def load(path):
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"Missing {path.name}: it lists the companies to watch. See the README.")
    try:
        return parse(path.read_text(encoding="utf-8"))
    except WatchlistError as e:
        raise SystemExit(f"Can't read {path.name}, {e}")
