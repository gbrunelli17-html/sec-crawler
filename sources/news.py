"""
sources/news.py: how much news each company is getting, from the GDELT DOC 2.0 API (free, no key).

Docs: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
Checked on real responses: mode=artlist&format=json returns articles[] with url, title, seendate
("20261206T160000Z"), domain, language, sourcecountry; up to 250 per request; the last 3 months at most.

What's saved: headline, outlet (domain), date and link. Never the article text.
GDELT refuses requests that come too fast (HTTP 429), and in testing it also refused requests 6 and 20
seconds apart, so this waits 10 seconds between requests, backs off on 429, and gives up on a company
for this round after 3 tries. A company that couldn't be fetched is marked so, never shown as "no news".

The counting and the spike rule are plain functions (no internet), so tests feed them made-up articles.
"""

import re
import time
from datetime import date, datetime, timedelta, timezone

import requests

URL = "https://api.gdeltproject.org/api/v2/doc/doc"
HEADERS = {"User-Agent": "sec-crawler (personal research)"}
WAIT = 10                    # seconds between requests
BACKOFF = (30, 60, 120)      # seconds to wait after each 429, then skip the company this round
REFRESH_HOURS = 6            # a company's news is fetched at most this often
DAYS = 14                    # how far back each request looks
RECENT_DAYS = 3              # the "now" window (complete days before today)
MIN_BASE_DAYS = 5            # need this many complete normal days, or no spike can be called
SPIKE = (3, 5, 10)           # recent daily average vs normal: low, medium, high
SPIKE_MIN_ARTICLES = 10      # and at least this many articles in the recent window
KEYWORDS = {                 # counted in headlines, as context only
    "layoffs": r"\blay ?offs?\b|\bjob cuts?\b",
    "lawsuit": r"\blawsuits?\b|\bsues\b|\bsued\b",
    "recall": r"\brecalls?\b|\brecalled\b",
    "investigation": r"\binvestigations?\b|\bprobes?\b",
    "acquisition": r"\bacquisitions?\b|\bacquires?\b|\bto buy\b|\btakeover\b",
    "guidance": r"\bguidance\b|\bforecasts?\b|\boutlook\b",
}

# ticker -> (search phrases, headline names). Hand-checked: never the bare ticker ("T", "V", "F", "C", "GE"
# match junk). A headline must contain one of the names (case-sensitive, whole word) to count.
TERMS = {
    "AAPL": (["Apple Inc", "Apple"], ["Apple"]), "MSFT": (["Microsoft"], ["Microsoft"]),
    "GOOGL": (["Alphabet", "Google"], ["Alphabet", "Google"]), "AMZN": (["Amazon"], ["Amazon"]),
    "META": (["Meta Platforms", "Facebook", "Instagram"], ["Meta", "Facebook", "Instagram"]),
    "NFLX": (["Netflix"], ["Netflix"]), "ORCL": (["Oracle"], ["Oracle"]), "CRM": (["Salesforce"], ["Salesforce"]),
    "ADBE": (["Adobe"], ["Adobe"]), "NVDA": (["Nvidia"], ["Nvidia", "NVIDIA"]), "AVGO": (["Broadcom"], ["Broadcom"]),
    "AMD": (["Advanced Micro Devices", "AMD"], ["AMD"]), "INTC": (["Intel"], ["Intel"]), "MU": (["Micron"], ["Micron"]),
    "QCOM": (["Qualcomm"], ["Qualcomm"]), "PLTR": (["Palantir"], ["Palantir"]),
    "JPM": (["JPMorgan"], ["JPMorgan", "JP Morgan", "Chase"]), "BAC": (["Bank of America"], ["Bank of America", "BofA"]),
    "WFC": (["Wells Fargo"], ["Wells Fargo"]), "C": (["Citigroup", "Citibank"], ["Citigroup", "Citi", "Citibank"]),
    "GS": (["Goldman Sachs"], ["Goldman"]), "MS": (["Morgan Stanley"], ["Morgan Stanley"]),
    "BRK-B": (["Berkshire Hathaway"], ["Berkshire"]), "BLK": (["BlackRock"], ["BlackRock"]),
    "SCHW": (["Charles Schwab"], ["Schwab"]), "V": (["Visa Inc", "Visa payments"], ["Visa"]),
    "MA": (["Mastercard"], ["Mastercard"]), "AXP": (["American Express"], ["American Express", "Amex"]),
    "COIN": (["Coinbase"], ["Coinbase"]), "HOOD": (["Robinhood"], ["Robinhood"]),
    "MSTR": (["MicroStrategy", "Strategy Inc", "Michael Saylor"], ["MicroStrategy", "Strategy", "Saylor"]),
    "UNH": (["UnitedHealth"], ["UnitedHealth", "Optum"]), "LLY": (["Eli Lilly"], ["Lilly"]),
    "JNJ": (["Johnson & Johnson"], ["Johnson & Johnson", "J&J"]), "PFE": (["Pfizer"], ["Pfizer"]),
    "MRK": (["Merck"], ["Merck"]), "ABBV": (["AbbVie"], ["AbbVie"]), "XOM": (["Exxon"], ["Exxon", "ExxonMobil"]),
    "CVX": (["Chevron"], ["Chevron"]), "COP": (["ConocoPhillips"], ["ConocoPhillips", "Conoco"]),
    "WMT": (["Walmart"], ["Walmart"]), "COST": (["Costco"], ["Costco"]), "HD": (["Home Depot"], ["Home Depot"]),
    "MCD": (["McDonald's"], ["McDonald's", "McDonald’s"]), "KO": (["Coca-Cola"], ["Coca-Cola", "Coke"]),
    "PEP": (["PepsiCo"], ["PepsiCo", "Pepsi"]), "NKE": (["Nike"], ["Nike"]), "SBUX": (["Starbucks"], ["Starbucks"]),
    "DIS": (["Disney"], ["Disney"]), "TSLA": (["Tesla"], ["Tesla"]), "F": (["Ford Motor"], ["Ford"]),
    "GM": (["General Motors"], ["General Motors", "GM"]), "CAT": (["Caterpillar"], ["Caterpillar"]),
    "BA": (["Boeing"], ["Boeing"]), "GE": (["GE Aerospace", "General Electric"], ["GE Aerospace", "General Electric", "GE"]),
    "LMT": (["Lockheed Martin"], ["Lockheed"]), "RTX": (["RTX Corp", "Raytheon", "Pratt & Whitney"], ["RTX", "Raytheon", "Pratt"]),
    "UPS": (["United Parcel Service", "UPS"], ["UPS"]), "DE": (["Deere", "John Deere"], ["Deere"]),
    "T": (["AT&T"], ["AT&T"]), "VZ": (["Verizon"], ["Verizon"]),
}


