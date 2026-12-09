"""
sources/holdings_13f.py: which big investment funds hold each watched company, from the SEC's "Form 13F Data Sets".

Funds that manage over $100 million file a Form 13F every quarter listing what they held at the quarter's end. The
SEC publishes them all, as filed, in one zip per three months (https://www.sec.gov/data-research/sec-markets-data/
form-13f-data-sets; the columns are in the readme there). This reads the newest two, keeps only the rows about the
watched companies, and saves a small summary in data/holdings_13f.json.

Checked against the docs and a real file (01jun2026-31aug2026, 100 MB zipped, 397 MB of INFOTABLE rows):
  - tab-separated; dates like 30-JUN-2026; VALUE is whole dollars since January 3, 2023 (thousands before).
  - a file holds mostly one quarter's reports (8,857 of 9,501 were for June 30), plus some late ones.
  - companies are named by CUSIP, not ticker. Each company's CUSIP is read from Schedule 13G/13D filings ABOUT it
    (issuer CIK = the company's), never from ones it filed about others. CUSIPs are sometimes written in lower case.
  - rows are "as filed" and not checked by the SEC. A real example: one filer listed 6.4 billion Apple shares worth
    $22 million. So a filer is left out when its value per share is more than 2x away from the middle of everyone's,
    and the number left out is shown.

The SEC's Official List of Section 13(f) Securities (a text file each quarter, fixed columns: CUSIP 0-9, issuer 10-40,
class 40-67, "*A*" added / "*D*" deleted this quarter at 67-70) fills two gaps, matching on the company's SEC name:
  - a company with no usable CUSIP in its own 13G/13Ds (Berkshire's give 0000000000): its row in the list, picked by
    share class (BRK-B -> "CL B"), used only when exactly one row fits.
  - a predecessor: a CUSIP the list marks deleted, under the same name (Exxon Mobil Corp's 30231G102 when ExxonMobil
    Holdings Corp's 30233Q108 replaced it). Shown beside the company's own numbers, never added to them: the list
    doesn't say how old shares turned into new ones.

What's counted: original quarterly reports (13F-HR) only, not amendments; shares (SH) only, not options (put/call)
or bonds (PRN). Every download goes through sec_crawler.get().
"""

import csv
import io
import re
import statistics
import zipfile
from datetime import datetime

INDEX_URL = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
LIST_URL = "https://www.sec.gov/rules-regulations/staff-guidance/official-list-section-13f-securities"
LIST_RE = re.compile(r'href="(/files/investment/13flist(\d{4})q([1-4])(?:-txt)?\.txt)"')
NAME_WORDS = {"INC", "CORP", "CORPORATION", "CO", "COMPANY", "DEL", "NEW", "HOLDINGS", "HLDGS", "THE", "LTD", "PLC", "GROUP"}
LINK_RE = re.compile(r'href="(/files/[^"]*?/([^"/]+)_form13f\.zip)"')
TOP = 10          # holders kept per company
BAND = 2          # a filer's value per share must be within this factor of the middle of everyone's

csv.field_size_limit(10_000_000)


def windows(html):
    """The data sets linked from the SEC's page, newest first: [(name, url)]. Names look like 01jun2026-31aug2026
    (since 2024) or 2023q4 (before). Sorted by their end date, not by page order."""
    def end(name):
        m = re.fullmatch(r"\d{2}[a-z]{3}\d{4}-(\d{2}[a-z]{3}\d{4})", name)
        if m:
            return datetime.strptime(m.group(1), "%d%b%Y")
        y, q = re.fullmatch(r"(\d{4})q([1-4])", name).groups()
        return datetime(int(y), int(q) * 3, 28)
    found = {name: "https://www.sec.gov" + path for path, name in LINK_RE.findall(html)}
    return sorted(found.items(), key=lambda kv: end(kv[0]), reverse=True)


def iso(day):
    """'30-JUN-2026' -> '2026-06-30'."""
    return datetime.strptime(day.strip(), "%d-%b-%Y").date().isoformat()


