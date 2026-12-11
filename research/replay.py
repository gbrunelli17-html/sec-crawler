"""
research/replay.py: run the insider and accounting rules on the past, point in time (decision 6 of
docs/quant-plan.md; the rules are frozen in docs/event-study-rules.md).

Each past day sees only what was public that day:
  - insider rules: for every day a company had a Form 4 or 144 filed, its filings with a filing date up to that day;
  - accounting rules: for every 10-Q/10-K filing date since START, its XBRL facts with a `filed` date up to that day.
A finding counts once, on the first day it would have appeared. The rule code is the app's own (findings/), unchanged.

Run from the project folder:
    python3 research/replay.py               # insider rules only (saved data, no internet)
    python3 research/replay.py --accounting  # + accounting: downloads each company's XBRL facts through
                                             #   sec_crawler.get(), holding the crawler lock like a check does
Writes data/replay_findings.json (git-ignored). Nothing in the daily check uses it.
"""
import argparse
import fcntl
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler   # noqa: E402  (after the path line above)
import timing   # noqa: E402
from findings import accounting, rules   # noqa: E402
from sources import xbrl_series   # noqa: E402
from sources.insider_history import with_history   # noqa: E402

OUT = sec_crawler.DATA / "replay_findings.json"
START = "2021-06-01"          # accounting reports from here (prices start Dec 2021, so earlier ones can't be measured)
INSIDER_FORMS = ("4", "144")
REPORT_FORMS = ("10-Q", "10-K")


def key(f):
    """The same finding = same rule, company and source filings (findings/log.py's idea)."""
    return (f["rule"], f["ticker"], tuple(sorted(f.get("docs") or [])) or f.get("link", ""))


def keep_first(found, seen, out, tag, by_acc):
    """Add each finding not seen before, stamped as replayed with its public_at."""
    for f in found:
        k = key(f)
        if k in seen:
            continue
        seen.add(k)
        docs = [by_acc[a] for a in f.get("docs") or [] if a in by_acc]
        when = timing.public_at(docs) if docs else timing.end_of_day(str(f["date"]))
        f["public_at"] = when.isoformat() if when else None
        f["source"] = tag
        f["date"] = str(f["date"])
        f.pop("chart", None)   # the charts are for the page; the study needs the sentence, numbers and dates
        out.append(f)


def replay_insiders(filings, sector_of, say=print):
    """[finding, ...]: every insider finding as it would have first appeared, from saved filings and data sets."""
    by_ticker = {}
    for f in filings:
        if f["ticker"] in sector_of:
            by_ticker.setdefault(f["ticker"], []).append(f)
    by_acc = {f["accession"]: f for f in filings}
    out, seen = [], set()
    for t in sorted(by_ticker):
        mine = sorted(by_ticker[t], key=lambda f: f["date"])
        days = sorted({f["date"] for f in mine if f["form"] in INSIDER_FORMS})
        for d in days:
            visible = [f for f in mine if f["date"] <= d]   # only what had been filed by that day
            today = date.fromisoformat(d)
            for rule in (rules.large_sales, rules.first_buys, rules.insider_clusters, rules.planned_sales):
                try:
                    keep_first(rule(visible, sector_of, today=today), seen, out, "replayed", by_acc)
                except Exception as ex:   # one broken day never stops the replay
                    say(f"  {t} {d} {rule.__name__}: {ex}")
    return out


def as_of(gaap, day):
    """The company's XBRL facts with a `filed` date up to `day`: what anyone could have read that day."""
    cut = {}
    for tag, body in gaap.items():
        units = {u: [r for r in rows if r.get("filed", "9999") <= day] for u, rows in body.get("units", {}).items()}
        cut[tag] = {"units": units}
    return {"facts": {"us-gaap": cut}}


def wanted_tags():
    return {c for _, tags, _, _ in xbrl_series.SERIES for c in tags} | set(xbrl_series.IMPAIRMENT_TAGS)


def replay_accounting(ticker, facts, sector_of, link_of=None):
    """Every accounting finding for one company, report by report, from its facts as filed by each report's date."""
    gaap = {k: v for k, v in (facts.get("facts", {}).get("us-gaap", {})).items() if k in wanted_tags()}
    reports = {}
    for body in gaap.values():
        for rows in body.get("units", {}).values():
            for r in rows:
                if r.get("form") in REPORT_FORMS and r.get("filed", "") >= START:
                    reports.setdefault(r["filed"], r["accn"])
    out, seen = [], set()
    for day in sorted(reports):
        acc = reports[day]
        h = {**xbrl_series.build(as_of(gaap, day), acc), "filed": day, "accession": acc,
             "link": (link_of or {}).get(acc) or f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={facts.get('cik', '')}"}
        try:
            found = accounting.accounting_findings({ticker: {"history": h}}, sector_of)
        except Exception as ex:   # one report the checks can't read is skipped, not the whole company
            print(f"  {ticker} report filed {day}: skipped ({str(ex)[:80]})")
            continue
        keep_first(found, seen, out, "replayed", {acc: {"date": day, "accession": acc}})
    return out


def main():
    ap = argparse.ArgumentParser(description="Replay the insider (and accounting) rules on past data, point in time.")
    ap.add_argument("--accounting", action="store_true", help="also replay the accounting rules (downloads XBRL facts)")
    args = ap.parse_args()
    saved = sec_crawler.load_cache(sec_crawler.DATA_FILE)
    companies = saved.get("companies", {})
    sector_of = {t: sec_crawler.SECTOR_OF.get(t, "Other") for t in sec_crawler.SECTOR_OF}
    history = sec_crawler.load_cache(sec_crawler.INSIDER_HISTORY_FILE)
    filings = with_history(saved.get("filings", []), history)
    found = replay_insiders(filings, sector_of)
    print(f"Insider rules: {len(found)} findings replayed")
    if args.accounting:
        with open(sec_crawler.LOCK_FILE, "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                sys.exit("A check is running; try again when it's done (the SEC allows 10 requests a second in all).")
            link_of = {f["accession"]: f["link"] for f in saved.get("filings", [])}
            n = 0
            for t in sorted(sector_of):
                cik = (companies.get(t) or {}).get("cik")
                if not cik:
                    print(f"  {t}: no CIK saved, skipped")
                    continue
                try:
                    facts = sec_crawler.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
                    got = replay_accounting(t, facts, sector_of, link_of)
                except Exception as ex:   # one company failing never stops the others
                    print(f"  {t}: couldn't replay the accounting checks: {str(ex)[:120]}")
                    continue
                found += got
                n += len(got)
            print(f"Accounting rules: {n} findings replayed")
    OUT.write_text(json.dumps({"made": date.today().isoformat(), "accounting": args.accounting, "findings": found}))
    print(f"Wrote {OUT.relative_to(sec_crawler.DATA.parent)}")


if __name__ == "__main__":
    main()