# ---------------- plain functions (tested with made-up articles) ----------------

def add_names(names):
    """Search words from watchlist.txt ("ABNB = Airbnb"): the name is searched for and must appear in a headline.
    Companies without a name there keep their hand-checked words in TERMS (or get no news if they have none)."""
    for ticker, name in names.items():
        TERMS[ticker] = ([name], [name])


def query(ticker):
    phrases = TERMS[ticker][0]
    inner = " OR ".join(f'"{p}"' for p in phrases)
    return (f"({inner})" if len(phrases) > 1 else inner) + " sourcelang:english"


def names_in(title, names):
    return any(re.search(r"(?<![A-Za-z])" + re.escape(n) + r"(?![A-Za-z])", title) for n in names)


def clean(articles, names):
    """Keep English articles whose headline names the company; drop copies of the same story
    (same headline on the same outlet, or the same headline anywhere on the same day)."""
    out, seen = [], set()
    for a in articles:
        title = (a.get("title") or "").strip()
        if not title or (a.get("language") or "English") != "English" or not names_in(title, names):
            continue
        day = (a.get("seendate") or "")[:8]
        norm = re.sub(r"[^a-z0-9 ]", "", title.lower())
        norm = re.sub(r"\s+", " ", norm).strip()
        if (norm, a.get("domain")) in seen or (norm, day) in seen:
            continue
        seen.add((norm, a.get("domain"))); seen.add((norm, day))
        if len(day) == 8:
            out.append({"title": title[:200], "url": a.get("url", ""), "domain": a.get("domain", ""),
                        "date": f"{day[:4]}-{day[4:6]}-{day[6:]}"})
    return out


def daily_counts(articles, capped, today):
    """{date: count} for the complete days in the window. If the 250-article cap was hit, days before the
    oldest article returned are unknown (not zero), so they're left out, along with that oldest partial day."""
    first = (today - timedelta(days=DAYS)).isoformat()
    if capped and articles:
        first = (date.fromisoformat(min(a["date"] for a in articles)) + timedelta(days=1)).isoformat()
    days = []
    d = date.fromisoformat(first)
    while d < today:   # today isn't over yet, so it's left out
        days.append(d.isoformat()); d += timedelta(days=1)
    counts = {d: 0 for d in days}
    for a in articles:
        if a["date"] in counts:
            counts[a["date"]] += 1
    return counts