def _rows(z, name):
    with z.open(name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace"), delimiter="\t",
                                  quoting=csv.QUOTE_NONE)


def name_key(name):
    """'BERKSHIRE HATHAWAY INC DEL' and 'Berkshire Hathaway Inc' -> 'BERKSHIREHATHAWAY': company names without
    punctuation, spaces or words like Inc / Corp / Holdings, so the SEC's two spellings of one company line up."""
    words = re.sub(r"[^A-Z0-9 ]", " ", name.upper()).split()
    return "".join(w for w in words if w not in NAME_WORDS)


def official_list(text):
    """The official 13(f) list text -> [{"cusip", "issuer", "class", "status"}]; status is "A", "D" or ""."""
    out = []
    for line in text.splitlines():
        if len(line) < 70 or not re.fullmatch(r"[0-9A-Z]{9}", line[:9]):
            continue
        out.append({"cusip": line[:9], "issuer": line[10:40].strip(), "class": line[40:67].strip(),
                    "status": line[67:70].strip("* ")})
    return out


def from_list(rows, ticker, company_name):
    """(cusip or None, [predecessor cusips]) for one company, from the official list rows."""
    key = name_key(company_name)
    mine = [r for r in rows if name_key(r["issuer"]) == key and not re.search(r"\b(CALL|PUT)\b|^\*W|WT|WARRANT|NOTE|PFD|PREF", r["class"])]
    suffix = ticker.split("-")[1] if "-" in ticker else None   # BRK-B -> B
    if suffix:
        fits = [r for r in mine if re.search(rf"\bCL {suffix}\b", r["class"]) and r["status"] != "D"]
    else:
        fits = [r for r in mine if re.match(r"COM\b|COMMON", r["class"]) and r["status"] != "D"]
    cusip = fits[0]["cusip"] if len(fits) == 1 else None
    return cusip, [r["cusip"] for r in mine if r["status"] == "D"]


def cusip_from_13g(xml, company_cik):
    """The issuer's CUSIP from a Schedule 13G/13D's XML, but only if the filing is about this company."""
    issuer = (re.findall(r"<issuerCik>0*([^<]*)<", xml) or [""])[0].strip()
    cusip = (re.findall(r"<issuerCusipNumber>([^<]*)<", xml) or [""])[0].strip().upper()
    return cusip if issuer == str(company_cik).lstrip("0") and re.fullmatch(r"[0-9A-Z]{9}", cusip) else None


def parse_window(data, cusips):
    """One data set (zip bytes) -> (period, {cusip: {filer_cik: {"name", "shares", "value"}}}) for the quarter most of
    its reports are about. cusips: the set to keep."""
    z = zipfile.ZipFile(io.BytesIO(data))
    subs = {r["ACCESSION_NUMBER"]: r for r in _rows(z, "SUBMISSION.tsv") if r["SUBMISSIONTYPE"] == "13F-HR"}
    periods = {}
    for r in subs.values():
        periods[r["PERIODOFREPORT"]] = periods.get(r["PERIODOFREPORT"], 0) + 1
    main = max(periods, key=periods.get)
    keep = {a: r["CIK"].lstrip("0") for a, r in subs.items() if r["PERIODOFREPORT"] == main}
    names = {r["ACCESSION_NUMBER"]: r["FILINGMANAGER_NAME"].strip() for r in _rows(z, "COVERPAGE.tsv")
             if r["ACCESSION_NUMBER"] in keep}
    out = {}
    for r in _rows(z, "INFOTABLE.tsv"):
        cusip = r["CUSIP"].strip().upper()
        if cusip not in cusips or r["ACCESSION_NUMBER"] not in keep or r["PUTCALL"].strip() or r["SSHPRNAMTTYPE"].strip() != "SH":
            continue
        try:
            shares, value = int(r["SSHPRNAMT"]), int(r["VALUE"])
        except ValueError:
            continue
        cik = keep[r["ACCESSION_NUMBER"]]
        h = out.setdefault(cusip, {}).setdefault(cik, {"name": names.get(r["ACCESSION_NUMBER"], ""), "shares": 0, "value": 0})
        h["shares"] += shares   # one fund can list the same company on several rows (different managers or accounts)
        h["value"] += value
    return iso(main), out


