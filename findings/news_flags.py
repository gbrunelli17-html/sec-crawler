"""
findings/news_flags.py: the news finder (Stage 3 of docs/quant-plan.md).

Sources, titles and links only, never article text:
  - GDELT company searches (data/news.json, sources/news.py): titles, outlet domain, day;
  - the headline store (data/headlines.json, sources/headlines.py): GDELT topic searches, and Finnhub company news on
    the private page only (Finnhub is personal use: `private=False` leaves it out);
  - the company's own 8-Ks (data/filings.json).

stories() puts every headline about one company into stories: headlines within STORY_HOURS of each other whose
titles share at least headlines.DUP_SIMILAR of their words (counted against the shorter title) are one story, with
every outlet listed. The same word-overlap rule the headline store uses, so a story is a story everywhere.

Two rules make findings, in the usual format (ticker, date, sentence, numbers, link, strength and why):
  - 8k_no_coverage: an 8-K with no story about the company from 1 day before to 2 days after it was filed. Only
    when the coverage of those days is KNOWN: GDELT's answer for the company wasn't cut off by its 250-article cap
    and covers all four days. Otherwise nothing is said (unknown is never "no news").
  - coverage_no_8k: a high news spike (sources/news.py's spike rule, 10x normal or more) with no 8-K filed from 5
    days before the spike's days to 5 days after.
"Near insider trades or filings" is a label on each story (near_filings), not a finding: GDELT has stories about
these large companies almost every day, so as a finding it would fire for nearly every filing and say nothing.
No sentiment scores.
"""
from datetime import date, datetime, timedelta, timezone

from sources import headlines as hl
from sources import news as news_source

STORY_HOURS = 24
NEAR_DAYS = 2            # a story within this many days of a filing gets the filing as a label
AROUND_8K = (1, 2)       # days before and after an 8-K that are searched for a story
SPIKE_8K_DAYS = 5        # days either side of a spike searched for an 8-K
HIGH_SPIKE = news_source.SPIKE[2]


def _day(iso):
    return iso[:10]


def headlines_for(ticker, news, store, private):
    """Every headline about one company, oldest first: {title, outlet, link, when (ISO), feed}."""
    out = []
    for a in ((news or {}).get(ticker) or {}).get("articles", []):
        out.append({"title": a["title"], "outlet": a.get("domain", ""), "link": a["url"], "when": a["date"], "feed": "gdelt"})
    for i in (store or {}).get("items", {}).values():
        if ticker not in i.get("tickers", []) or (i.get("feed") == "finnhub" and not private):
            continue
        out.append({"title": i["title"], "outlet": i.get("source", ""), "link": i["link"], "when": i["published"], "feed": i.get("feed", "")})
        for c in i.get("also", []):   # copies the store already merged keep their outlet
            if hl.is_finnhub(c) and not private:   # a Finnhub copy of a GDELT or Fed story: private page only
                continue
            out.append({"title": i["title"], "outlet": c.get("source", ""), "link": c["link"], "when": c.get("published", i["published"]),
                        "feed": "finnhub" if hl.is_finnhub(c) else i.get("feed", "")})
    return sorted(out, key=lambda h: h["when"])


def _time(iso):
    t = datetime.fromisoformat(iso.replace("Z", "+00:00")) if "T" in iso else datetime.fromisoformat(iso + "T12:00:00+00:00")
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def stories(ticker, news, store, private=False):
    """[{title, first, last, outlets: [...], links: [...], feeds: [...]}, ...] newest first (see the rule at the top)."""
    out = []
    for h in headlines_for(ticker, news, store, private):
        w, t = hl.words(h["title"]), _time(h["when"])
        twin = next((s for s in out if abs(t - s["_t"]) <= timedelta(hours=STORY_HOURS) and hl.similar(w, s["_w"]) >= hl.DUP_SIMILAR), None)
        if twin:
            if h["link"] not in twin["links"]:
                twin["links"].append(h["link"])
                if h["outlet"] and h["outlet"] not in twin["outlets"]:
                    twin["outlets"].append(h["outlet"])
            twin["last"] = max(twin["last"], h["when"])
            twin["feeds"] = sorted(set(twin["feeds"]) | {h["feed"]})
        else:
            out.append({"title": h["title"], "first": h["when"], "last": h["when"], "outlets": [h["outlet"]] if h["outlet"] else [],
                        "links": [h["link"]], "feeds": [h["feed"]], "_w": w, "_t": t})
    for s in out:
        del s["_w"], s["_t"]
    return sorted(out, key=lambda s: s["first"], reverse=True)


