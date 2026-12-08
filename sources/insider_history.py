"""
sources/insider_history.py: older insider trades, from the SEC's "Insider Transactions Data Sets".

The daily check saves only the latest Form 4s of each company (KEEP_PER_COMPANY), so "is this sale unusually big?"
used to compare with a few months of sales. The SEC publishes every Form 3, 4 and 5 as one zip file per quarter
(https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets; the columns are explained in
the readme inside each zip). This file reads the latest HISTORY_QUARTERS of them, once each, and keeps only Form 4s
(and 4/As) about the watched companies, in data/insider_history.json.

What it is used for: history. The insider rules compare a recent trade with these earlier ones, but a trade from the
history is never a finding by itself (the rules only report trades from the last INSIDER_RECENT days).
The saved file is never mixed into filings.json: with_history() makes copies for the rules.

Checked against a real file (2026q3, filed Oct 3 2026): tab-separated, dates like 28-SEP-2026, AFF10B5ONE is 1, 0
or empty, a submission can list several reporting owners. Every download goes through sec_crawler.get().
"""

import copy
import csv
import io
import re
import zipfile
from datetime import datetime

INDEX_URL = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
HISTORY_QUARTERS = 12   # three years of quarters
LINK_RE = re.compile(r'href="(/files/[^"]*?/(\d{4})q([1-4])_form345\.zip)"')

csv.field_size_limit(10_000_000)   # some REMARKS cells are long


def quarter_links(html):
    """Every quarter's zip linked from the SEC's page, newest first: [("2026q3", full url), ...].
    The links are read from the page because the SEC moved the newer files to a different folder."""
    found = {f"{y}q{q}": "https://www.sec.gov" + path for path, y, q in LINK_RE.findall(html)}
    return sorted(found.items(), reverse=True)


def quarter_end(q):
    """'2026q3' -> '2026-09-30': the last filing day a quarter's file can hold."""
    year, n = int(q[:4]), int(q[-1])
    return {1: f"{year}-03-31", 2: f"{year}-06-30", 3: f"{year}-09-30", 4: f"{year}-12-31"}[n]


def _iso(day):
    """28-SEP-2026 -> 2026-09-28 ('' stays '')."""
    return datetime.strptime(day, "%d-%b-%Y").date().isoformat() if day else ""


def _rows(z, name):
    with z.open(name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace"), delimiter="\t",
                                  quoting=csv.QUOTE_NONE)