def keyword_counts(articles):
    return {k: sum(1 for a in articles if re.search(p, a["title"], re.I)) for k, p in KEYWORDS.items()}


def spike(counts):
    """-> dict with recent/normal averages and the multiple, or None if there isn't enough normal history."""
    days = sorted(counts)
    recent, base = days[-RECENT_DAYS:], days[:-RECENT_DAYS]
    if len(recent) < RECENT_DAYS or len(base) < MIN_BASE_DAYS:
        return None
    r_total = sum(counts[d] for d in recent)
    r_avg, b_avg = r_total / len(recent), sum(counts[d] for d in base) / len(base)
    return {"recent_total": r_total, "recent_avg": round(r_avg, 2), "normal_avg": round(b_avg, 2),
            "times": round(r_avg / max(b_avg, 1), 2),   # a normal under 1 a day counts as 1, so 0 -> 4 isn't "infinite"
            "recent_days": recent, "base_days": len(base)}


def news_findings(news, sector_of, make):
    """A company's news volume over the last RECENT_DAYS complete days is well above its own normal."""
    found = []
    for t, n in news.items():
        if t not in sector_of or n.get("status") != "ok":
            continue
        s = spike(n["daily"])
        if not s or s["recent_total"] < SPIKE_MIN_ARTICLES:
            continue
        lv = next((name for name, cut in zip(("high", "medium", "low"), reversed(SPIKE)) if s["times"] >= cut), None)
        if not lv:
            continue
        recent = [a for a in n["articles"] if a["date"] in s["recent_days"]]
        kw = {k: v for k, v in keyword_counts(recent).items() if v}
        found.append(make(
            "news_spike", f"news volume over the last {RECENT_DAYS} days at least {SPIKE[0]}x the company's normal, with {SPIKE_MIN_ARTICLES}+ articles",
            t, sector_of, s["recent_days"][-1],
            f"{t} was in {s['recent_total']} English-language news headlines over the {RECENT_DAYS} days to {s['recent_days'][-1]}, "
            f"{s['times']:.1f}x its normal of about {s['normal_avg']:.1f} a day.",
            [["Articles, last 3 days", str(s["recent_total"])], ["Per day now", f"{s['recent_avg']:.1f}"],
             ["Normal per day", f"{s['normal_avg']:.1f} (over {s['base_days']} days)"], ["Times normal", f"{s['times']:.1f}x"]]
            + ([["Headline words", ", ".join(f"{k} {v}" for k, v in kw.items())]] if kw else []),
            recent[0]["url"] if recent else "https://api.gdeltproject.org/api/v2/doc/doc", lv,
            f"{lv}: {s['times']:.1f}x normal ({SPIKE[2]}x+ = high, {SPIKE[1]}x+ = medium, {SPIKE[0]}x+ = low)",
            {"type": "news", "daily": n["daily"], "normal": s["normal_avg"], "recent_days": s["recent_days"],
             "headlines": [{"title": a["title"], "url": a["url"], "domain": a["domain"], "date": a["date"]} for a in recent[:5]],
             "capped": n.get("capped", False)},
            "Counted from GDELT's article list: headlines that name the company, copies of one story counted once. "
            "Volume says how much was written, not whether it was good or bad news."
            + (" GDELT's 250-article limit was reached, so older days are left out of the normal." if n.get("capped") else "")))
    return found


# ---------------- downloading (the only part that uses the internet) ----------------

class Refused(RuntimeError):
    """GDELT said "too many requests" even after waiting: it's turning us away for now."""


def fetch(ticker, say=print):
    """One request for a company's last DAYS days of articles. Returns the raw list, or raises after BACKOFF."""
    return search(query(ticker), f"{DAYS}d", 250, say)


