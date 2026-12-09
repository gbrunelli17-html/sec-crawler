"""
sources/gdelt_topics.py: world, economy, oil and natural gas headlines from the GDELT DOC 2.0 API (no key),
for the headline store (sources/headlines.py). Uses search() from sources/news.py, so the waits and the backing
off when GDELT says "too many requests" are the same as for the company news.

GDELT's own message on a 429: "Please limit requests to one every 5 seconds". This waits news.WAIT (10 s)
between requests, which is within that. Terms: GDELT's data is free to use with credit to the GDELT Project;
only the title, outlet, link and time are saved.

Time: GDELT gives "seendate", when GDELT's crawler found the article, not when the site published it. It's saved
as "published" with published_note "GDELT first saw it", so it's never mistaken for the site's own time.
"""

import re
import time
from datetime import datetime, timezone

from sources import news

TOPICS = {   # name -> (GDELT search, tags for the headline store)
    "oil": ('("crude oil" OR "oil prices" OR OPEC OR "Brent crude" OR "WTI crude") sourcelang:english',
            {"commodities": ["crude oil"]}),
    "natural gas": ('("natural gas" OR "LNG" OR "Henry Hub" OR "gas prices") sourcelang:english',
                    {"commodities": ["natural gas"]}),
    "economy": ('(inflation OR recession OR "interest rates" OR "jobs report" OR "consumer prices" OR "Federal Reserve") sourcelang:english',
                {"topics": ["Economy"]}),
    "world": ('(sanctions OR tariffs OR "trade war" OR ceasefire OR "military strike" OR "supply chain") sourcelang:english',
              {"topics": ["World"]}),
}
# GDELT matches words anywhere in an article, so a search's tag is kept only when the TITLE names the commodity
# (checked on real results: "Wall Street opens higher" came back from the oil search)
NAMES = {"crude oil": re.compile(r"\b(oil|crude|opec|brent|wti|petroleum|refiner\w*|barrels?)\b", re.I),
         "natural gas": re.compile(r"\b(natural gas|lng|henry hub|gas prices?|gas storage)\b", re.I)}
TIMESPAN, MAX = "2d", 75   # each check looks back two days (checks are daily, so they overlap)


def to_headlines(articles, tags):
    """GDELT articles -> headline dicts for the store."""
    out = []
    for a in articles:
        try:
            seen = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat()
        except (KeyError, ValueError):
            continue
        out.append({"title": a.get("title", ""), "source": a.get("domain", ""), "link": a.get("url", ""),
                    "published": seen, "published_note": "GDELT first saw it", "feed": "gdelt",
                    "tickers": [], "commodities": [c for c in tags.get("commodities", []) if NAMES[c].search(a.get("title", ""))],
                    "topics": tags.get("topics", [])})
    return out


def fetch(say=print, sleep=time.sleep, search=None):
    """Every topic, news.WAIT seconds apart. Stops at the first refusal (news.Refused): asking again only makes
    GDELT wait longer. Returns the headlines got so far; raises only if nothing came back and GDELT refused."""
    search = search or news.search
    out, refused = [], None
    for i, (name, (q, tags)) in enumerate(TOPICS.items()):
        if i:
            sleep(news.WAIT)
        try:
            out += to_headlines(search(q, TIMESPAN, MAX, say), tags)
        except news.Refused as e:
            refused = e
            say(f"  GDELT refused the '{name}' search; topics after it wait for the next check")
            break
    sleep(news.WAIT)   # so the company news that follows doesn't come too soon after
    if refused and not out:
        raise refused
    return out