def near_filings(story, filings, ticker):
    """Labels for a story: the company's Form 4 trades and 10-Q/10-K/8-K filings within NEAR_DAYS days of it."""
    d = date.fromisoformat(_day(story["first"]))
    out = []
    for f in filings:
        if f["ticker"] != ticker or f["form"] not in ("4", "10-Q", "10-K", "8-K"):
            continue
        when = f["date"] if f["form"] != "4" else max([t["date"] for t in (f.get("insider") or {}).get("txs", [])] or [f["date"]])
        if abs((date.fromisoformat(when[:10]) - d).days) <= NEAR_DAYS:
            out.append({"form": f["form"], "date": when[:10], "link": f.get("link", "")})
    return out


def coverage_known(n, days):
    """True when GDELT's saved answer for the company covers every one of these days completely."""
    return bool(n) and n.get("status") == "ok" and all(d in (n.get("daily") or {}) for d in days)


def eight_k_without_coverage(filings, news, store, sector_of, make, today=None, private=False, flagged_items=None):
    found, today = [], today or date.today()
    for f in filings:
        t = f["ticker"]
        if t not in sector_of or f["form"] != "8-K" or f.get("amend"):
            continue
        d = date.fromisoformat(f["date"])
        days = [(d + timedelta(days=k)).isoformat() for k in range(-AROUND_8K[0], AROUND_8K[1] + 1)]
        if d + timedelta(days=AROUND_8K[1]) >= today or not coverage_known((news or {}).get(t), days):
            continue   # the days after aren't over, or coverage isn't known: say nothing
        near = [s for s in stories(t, news, store, private) if days[0] <= _day(s["first"]) <= days[-1]]
        if near:
            continue
        items = [x.strip() for x in (f.get("items") or "").split(",") if x.strip()]
        flagged = [x for x in items if x in (flagged_items or {})]
        level = "medium" if flagged else "low"
        found.append(make(
            "8k_no_coverage", f"an 8-K with no news story about the company from {AROUND_8K[0]} day before to {AROUND_8K[1]} after it",
            t, sector_of, f["date"],
            f"{t} filed an 8-K on {f['date']} (items {', '.join(items) or 'not listed'}) and no news story about {t} was "
            f"saved from {days[0]} to {days[-1]}.",
            [["8-K items", ", ".join(items) or "not listed"], ["Days searched", f"{days[0]} to {days[-1]}"],
             ["Stories found", "0"], ["News source", "GDELT company search" + (" + Finnhub" if private else "")]],
            f.get("link", ""), level,
            f"{level}: " + (f"the 8-K has items worth a closer look ({', '.join(flagged)})" if flagged else "the 8-K's items are routine"),
            {"type": "none"}, "GDELT's coverage of those days was complete (its 250-article cap wasn't hit). Not finding a story in "
                  "these sources doesn't mean none was written.", docs=[f["accession"]]))
    return found


def spike_without_8k(filings, news, sector_of, make, today=None):
    found, today = [], today or date.today()
    for t, n in (news or {}).items():
        if t not in sector_of or n.get("status") != "ok":
            continue
        s = news_source.spike(n.get("daily") or {})
        if not s or s["times"] < HIGH_SPIKE or s["recent_total"] < news_source.SPIKE_MIN_ARTICLES:
            continue
        lo = (date.fromisoformat(s["recent_days"][0]) - timedelta(days=SPIKE_8K_DAYS)).isoformat()
        hi = (date.fromisoformat(s["recent_days"][-1]) + timedelta(days=SPIKE_8K_DAYS)).isoformat()
        if any(f["ticker"] == t and f["form"] == "8-K" and lo <= f["date"] <= hi for f in filings):
            continue
        found.append(make(
            "coverage_no_8k", f"news about the company at {HIGH_SPIKE}x+ its normal daily count, with no 8-K within {SPIKE_8K_DAYS} days",
            t, sector_of, s["recent_days"][-1],
            f"News about {t} ran at {s['times']:.0f}x its normal daily count over {s['recent_days'][0]} to "
            f"{s['recent_days'][-1]} ({s['recent_total']} articles), and {t} filed no 8-K from {lo} to {hi}.",
            [["Recent daily average", str(s["recent_avg"])], ["Normal daily average", str(s["normal_avg"])],
             ["Times normal", f"{s['times']:.1f}x"], ["8-Ks searched", f"{lo} to {min(hi, today.isoformat())}"]],
            f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=8-K&company={t}", "medium",
            f"medium: a {HIGH_SPIKE}x+ spike in news counts with no filing from the company around it",
            {"type": "none"}, "News counts from GDELT's company search. Days after today aren't over yet, so an 8-K may still come."))
    return found