def search(q, timespan, maxrecords, say=print):
    """Any GDELT DOC search (artlist, newest first). Returns the raw articles, or raises Refused after BACKOFF."""
    params = {"query": q, "mode": "artlist", "format": "json", "maxrecords": maxrecords,
              "timespan": timespan, "sort": "datedesc"}
    for wait in (*BACKOFF, None):
        r = requests.get(URL, params=params, headers=HEADERS, timeout=40)
        if r.status_code == 429:
            if wait is None:
                raise Refused("GDELT kept refusing (HTTP 429, too many requests)")
            say(f"  GDELT asked to slow down; waiting {wait}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        if not r.text.strip():
            return []   # GDELT answers a search with no results with an empty page
        try:
            return r.json().get("articles", [])
        except ValueError:   # GDELT explains some problems (like a search it won't run) in plain text
            raise RuntimeError("GDELT answered with text instead of data: " + " ".join(r.text.split())[:150])
    return []


def missing(news, tickers):
    """Watched companies (that have a news search) with no counts saved yet."""
    return [t for t in tickers if t in TERMS and news.get(t, {}).get("status") != "ok"]


def fill_all(news, tickers, max_hours=6, pause_minutes=20, say=print, save=None, sleep=time.sleep, clock=time.time):
    """Rounds of refresh() until every company has counts, pausing between rounds because GDELT refuses
    bursts of requests (HTTP 429). Stops after max_hours in all. Returns how many still have none."""
    start = clock()
    for n in range(1, 1000):
        left = missing(news, tickers)
        if not left:
            say("  news: every watched company has news counts now")
            return 0
        say(f"  news: round {n}, {len(left)} compan{'y' if len(left) == 1 else 'ies'} without counts")
        remaining = max_hours * 60 - (clock() - start) / 60
        refresh(news, left, budget_minutes=max(1, min(60, remaining)), say=say, save=save)
        left = missing(news, tickers)
        if not left:
            continue   # the next pass says so and stops
        if (clock() - start) / 60 + pause_minutes >= max_hours * 60:
            say(f"  news: {max_hours} hours used; {len(left)} still without counts. Try again later.")
            return len(left)
        say(f"  news: waiting {pause_minutes} minutes before the next round (GDELT limits bursts of requests)")
        sleep(pause_minutes * 60)
    return len(missing(news, tickers))


def refresh(news, tickers, budget_minutes=15, say=print, save=None):
    """Update stale companies (oldest first) until the time budget runs out; the rest wait for the next run.
    news is the saved dict (ticker -> result) and is changed in place. Never raises.
    save: called after each company, so stopping halfway (or a crash) keeps what was already fetched.
    It prints one line per company, so a slow run (GDELT often asks to wait) still shows it's working."""
    now = datetime.now(timezone.utc)
    stale = [t for t in tickers if t in TERMS and (
        not news.get(t, {}).get("fetched") or
        now - datetime.fromisoformat(news[t]["fetched"]) > timedelta(hours=REFRESH_HOURS))]
    # never-tried companies first, then the ones tried longest ago. Sorting by the last try (not the last success)
    # sends a company that just failed to the back, so one search that keeps failing can't block the others.
    last_try = lambda t: max(news.get(t, {}).get("fetched", ""), news.get(t, {}).get("tried", ""))
    stale.sort(key=last_try)
    start, done, failed = time.time(), 0, 0
    if stale:
        say(f"  news: {len(stale)} compan{'y' if len(stale) == 1 else 'ies'} to update, one request every {WAIT}s")
    else:
        say(f"  news: every company was updated in the last {REFRESH_HOURS} hours; nothing to do")
    for i, t in enumerate(stale):
        if time.time() - start > budget_minutes * 60:
            say(f"  news: time budget used; {len(stale) - i} companies wait for the next run")
            break
        if i:
            time.sleep(WAIT)
        try:
            raw = fetch(t, say)
            arts = clean(raw, TERMS[t][1])
            capped = len(raw) >= 250
            news[t] = {"status": "ok", "fetched": now.isoformat(), "query": query(t), "articles": arts,
                       "daily": daily_counts(arts, capped, date.today()), "capped": capped, "raw_count": len(raw)}
            done += 1
            say(f"  [{i + 1}/{len(stale)}] {t}: {len(arts)} article{'s' if len(arts) != 1 else ''}")
        except Exception as e:   # one company failing never stops the rest; old results (if any) are kept
            failed += 1
            old = news.get(t, {})
            news[t] = {**old, "status": old.get("status", "not fetched"), "error": str(e)[:200],
                       "tried": now.isoformat()}
            say(f"  [{i + 1}/{len(stale)}] {t}: not fetched ({str(e)[:120]})")
            # refused after every backoff, or the connection dropped: GDELT is turning requests away for now
            if isinstance(e, (Refused, requests.ConnectionError)):
                say("  news: GDELT is refusing requests right now; stopping news for this run. "
                    "This is GDELT's limit, not a bug: try again in an hour or so.")
                break
        finally:
            if save:
                try:
                    save()
                except Exception as se:   # saving is a convenience here; the caller saves again at the end
                    say(f"  couldn't save news so far: {se}")
    return done, failed
