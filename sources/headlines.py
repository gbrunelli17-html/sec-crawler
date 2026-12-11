"""
sources/headlines.py: one store for every headline the crawler collects (Fed RSS, GDELT topics, Finnhub, ...),
saved in data/headlines.json.

For each headline it keeps only: the title, the publisher, the link, when it was published, when the crawler first
saw it, and which watched tickers / commodities / topics it is about. Never the article's text.

The same story often runs on many sites under almost the same title. add() merges those: a new headline whose
title is nearly the same as one already saved (published within DUP_HOURS of it) is added to that one's "also"
list instead of becoming a second story, so one story on 20 sites counts once.

Plain functions, no internet: the sources fetch, this file only sorts and merges (tests use made-up headlines).
"""

import hashlib
import re
from datetime import datetime, timedelta, timezone

DUP_HOURS = 48         # copies of one story are published within this many hours of each other
DUP_SIMILAR = 0.8      # share of title words two headlines must have in common to count as the same story
KEEP_DAYS = 60         # older headlines are dropped, so the file stays small
KEEP_DAYS_BY_FEED = {"finnhub": 14}   # Finnhub sends ~1,000 a day for 61 companies: two weeks is plenty
STOP = {"a", "an", "the", "of", "to", "in", "on", "for", "and", "or", "at", "by", "with", "as", "is", "are", "its", "s"}


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def words(title):
    """'Fed Holds Rates Steady - Reuters' -> {'fed', 'holds', 'rates', 'steady'}: lower case, no punctuation,
    no small words, and no ' - Publisher' tail (many sites add their own name to the title)."""
    title = re.sub(r"\s+[-|–—]\s+[^-|–—]{2,40}$", "", title.strip())
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in STOP}


def similar(a, b):
    """Share of words two titles have in common (0 to 1), counted against the shorter one."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def when(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def item_id(link):
    return hashlib.sha1(link.encode()).hexdigest()[:16]


def add(store, new, seen_at=None, today=None):
    """Add headlines to store["items"]. new: dicts with title, source, link, published (ISO, UTC), feed, and
    optional tickers / commodities / topics lists. Returns (added, merged): new stories, and copies of saved ones."""
    items = store.setdefault("items", {})
    seen_at = seen_at or now_iso()
    known_links = {i["link"] for i in items.values()} | {a["link"] for i in items.values() for a in i.get("also", [])}
    added = merged = 0
    too_old = (today or datetime.now(timezone.utc)) - timedelta(days=KEEP_DAYS)   # prune() would drop it again
    by_day = {}   # saved stories by publication day, so a new headline is only compared with the few days around it
    for i in items.values():
        by_day.setdefault(when(i["published"]).date(), []).append((i, words(i["title"])))   # each title split once
    for h in new:
        if not h.get("title") or not h.get("link") or not h.get("published") or h["link"] in known_links:
            continue
        if when(h["published"]) < too_old or when(h["published"]) < keep_from(h.get("feed"), today):
            continue
        w, t = words(h["title"]), when(h["published"])
        near = [i for k in range(-2, 3) for i in by_day.get((t + timedelta(days=k)).date(), [])]
        twin = next((i for i, iw in near
                     if similar(w, iw) >= DUP_SIMILAR and abs(when(i["published"]) - t) <= timedelta(hours=DUP_HOURS)), None)
        if twin:   # the same story from another site: one more copy, and any new tags, on the saved one
            twin.setdefault("also", []).append({"source": h["source"], "link": h["link"], "published": h["published"],
                                                "feed": h.get("feed", "")})   # a Finnhub copy must stay off the public copy
            for k in ("tickers", "commodities", "topics"):
                twin[k] = sorted(set(twin.get(k, [])) | set(h.get(k, [])))
            if t < when(twin["published"]):
                twin["published"] = h["published"]   # the story's earliest publication
            merged += 1
        else:
            items[item_id(h["link"])] = {"title": h["title"].strip(), "source": h["source"], "link": h["link"],
                                         "published": h["published"], "first_seen": seen_at, "feed": h["feed"],
                                         "tickers": sorted(set(h.get("tickers", []))), "commodities": sorted(set(h.get("commodities", []))),
                                         "topics": sorted(set(h.get("topics", []))), "also": [],
                                         **({"published_note": h["published_note"]} if h.get("published_note") else {})}
            by_day.setdefault(t.date(), []).append((items[item_id(h["link"])], w))
            added += 1
        known_links.add(h["link"])
    return added, merged


def keep_from(feed, today=None):
    """The oldest publication time kept for a feed (KEEP_DAYS, or the feed's own shorter limit)."""
    return (today or datetime.now(timezone.utc)) - timedelta(days=KEEP_DAYS_BY_FEED.get(feed, KEEP_DAYS))


def prune(store, today=None):
    """Drop headlines published more than KEEP_DAYS ago (14 days for Finnhub's)."""
    items = store.get("items", {})
    for k in [k for k, i in items.items() if when(i["published"]) < keep_from(i.get("feed"), today)]:
        del items[k]


def note_source(store, name, status, detail=""):
    """Remember how each source did on its last try ("ok", "key missing", "failed", ...), for the dashboard."""
    store.setdefault("sources", {})[name] = {"status": status, "detail": detail[:200], "checked": now_iso()}


def is_finnhub(copy):
    """True for a Finnhub headline or copy (personal use only, never on the public copy). Copies saved before the
    feed was recorded on them are told apart by their link, which Finnhub always serves from finnhub.io."""
    return copy.get("feed") == "finnhub" or "finnhub.io" in (copy.get("link") or "").lower()
