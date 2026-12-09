"""
sources/fed_rss.py: Federal Reserve press releases and speeches, from the Board's official RSS feeds
(https://www.federalreserve.gov/feeds/feeds.htm). No key.

Terms (https://www.federalreserve.gov/disclaimer.htm): information on the Board's site is in the public domain
"unless otherwise indicated", may be copied, and should be credited to the Board. We save only titles and links.
Checked on real feeds (Dec 2026): RSS 2.0, items with title, link, guid, description, category, pubDate
("Tue, 24 Nov 2026 19:00:00 GMT"). "press_all" holds every press release (monetary, regulation, orders...),
"speeches_and_testimony" both kinds of talks, so two requests cover the Board.
"""

import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime

import requests

FEEDS = {"press_all": "Press release", "speeches_and_testimony": "Speech or testimony"}
URL = "https://www.federalreserve.gov/feeds/{}.xml"
HEADERS = {"User-Agent": "sec-crawler research script (personal use)"}   # no personal details


def parse(xml_bytes, kind):
    """One feed's XML -> headline dicts for sources/headlines.py."""
    out = []
    for it in ET.fromstring(xml_bytes).iter("item"):
        title, link, day = (it.findtext("title") or "").strip(), (it.findtext("link") or "").strip(), it.findtext("pubDate")
        if not (title and link and day):
            continue
        published = parsedate_to_datetime(day).astimezone(timezone.utc).isoformat()   # always UTC
        topics = ["Federal Reserve"] + ([kind] if kind else []) + [c.text.strip() for c in it.findall("category") if c.text]
        out.append({"title": title, "source": "Federal Reserve Board", "link": link, "feed": "fed_rss",
                    "published": published,
                    "tickers": [], "commodities": [], "topics": topics})
    return out


def fetch(get=None):
    """Both feeds -> headline dicts. get: a function like requests.get (tests pass a fake one)."""
    get = get or (lambda url: requests.get(url, headers=HEADERS, timeout=30))
    out = []
    for name, kind in FEEDS.items():
        r = get(URL.format(name))
        r.raise_for_status()
        out += parse(r.content, kind)
    return out
