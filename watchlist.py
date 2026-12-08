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


# ---- changing the list (the dashboard's Watchlist editor, through server.py) ----
# These work on the file's text, line by line, so the notes (# lines) and the order stay exactly as they were.

SECTOR_NAME = re.compile(r"[A-Za-z0-9 &'/,.+-]{1,40}")   # plain words, like "Chips & AI"


def add_ticker(text, ticker, sector, name=""):
    """The file's text with ticker added at the end of [sector] (a new [sector] goes at the bottom).
    Raises WatchlistError with a plain reason if it can't be added."""
    ticker, sector, name = ticker.strip().upper(), sector.strip(), name.strip()
    if not TICKER.fullmatch(ticker):
        raise WatchlistError(f"{ticker!r} isn't a ticker (letters, like AAPL or BRK-B)")
    if not SECTOR_NAME.fullmatch(sector):
        raise WatchlistError("a sector name is 1 to 40 letters, digits, spaces or & ' / , . + -")
    if name and not SECTOR_NAME.fullmatch(name):
        raise WatchlistError("a news name is 1 to 40 plain characters, like Airbnb")
    sectors, _ = parse(text)
    for s, tickers in sectors.items():
        if ticker in tickers:
            raise WatchlistError(f"{ticker} is already watched, under {s}")
    line = ticker + (f" = {name}" if name else "")
    lines = text.splitlines()
    # find the [sector] heading, then the last ticker line before the next heading
    at, last = None, None
    for i, raw in enumerate(lines):
        bare = raw.split("#", 1)[0].strip()
        if bare.startswith("[") and bare.endswith("]"):
            if at is not None:
                break
            if bare[1:-1].strip() == sector:
                at = last = i
        elif at is not None and bare:
            last = i
    if at is None:   # a new sector, at the bottom
        lines += ["", f"[{sector}]", line]
    else:
        lines.insert(last + 1, line)
    new = "\n".join(lines) + "\n"
    parse(new)   # never write a file the crawler can't read
    return new


def remove_ticker(text, ticker):
    """The file's text without ticker's line. An emptied sector heading is left in place (harmless)."""
    ticker = ticker.strip().upper()
    lines, kept, found = text.splitlines(), [], False
    for raw in lines:
        bare = raw.split("#", 1)[0].strip()
        if bare.partition("=")[0].strip().upper() == ticker and not bare.startswith("["):
            found = True
            continue
        kept.append(raw)
    if not found:
        raise WatchlistError(f"{ticker} isn't on the watchlist")
    new = "\n".join(kept) + "\n"
    parse(new)   # refuses to empty the list completely
    return new