def plausible(holders):
    """(kept, left_out): drops filers whose value per share is more than BAND times off the middle of everyone's."""
    per = [h["value"] / h["shares"] for h in holders.values() if h["shares"] > 0 and h["value"] > 0]
    if len(per) < 5:
        return holders, 0
    mid = statistics.median(per)
    kept = {k: h for k, h in holders.items() if h["shares"] > 0 and h["value"] > 0 and mid / BAND <= h["value"] / h["shares"] <= mid * BAND}
    return kept, len(holders) - len(kept)


def summarize(ticker_cusips, now, before, predecessors=None):
    """now/before: (period, {cusip: holders}). -> {ticker: summary}. For each quarter, the company's CUSIP that most
    filers used (a company that reorganized can have two; they're never added together)."""
    out = {}
    for t, cusips in ticker_cusips.items():
        pick = lambda d: max(cusips, key=lambda c: len(d.get(c, {})), default=None)
        c_now, c_before = pick(now[1]), pick(before[1])
        held_now, left_now = plausible(now[1].get(c_now, {}))
        held_before, left_before = plausible(before[1].get(c_before, {}))
        if not held_now:
            continue
        top = sorted(held_now.items(), key=lambda kv: -kv[1]["shares"])[:TOP]
        out[t] = {"cusip": c_now, "period": now[0], "before": before[0],
                  "filers": len(held_now), "shares": sum(h["shares"] for h in held_now.values()), "left_out": left_now,
                  "filers_before": len(held_before), "shares_before": sum(h["shares"] for h in held_before.values()),
                  "left_out_before": left_before,
                  "top": [{"cik": k, "name": h["name"], "shares": h["shares"], "value": h["value"],
                           "shares_before": held_before[k]["shares"] if k in held_before else None} for k, h in top]}
        # an old CUSIP of the same company (see the top of this file): its own numbers, kept apart
        for old in (predecessors or {}).get(t, []):
            was_now, was_before = plausible(now[1].get(old, {}))[0], plausible(before[1].get(old, {}))[0]
            if was_now or was_before:
                out[t].setdefault("predecessors", []).append({
                    "cusip": old, "filers": len(was_now), "shares": sum(h["shares"] for h in was_now.values()),
                    "filers_before": len(was_before), "shares_before": sum(h["shares"] for h in was_before.values())})
    return out