def _number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def parse_quarter(data, watched, quarter):
    """One quarter's zip (bytes) -> {accession: record}, only Form 4 / 4/A about a watched company.
    watched: {issuer CIK without leading zeros: ticker}. A record has the same shape as a saved Form 4."""
    import sec_crawler   # imported here because sec_crawler imports this file
    z = zipfile.ZipFile(io.BytesIO(data))
    recs = {}
    for r in _rows(z, "SUBMISSION.tsv"):
        ticker = watched.get(r["ISSUERCIK"].lstrip("0"))
        if not ticker or r["DOCUMENT_TYPE"] not in ("4", "4/A"):
            continue
        acc, cik = r["ACCESSION_NUMBER"], r["ISSUERCIK"]
        plan = {"1": True, "0": False}.get(r.get("AFF10B5ONE", "").strip())   # empty: the form has no checkbox
        rec = {"ticker": ticker, "cik": cik, "form": "4", "date": _iso(r["FILING_DATE"]), "period": _iso(r["PERIOD_OF_REPORT"]),
               "accession": acc, "history": True, "quarter": quarter,
               "link": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/",
               "insider": {"owner": None, "role": "", "txs": [], "plan_10b5_1": plan}}
        if r["DOCUMENT_TYPE"] == "4/A":
            rec["amend"] = True
            if r.get("DATE_OF_ORIG_SUB"):
                rec["insider"]["original_date"] = _iso(r["DATE_OF_ORIG_SUB"])
        recs[acc] = rec
    for r in _rows(z, "REPORTINGOWNER.tsv"):
        rec = recs.get(r["ACCESSION_NUMBER"])
        if not rec or rec["insider"]["owner"]:
            continue   # the first reporting owner listed, like read_form4
        ins = rec["insider"]
        ins["owner"] = sec_crawler.nice_name(r["RPTOWNERNAME"] or "Unknown")
        rel = r["RPTOWNER_RELATIONSHIP"].lower()
        ins["role"] = (r["RPTOWNER_TITLE"].strip() or ("Director" if "director" in rel else "")
                       or ("10% owner" if "tenpercentowner" in rel else ""))
    lines = {}
    for r in _rows(z, "NONDERIV_TRANS.tsv"):
        if r["ACCESSION_NUMBER"] in recs:
            lines.setdefault(r["ACCESSION_NUMBER"], []).append(r)
    for acc, rows in lines.items():
        # NONDERIV_TRANS_SK numbers the lines in the order the SEC read them, so they come out as filed
        for r in sorted(rows, key=lambda r: int(r["NONDERIV_TRANS_SK"] or 0)):
            code = r["TRANS_CODE"]
            shares, price = _number(r["TRANS_SHARES"]) or 0.0, _number(r["TRANS_PRICEPERSHARE"]) or 0.0
            label, kind = sec_crawler.TX_CODES.get(code, (f"Code {code}", "other"))
            recs[acc]["insider"]["txs"].append({
                "date": _iso(r["TRANS_DATE"]), "code": code, "label": label, "kind": kind, "shares": shares,
                "price": price, "value": shares * price, "owned_after": _number(r["SHRS_OWND_FOLWNG_TRANS"]),
                "direct": r["DIRECT_INDIRECT_OWNERSHIP"] or None})
    for rec in recs.values():
        rec["insider"]["owner"] = rec["insider"]["owner"] or "Unknown"
    return recs


def refresh(history, get, watched, log=print):
    """Download the latest HISTORY_QUARTERS quarters not saved yet (each once) into `history`.
    Returns how many quarters were added. Quarters older than that window are dropped."""
    wanted = quarter_links(get(INDEX_URL).text)[:HISTORY_QUARTERS]
    if not wanted:
        raise ValueError("no quarterly files found on the SEC's data sets page")
    if history.get("watched") != sorted(watched.values()):
        history.clear()   # a company was added or dropped: its quarters have to be read again
    done = set(history.get("quarters", []))
    filings = history.setdefault("filings", {})
    keep = {q for q, _ in wanted}
    added = 0
    for q, url in wanted:
        if q in done:
            continue
        recs = parse_quarter(get(url).content, watched, q)
        filings.update(recs)
        done.add(q)
        added += 1
        log(f"  insider history: {q}, {len(recs)} Form 4s about watched companies")
    for acc in [a for a, r in filings.items() if r["quarter"] not in keep]:
        del filings[acc]
    history["quarters"] = sorted(done & keep)
    history["through"] = quarter_end(max(history["quarters"]))
    history["watched"] = sorted(watched.values())
    return added


def with_history(filings, history):
    """The saved filings plus the history's Form 4s, for the insider rules. Copies only: neither is changed.
    A filing saved by the daily check wins over the same accession number in the history, and 4/As replace the
    Form 4 they amend (link_amendments, the same as for saved filings), so no trade is counted twice."""
    if not history or not history.get("filings"):
        return filings
    import sec_crawler
    saved = {f["accession"] for f in filings}
    form4s = [copy.deepcopy(f) for f in filings if f["form"] == "4"]
    extra = [copy.deepcopy(r) for a, r in history["filings"].items() if a not in saved]
    by_ticker = {}
    for f in form4s + extra:
        by_ticker.setdefault(f["ticker"], []).append(f)
    for group in by_ticker.values():
        sec_crawler.link_amendments(group)
    return [f for f in filings if f["form"] != "4"] + form4s + extra