def refresh(store, get, companies, filings, log=print):
    """Update store (the saved dict) if the SEC has published a newer data set. companies: {ticker: {"cik"}};
    filings: the saved filings (their 13G/13Ds give the CUSIPs). Returns how many companies were summarized (0: no change)."""
    # 1. CUSIPs, from each company's own 13G/13Ds; each filing is read once
    known = store.setdefault("cusips", {})
    for t, c in companies.items():
        k = known.setdefault(t, {"cusips": [], "read": []})
        for f in sorted((f for f in filings if f["ticker"] == t and f["form"].startswith(("13G", "13D"))),
                        key=lambda f: f["date"], reverse=True):
            if f["accession"] in k["read"]:
                continue
            k["read"].append(f["accession"])
            try:
                cusip = cusip_from_13g(get(re.sub(r"/xsl[^/]+/", "/", f["link"])).text, c["cik"])
            except Exception as e:   # an older filing may not be XML; that's fine
                log(f"  13F: couldn't read {t}'s {f['form']} ({str(e)[:80]})")
                continue
            if cusip and cusip not in k["cusips"]:
                k["cusips"].append(cusip)
    # 1b. the SEC's official 13(f) list, once a quarter: a CUSIP for companies still without one, and predecessors
    links = sorted(LIST_RE.findall(get(LIST_URL).text), key=lambda m: (m[1], m[2]), reverse=True)
    if links and store.get("list_quarter") != f"{links[0][1]}q{links[0][2]}":
        rows = official_list(get("https://www.sec.gov" + links[0][0]).text)
        store["from_list"] = {}
        for t, c in companies.items():
            cusip, before = from_list(rows, t, c.get("name", ""))
            store["from_list"][t] = {"cusip": cusip, "predecessors": [b for b in before if b not in known.get(t, {}).get("cusips", [])]}
        store["list_quarter"] = f"{links[0][1]}q{links[0][2]}"
    listed = store.get("from_list", {})
    ticker_cusips = {t: k["cusips"] or ([listed[t]["cusip"]] if listed.get(t, {}).get("cusip") else [])
                     for t, k in known.items() if t in companies}
    ticker_cusips = {t: cs for t, cs in ticker_cusips.items() if cs}
    predecessors = {t: v["predecessors"] for t, v in listed.items() if t in ticker_cusips and v["predecessors"]}
    # 2. the newest two data sets, only when there's a new one (each is about 100 MB)
    wanted = windows(get(INDEX_URL).text)[:2]
    names = [n for n, _ in wanted]
    every = sorted({c for cs in [*ticker_cusips.values(), *predecessors.values()] for c in cs})
    if store.get("windows") == names and store.get("cusip_list") == every and store.get("companies"):
        return 0
    log(f"  13F: reading {names[0]} and {names[1]} (about 100 MB each)...")
    parsed = [parse_window(get(url).content, set(every)) for _, url in wanted]
    store.update({"windows": names, "cusip_list": every, "companies": summarize(ticker_cusips, parsed[0], parsed[1], predecessors),
                  "missing": sorted(t for t in companies if t not in ticker_cusips)})
    return len(store["companies"])


# ---------------- the finding ----------------
# Only the NUMBER of funds reporting a company is used. Checked on real data (June vs March 2026): single holders
# jump around for paperwork reasons (Invesco rose 200-340% at a dozen companies at once; nearly every top ten had
# "new" funds that are big fund families filing under another SEC number), so a rule on them would flag filing
# habits, not decisions. Across the 61 companies the count of funds moved 3.7% in the middle and 11% at the 90th.
COUNT_CHANGE = (15, 25, 40)   # % change in the number of funds: low, medium, high
DATA_PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"


def findings(store, sector_of, make):
    """The number of funds reporting a company changed COUNT_CHANGE[0]%+ from the quarter before."""
    found = []
    for t, c in (store.get("companies") or {}).items():
        if t not in sector_of or not c["filers_before"]:
            continue
        change = round((c["filers"] / c["filers_before"] - 1) * 100, 1)   # rounded, so 15.0% isn't 14.999...%
        lv = next((name for name, cut in zip(("high", "medium", "low"), reversed(COUNT_CHANGE)) if abs(change) >= cut), None)
        if not lv:
            continue
        way = "more" if change > 0 else "fewer"
        found.append(make(
            "fund_count", f"the number of funds reporting the company changed {COUNT_CHANGE[0]}%+ in a quarter",
            t, sector_of, c["period"],
            f"{c['filers']:,} funds reported holding {t} on {c['period']}, {abs(change):.0f}% {way} than the "
            f"{c['filers_before']:,} on {c['before']} (SEC Form 13F reports).",
            [["Funds, this quarter", f"{c['filers']:,}"], ["Funds, quarter before", f"{c['filers_before']:,}"],
             ["Change", f"{change:+.1f}%"], ["Shares they reported", f"{c['shares']:,}"],
             ["Shares, quarter before", f"{c['shares_before']:,}"]],
            DATA_PAGE, lv,
            f"{lv}: {abs(change):.0f}% change in the number of funds ({COUNT_CHANGE[2]}%+ = high, "
            f"{COUNT_CHANGE[1]}%+ = medium, {COUNT_CHANGE[0]}%+ = low)",
            {"type": "funds", "before": c["filers_before"], "now": c["filers"], "before_day": c["before"], "day": c["period"]},
            "Form 13F reports as filed, original reports only; funds file up to 45 days after the quarter ends, so this "
            "describes the quarter's last day, not today. It counts funds, not why they bought or sold."))
    return found
