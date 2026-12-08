"""
Crawler: SEC filing watcher + dashboard.

Watches the companies you list and builds dashboard.html, where a little bug crawls down
your filings. For each filing it shows real info pulled from the SEC:
  - 10-Q / 10-K: key numbers (revenue, net income, EPS...) as Before -> Now, with links
  - Form 4: who traded, buy or sale, shares, price, total value
  - 8-K: what it's about, in plain English (earnings, exec change, etc.)
  - Per company: insider buy/sale timeline + estimated next filing deadline
  - Notes: exports a Markdown note per company (and per filing worth a look) to a folder (see NOTES_FOLDER)
Uses the SEC's free EDGAR API. No API key needed.

Setup:
  pip install requests
  Make a file called .env in this folder with your name + email (the SEC requires it):
    SEC_USER_AGENT=Your Name you@example.com
  .env is kept out of git, so your email never lands in the code.

Run:
  python sec_crawler.py            # check once and open the dashboard
  python sec_crawler.py --loop     # keep checking; dashboard refreshes itself
The first run takes a minute or two because it reads every recent filing.
"""

import html
import json
import os
import sys
import time
import webbrowser
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

import envfile    # loads private settings from .env (envfile.py)
import findings   # the rules that spot what stands out (findings.py)
import findings_view   # draws them on the dashboard (findings_view.py)
import dashboard_settings   # the Settings drawer and pop-out windows (dashboard_settings.py)
from sources import sec_text   # reads the words in filings: press releases, risk factors, red flags
from sources import xbrl_series   # quarter-by-quarter history from the XBRL numbers
from sources import news as news_source   # news volume from GDELT
from sources import shorts as short_source   # off-exchange short volume from FINRA
from sources import macro as macro_source   # economy context from FRED

# ---- settings you change ----
# Companies to watch, by sector. Add or remove tickers freely (use "BRK-B" style for share classes).
# Only companies that file 10-Qs/10-Ks with the SEC work here; foreign filers (TSMC, ASML, Toyota) use other forms.
SECTORS = {
    "Big tech":        ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NFLX", "ORCL", "CRM", "ADBE"],
    "Chips & AI":      ["NVDA", "AVGO", "AMD", "INTC", "MU", "QCOM", "PLTR"],
    "Banks":           ["JPM", "BAC", "WFC", "C", "GS", "MS"],
    "Finance":         ["BRK-B", "BLK", "SCHW", "V", "MA", "AXP"],
    "Crypto & trading": ["COIN", "HOOD", "MSTR"],
    "Healthcare":      ["UNH", "LLY", "JNJ", "PFE", "MRK", "ABBV"],
    "Energy":          ["XOM", "CVX", "COP"],
    "Consumer":        ["WMT", "COST", "HD", "MCD", "KO", "PEP", "NKE", "SBUX", "DIS"],
    "Autos":           ["TSLA", "F", "GM"],
    "Industrials & defense": ["CAT", "BA", "GE", "LMT", "RTX", "UPS", "DE"],
    "Telecom":         ["T", "VZ"],
}
TICKERS = [t for group in SECTORS.values() for t in group]
SECTOR_OF = {t: name for name, group in SECTORS.items() for t in group}
FORMS = {"10-K", "10-Q", "8-K", "4"}               # filing types you care about
# The SEC requires a real name + email with every request. It lives in .env (kept out of git) as
#   SEC_USER_AGENT=Your Name you@example.com
USER_AGENT = os.environ.get("SEC_USER_AGENT", "").strip()
CHECK_EVERY_MINUTES = 5
KEEP_PER_COMPANY = 15                               # recent filings to keep per company (lower = faster runs)
# Markdown notes: where they go. Set NOTES_FOLDER in .env to put them somewhere else (like a notes app's folder),
# or to "off" to turn them off. The path lives in .env so your own folders never end up in the code.
NOTES_FOLDER = os.environ.get("NOTES_FOLDER", "").strip() or "notes"
NOTES_DAYS = 120                                    # only make filing notes for filings from the last ~4 months
# -----------------------------

HERE = Path(__file__).parent
DATA_FILE = HERE / "filings.json"
DASHBOARD = HERE / "dashboard.html"
FINDINGS_FILE = HERE / "findings.json"
SHORTS_FILE = HERE / "shorts.json"      # FINRA off-exchange short volume, watched tickers only
MACRO_FILE = HERE / "macro.json"        # FRED economy numbers (only with FRED_API_KEY in .env)
NEWS_FILE = HERE / "news.json"          # GDELT headline counts per company (sources/news.py)
NEWS_BUDGET_MIN = 12                     # most minutes one check spends on news; the rest waits for the next check
HEADERS = {"User-Agent": USER_AGENT}

FORM_NAMES = {"10-K": "Annual report", "10-Q": "Quarterly report", "8-K": "Major event", "4": "Insider trade"}

# 8-K items in plain English. True = worth a closer look.
ITEMS_8K = {
    "1.01": ("Signed a major agreement", False),
    "1.02": ("Ended a major agreement", False),
    "1.03": ("Bankruptcy or receivership", True),
    "1.04": ("Mine safety issue", True),
    "1.05": ("Cybersecurity incident", True),
    "2.01": ("Finished buying or selling a business or assets", False),
    "2.02": ("Earnings results", False),
    "2.03": ("Took on new debt", False),
    "2.04": ("Debt payment forced early", True),
    "2.05": ("Layoffs or restructuring costs", True),
    "2.06": ("Wrote down the value of assets", True),
    "3.01": ("Stock exchange listing problem", True),
    "3.02": ("Sold shares without registering them", False),
    "3.03": ("Shareholder rights changed", False),
    "4.01": ("Changed auditors", True),
    "4.02": ("Past financial statements can't be relied on", True),
    "5.01": ("Change in who controls the company", True),
    "5.02": ("Executive or board member leaving, joining, or pay change", False),
    "5.03": ("Changed bylaws or fiscal year", False),
    "5.04": ("Retirement plan trading paused", False),
    "5.05": ("Changed ethics code", False),
    "5.06": ("No longer a shell company", False),
    "5.07": ("Shareholder vote results", False),
    "5.08": ("Shareholder director nominations", False),
    "6.01": ("Asset-backed securities info", False),
    "7.01": ("Shared info with investors", False),
    "8.01": ("Other news", False),
    "9.01": ("Financial statements and exhibits attached", False),
}
FLAGGED_8K = {code: name for code, (name, flag) in ITEMS_8K.items() if flag}   # the "worth a closer look" ones

# Numbers to pull from 10-Qs and 10-Ks. (label, XBRL concepts to try, unit, kind)
METRICS = [
    ("Revenue", ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"], "USD", "flow"),
    ("Net income", ["NetIncomeLoss"], "USD", "flow"),
    ("Operating income", ["OperatingIncomeLoss"], "USD", "flow"),
    ("Diluted EPS", ["EarningsPerShareDiluted"], "USD/shares", "flow"),
    ("Revenue under contract, not yet delivered", ["RevenueRemainingPerformanceObligation"], "USD", "instant"),
    ("Cash", ["CashAndCashEquivalentsAtCarryingValue"], "USD", "instant"),
]

TX_CODES = {"P": ("Buy", "buy"), "S": ("Sale", "sale"), "A": ("Stock grant", "other"),
            "M": ("Option exercise", "other"), "F": ("Shares withheld for taxes", "other"),
            "G": ("Gift", "other"), "C": ("Conversion", "other"), "D": ("Returned to company", "other")}


# ---------------- fetching ----------------

def get(url):
    if not USER_AGENT:   # the SEC blocks requests without a contact, so stop with a clear message instead
        raise SystemExit("Missing SEC_USER_AGENT. Add a line like this to the .env file in this folder:\n"
                         "  SEC_USER_AGENT=Your Name you@example.com")
    time.sleep(0.15)  # stay well under the SEC's 10 requests/second limit
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r


def get_ciks(tickers):
    """Turn tickers into the SEC's company ID numbers (CIKs)."""
    cache = HERE / "tickers_cache.json"
    if cache.exists() and time.time() - cache.stat().st_mtime < 7 * 86400:
        lookup = json.loads(cache.read_text())
    else:
        lookup = {row["ticker"]: row["cik_str"] for row in get("https://www.sec.gov/files/company_tickers.json").json().values()}
        cache.write_text(json.dumps(lookup))
    ciks = {}
    for t in tickers:
        if t.upper() in lookup:
            ciks[t.upper()] = str(lookup[t.upper()]).zfill(10)
        else:
            print(f"Couldn't find ticker {t}, skipping it.")
    return ciks


def company_info(ticker, cik):
    """Company details + its recent filings."""
    data = get(f"https://data.sec.gov/submissions/CIK{cik}.json").json()
    rec = data["filings"]["recent"]
    n = len(rec["accessionNumber"])
    col = lambda key, i: (rec.get(key) or [""] * n)[i]
    filings, last_report = [], None
    for i in range(n):
        form = rec["form"][i]
        if form in ("10-K", "10-Q") and last_report is None and col("reportDate", i):
            last_report = (form, col("reportDate", i))
        if form not in FORMS:
            continue
        acc, doc = rec["accessionNumber"][i], rec["primaryDocument"][i]
        folder = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}"
        filings.append({
            "ticker": ticker, "company": data["name"], "form": form,
            "date": rec["filingDate"][i], "period": col("reportDate", i),
            "accession": acc, "link": f"{folder}/{doc}", "folder": folder,
            "doc": doc, "items": col("items", i), "new": False,
        })
    info = {
        "ticker": ticker, "name": data["name"], "cik": cik,
        "category": data.get("category") or "", "fye": data.get("fiscalYearEnd") or "",
        "deadline": next_deadline(last_report, data.get("category") or "", data.get("fiscalYearEnd") or ""),
    }
    return info, filings


# ---------------- reading filings ----------------

def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def read_numbers(f, facts):
    """Before -> Now numbers for a 10-Q / 10-K, from the XBRL data the company tagged."""
    want = (70, 110) if f["form"] == "10-Q" else (340, 380)
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out = []
    for label, concepts, unit, kind in METRICS:
        for concept in concepts:
            rows = gaap.get(concept, {}).get("units", {}).get(unit, [])
            if kind == "flow":
                ok = lambda x: "start" in x and want[0] <= days_between(x["start"], x["end"]) <= want[1]
            else:
                ok = lambda x: "start" not in x
            mine = [x for x in rows if x.get("accn") == f["accession"] and ok(x)]
            if not mine:
                continue
            now = max(mine, key=lambda x: x["end"])
            target = date.fromisoformat(now["end"]) - timedelta(days=365)
            older = [x for x in rows if ok(x) and abs((date.fromisoformat(x["end"]) - target).days) <= 20]
            before = None
            if older:  # prefer the number printed in this same filing, else the latest filing that reported it
                before = max(older, key=lambda x: (x.get("accn") == f["accession"], x.get("filed", "")))
            item = {"label": label, "unit": unit, "kind": kind,
                    "now": now["val"], "now_end": now["end"], "now_start": now.get("start")}
            if before:
                item.update(before=before["val"], before_end=before["end"], before_start=before.get("start"),
                            before_link=f["folder"] if before.get("accn") == f["accession"]
                            else f"https://www.sec.gov/Archives/edgar/data/{int(f['cik'])}/{before['accn'].replace('-', '')}/",
                            before_form=before.get("form", ""))
                if before["val"]:
                    item["pct"] = (now["val"] - before["val"]) / abs(before["val"]) * 100
            out.append(item)
            break
    return out


def read_form4(f):
    """Who traded, buy or sale, shares, price."""
    xml_url = f"{f['folder']}/{f['doc'].split('/')[-1]}"
    root = ET.fromstring(get(xml_url).content)
    txt = lambda node, path: (node.findtext(path) or "").strip()
    # big holders (banks, Berkshire) also file Form 4s about stakes in OTHER companies; those aren't this company's insiders
    issuer_cik = txt(root, "issuer/issuerCik").lstrip("0")
    if issuer_cik and f.get("cik") and issuer_cik != str(f["cik"]).lstrip("0"):
        return {"owner": nice_name(txt(root, "reportingOwner/reportingOwnerId/rptOwnerName") or "Unknown"), "role": "",
                "txs": [], "other_issuer": txt(root, "issuer/issuerName") or "another company"}
    owner = root.find("reportingOwner")
    name = txt(owner, "reportingOwnerId/rptOwnerName") if owner is not None else "Unknown"
    rel = owner.find("reportingOwnerRelationship") if owner is not None else None
    role = ""
    if rel is not None:
        role = txt(rel, "officerTitle")
        if not role and txt(rel, "isDirector") in ("1", "true"):
            role = "Director"
        if not role and txt(rel, "isTenPercentOwner") in ("1", "true"):
            role = "10% owner"
    txs = []
    for t in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        code = txt(t, "transactionCoding/transactionCode")
        try:
            shares = float(txt(t, "transactionAmounts/transactionShares/value") or 0)
        except ValueError:
            shares = 0
        try:
            price = float(txt(t, "transactionAmounts/transactionPricePerShare/value") or 0)
        except ValueError:
            price = 0
        try:   # shares this person still holds after the trade, so a sale can be shown as a share of their stake
            after = float(txt(t, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"))
        except ValueError:
            after = None   # not reported (some filings give a value in dollars instead); left out, never guessed
        label, kind = TX_CODES.get(code, (f"Code {code}", "other"))
        txs.append({"date": txt(t, "transactionDate/value"), "code": code, "label": label, "kind": kind,
                    "shares": shares, "price": price, "value": shares * price, "owned_after": after,
                    # D = held directly, I = indirectly (a trust, a family member); only direct lines are added up
                    "direct": txt(t, "ownershipNature/directOrIndirectOwnership/value") or None})
    # Since 2023 the Form 4 has a checkbox (<aff10b5One>) for trades made under a 10b5-1 plan, which
    # insiders set up months ahead. True = checked, False = unchecked, None = the filing has no box.
    plan = txt(root, "aff10b5One").lower()
    plan_10b5_1 = True if plan in ("1", "true") else False if plan in ("0", "false") else None
    return {"owner": nice_name(name), "role": role, "txs": txs, "plan_10b5_1": plan_10b5_1}


def nice_name(n):
    # SEC lists names like "COOK TIMOTHY D" -> "Timothy D Cook"
    parts = n.title().split()
    return " ".join(parts[1:] + parts[:1]) if len(parts) >= 2 and n.isupper() else n.title()


def next_deadline(last_report, category, fye):
    """Estimate the next 10-Q / 10-K due date from the last report's period end."""
    if not last_report:
        return None
    cat = category.lower()
    k_days, q_days = (60, 40) if "large accelerated" in cat else (90, 45) if "non-accelerated" in cat else (75, 40) if "accelerated" in cat else (90, 45)
    end = date.fromisoformat(last_report[1])
    for _ in range(5):
        end = end + timedelta(days=91)
        is_annual = False
        if len(fye) == 4:
            try:
                fy_end = date(end.year, int(fye[:2]), min(int(fye[2:]), 28))
                is_annual = abs((end - fy_end).days) <= 15
            except ValueError:
                pass
        form = "10-K" if is_annual else "10-Q"
        due = end + timedelta(days=k_days if is_annual else q_days)
        if due >= date.today():
            return {"form": form, "period_end": end.isoformat(), "due": due.isoformat(), "days": k_days if is_annual else q_days}
    return None


# ---------------- main check ----------------

def fetch_document(f):
    """Read the real filing document (once; the result is saved): reports, 8-Ks, and Form 4s with trades.
    Only the matched lines and a few around them are kept, never the whole document."""
    if f.get("doc_read_v") == DOC_VERSION or f["form"] not in ("10-Q", "10-K", "8-K", "4"):
        return
    if f["date"] < (date.today() - timedelta(days=READ_DAYS)).isoformat():
        return
    if f["form"] == "4" and not (f.get("insider") or {}).get("txs"):
        return   # nothing traded, nothing to point to
    f["doc_read_v"] = DOC_VERSION
    try:
        f["doc_read"] = read_form4_document(f) if f["form"] == "4" else read_document(f)
        if not f["doc_read"]:
            print(f"  read {f['ticker']} {f['form']} {f['accession']} but found nothing to point to")
    except Exception as e:
        print(f"  couldn't read the text of {f['ticker']} {f['form']} {f['accession']}: {e}")
        f["doc_read"] = None


def recent(f):
    return f["date"] >= (date.today() - timedelta(days=DOC_DAYS)).isoformat()


def scan_report_text(f, prev):
    """Latest 10-Q/10-K: red-flag phrases, and risk-factor paragraphs compared with `prev`
    (the company's previous filing of the same form). Saves only quotes and counts, not the document."""
    lines, _ = html_lines(get(f["link"]).text)
    scan = {"v": sec_text.VERSION, "flags": sec_text.red_flags(lines), "rf": None}
    paras, status = sec_text.risk_factor_paragraphs(lines)
    if not prev:
        scan["rf"] = {"status": f"no earlier {f['form']} to compare with"}
    elif status != "ok":
        scan["rf"] = {"status": "couldn't find the risk-factors section in this filing"}
    else:
        old_paras, old_status = sec_text.risk_factor_paragraphs(html_lines(get(prev["link"]).text)[0])
        if old_status != "ok":
            scan["rf"] = {"status": f"couldn't find the risk-factors section in the previous {f['form']}"}
        else:
            diff = sec_text.compare_paragraphs(paras, old_paras)
            # keep the changed passages (trimmed) and sentence counts; unchanged text isn't needed
            trim = lambda xs: [{"text": x["text"][:700], "page": x["page"]} for x in xs[:12]]
            scan["rf"] = {"status": "ok", "against": prev["accession"], "against_date": prev["date"], "against_link": prev["link"],
                          "added": trim(diff["added"]), "removed": trim(diff["removed"]), "n_added": diff["n_added"],
                          "n_removed": diff["n_removed"], "kept": diff["kept"], "total_old": diff["total_old"]}
    f["text_scan"] = scan


def scan_press_release(f):
    """8-K: find its press release (exhibit 99.1), and read it like a filing so the spider can crawl it."""
    exhibits = sec_text.exhibits_from_index(get(f"{f['folder']}/{f['accession']}-index.html").text)
    pick = sec_text.pick_press_release(exhibits)
    if not pick:
        f["press"] = {"v": sec_text.VERSION, "url": None}   # many 8-Ks (like exec changes) have no press release
        return
    href, name, kind = pick
    url = "https://www.sec.gov" + href if href.startswith("/") else f"{f['folder']}/{href}"
    lines, pages = html_lines(get(url).text)
    f["press"] = {"v": sec_text.VERSION, "url": url, "exhibit": kind,
                  "doc": find_hits(lines, pages, sec_text.PRESS_WANTED, "press") if lines else None,
                  "flags": sec_text.red_flags(lines)}


def scan_company_text(keep, all_filings, known):
    """Read the words of a company's recent filings once (results are saved and versioned).
    About 2 documents for the latest report plus 2 per recent 8-K, only the first time."""
    reports = [f for f in keep if f["form"] in ("10-Q", "10-K")]
    if reports:
        latest = known[reports[0]["accession"]]
        if recent(latest) and (latest.get("text_scan") or {}).get("v") != sec_text.VERSION:
            prev = next((x for x in all_filings if x["form"] == latest["form"] and x["date"] < latest["date"]), None)
            try:
                scan_report_text(latest, prev)
            except Exception as e:
                print(f"  couldn't scan {latest['ticker']} {latest['form']} text: {e}")
    for f in [known[x["accession"]] for x in keep if x["form"] == "8-K" and x["accession"] in known]:
        if recent(f) and (f.get("press") or {}).get("v") != sec_text.VERSION:
            try:
                scan_press_release(f)
            except Exception as e:   # not marked as done, so it's tried again next check
                print(f"  couldn't read {f['ticker']} 8-K press release {f['accession']}: {e}")


F4_VERSION = 4   # v4: shares owned after each trade. Bump when read_form4 learns something new, so saved Form 4s get re-read once
                 # 2 = skips stakes in other companies, 3 = reads the 10b5-1 plan checkbox


def upgrade_form4s(known, ciks):
    """Re-read every saved Form 4 that an older read_form4 read, so all of them have the same fields.
    Runs once after an upgrade (about 0.2 seconds per filing), then never again."""
    old = [f for f in known.values() if f["form"] == "4" and f.get("read") and f.get("f4v") != F4_VERSION
           and f["ticker"] in ciks]
    for n, f in enumerate(old, 1):
        print(f"  re-reading saved Form 4s for new fields [{n}/{len(old)}]", end="\r", flush=True)
        try:
            f["cik"] = ciks[f["ticker"]]
            f["insider"] = read_form4(f); f["f4v"] = F4_VERSION
        except Exception as e:   # leave it as it was; it'll be tried again next check
            print(f"  couldn't re-read {f['ticker']} Form 4 {f['accession']}: {e}")
    if old:
        print()


def load_cache(path):
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except Exception as e:   # a damaged cache just means the source is fetched again
        print(f"  couldn't read {path.name}: {e}")
        return {}


def load_news():
    return load_cache(NEWS_FILE)


def outside_data():
    """The saved outside sources, for the findings and the dashboard."""
    return {"news": load_news(), "shorts": load_cache(SHORTS_FILE), "macro": load_cache(MACRO_FILE)}


def check(ciks):
    old = json.loads(DATA_FILE.read_text()) if DATA_FILE.exists() else None
    first_run = old is None
    known = {f["accession"]: f for f in (old or {}).get("filings", [])}
    companies = (old or {}).get("companies", {})
    for f in known.values():
        f["new"] = False
    upgrade_form4s(known, ciks)

    new = []
    for n, (ticker, cik) in enumerate(ciks.items(), 1):
        print(f"  [{n}/{len(ciks)}] {ticker}", end="\r", flush=True)
        try:
            info, filings = company_info(ticker, cik)
            old_history = (companies.get(ticker) or {}).get("history")   # info replaces the old record, so carry it over
            companies[ticker] = info
            facts = None
            # always keep the latest reports and 8-Ks; the limit only trims the (often huge) pile of Form 4s
            keep = ([f for f in filings if f["form"] in ("10-Q", "10-K")][:2] + [f for f in filings if f["form"] == "8-K"][:6]
                    + [f for f in filings if f["form"] == "4"][:KEEP_PER_COMPANY])
            keep.sort(key=lambda f: f["date"], reverse=True)
            for f in keep:
                f["cik"] = cik
                if f["accession"] in known and known[f["accession"]].get("read"):
                    old_f = known[f["accession"]]
                    fetch_document(old_f)   # older saved filings may not have their text read yet
                    continue
                f["new"] = not first_run and f["accession"] not in known
                try:
                    if f["form"] in ("10-Q", "10-K"):
                        if facts is None:
                            facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
                        f["numbers"] = read_numbers(f, facts)
                    elif f["form"] == "4":
                        f["insider"] = read_form4(f); f["f4v"] = F4_VERSION
                    f["read"] = True
                    fetch_document(f)
                except Exception as e:  # keep going; it'll show "Not read yet" and retry next check
                    print(f"  couldn't read {ticker} {f['form']} {f['accession']}: {e}")
                    f["read"] = False
                known[f["accession"]] = f
                if f["new"]:
                    new.append(f)
            try:   # quarter-by-quarter history for the accounting checks; rebuilt when a new report came in
                info["history"] = old_history
                report = next((f for f in keep if f["form"] in ("10-Q", "10-K")), None)
                if facts is not None or (old_history or {}).get("v") != xbrl_series.VERSION:
                    if facts is None:
                        facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
                    info["history"] = {**xbrl_series.build(facts, report["accession"] if report else None), "link": report["link"] if report else "",
                                       "accession": report["accession"] if report else ""}
                if info["history"] and report and info["history"].get("accession") == report["accession"]:
                    info["history"]["filed"] = report["date"]   # when these numbers became public
            except Exception as e:   # the checks are extra; the old history (if any) stays
                print(f"  couldn't build {ticker}'s quarterly history: {e}")
            try:   # the words in the filings: press releases, risk-factor changes, red-flag phrases
                scan_company_text(keep, filings, known)
            except Exception as e:   # text reading is extra; never let it stop the crawl
                print(f"  couldn't scan the text of {ticker}'s filings: {e}")
        except requests.RequestException as e:
            print(f"Error checking {ticker}: {e}")

    print(" " * 40, end="\r")   # clear the progress counter
    filings = sorted(known.values(), key=lambda f: f["date"], reverse=True)
    DATA_FILE.write_text(json.dumps({"filings": filings, "companies": companies}, indent=1))
    news = load_news()
    try:   # news is an outside source: if GDELT is down, the SEC part still finishes
        print("Checking news (GDELT, one request every 10 seconds)...")
        done, failed = news_source.refresh(news, list(ciks), NEWS_BUDGET_MIN)
        NEWS_FILE.write_text(json.dumps(news, indent=1))
        print(f"News: {done} companies updated" + (f", {failed} couldn't be fetched" if failed else "") + ".")
    except Exception as e:
        print(f"Couldn't check news: {e}")
    shorts, macro = load_cache(SHORTS_FILE), load_cache(MACRO_FILE)
    try:
        got = short_source.refresh(shorts, list(ciks))
        SHORTS_FILE.write_text(json.dumps(shorts))
        print(f"Short volume (FINRA): {got} new trading day{'s' if got != 1 else ''} saved.")
    except Exception as e:
        print(f"Couldn't check FINRA short volume: {e}")
    try:
        got = macro_source.refresh(macro)
        MACRO_FILE.write_text(json.dumps(macro))
        print("Economy (FRED): " + ("skipped, no FRED_API_KEY in .env." if macro.get("status") == "no key" else f"{got} series updated."))
    except Exception as e:
        print(f"Couldn't check FRED: {type(e).__name__}")
    try:   # findings are extra; if they break, the dashboard and notes still get made
        found, stats = findings.build_findings(filings, SECTOR_OF, FLAGGED_8K, companies, news, shorts, macro)
        FINDINGS_FILE.write_text(json.dumps({"findings": found, "sector_stats": stats}, indent=1))
        counts = {s: sum(1 for x in found if x["strength"] == s) for s in ("high", "medium", "low")}
        print(f"Findings: {len(found)} ({counts['high']} high, {counts['medium']} medium, {counts['low']} low). "
              f"Run python findings.py to see them.")
    except Exception as e:
        print(f"Couldn't build findings: {e}")
    write_dashboard(filings, {t: companies[t] for t in ciks if t in companies})
    try:
        write_notes(filings, {t: companies[t] for t in ciks if t in companies})
    except Exception as e:   # the notes are a bonus; never let them stop the crawler
        print(f"Couldn't update the Markdown notes: {e}")

    if first_run:
        print(f"First run: read {len(filings)} recent filings. Dashboard is open.")
    elif new:
        for f in new:
            print(f"NEW: {f['ticker']} filed a {f['form']} on {f['date']}: {summary(f)}\n     {f['link']}")
    else:
        print(time.strftime("%H:%M") + " no new filings")


# ---------------- formatting ----------------

def money(v, unit="USD"):
    if unit == "USD/shares":
        return f"${v:,.2f}"
    a = abs(v)
    s = f"${a / 1e12:.2f}T" if a >= 1e12 else f"${a / 1e9:.1f}B" if a >= 1e9 else f"${a / 1e6:.1f}M" if a >= 1e6 else f"${a:,.0f}"
    return "-" + s if v < 0 else s


def nice_date(d):
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b %-d, %Y")
    except ValueError:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b %d, %Y")  # Windows has no %-d


def period_text(start, end, kind):
    if kind == "instant":
        return f"as of {nice_date(end)}"
    return f"{'quarter' if days_between(start, end) < 200 else 'year'} ended {nice_date(end)}"


def insider_totals(ins):
    buys = sum(t["value"] for t in ins["txs"] if t["kind"] == "buy")
    sales = sum(t["value"] for t in ins["txs"] if t["kind"] == "sale")
    bsh = sum(t["shares"] for t in ins["txs"] if t["kind"] == "buy")
    ssh = sum(t["shares"] for t in ins["txs"] if t["kind"] == "sale")
    return buys, sales, bsh, ssh


def summary(f):
    if not f.get("read") and f["form"] in ("10-Q", "10-K", "4"):
        return "Not read yet"
    if f["form"] in ("10-Q", "10-K"):
        nums = f.get("numbers") or []
        if not nums:
            return "No tagged numbers found"
        n = nums[0]
        s = f"{n['label']} {money(n['now'], n['unit'])}"
        if "pct" in n:
            s += f", {'up' if n['pct'] >= 0 else 'down'} {abs(n['pct']):.0f}% from a year ago"
        return s
    if f["form"] == "4":
        ins = f["insider"]
        if ins.get("other_issuer"):
            return f"Not a {f['ticker']} insider trade: {f['ticker']} reporting its stake in {ins['other_issuer'].title()}"
        who = ins["owner"] + (f" ({ins['role']})" if ins["role"] else "")
        buys, sales, bsh, ssh = insider_totals(ins)
        if sales and sales >= buys:
            return f"{who} sold {ssh:,.0f} shares for {money(sales)}"
        if buys:
            return f"{who} bought {bsh:,.0f} shares for {money(buys)}"
        kinds = sorted({t["label"] for t in ins["txs"]}) or ["No stock traded (options only)"]
        return f"{who}: {', '.join(kinds).lower()}"
    if f["form"] == "8-K":
        codes = [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]
        names = [ITEMS_8K.get(c, (f"Item {c}", False))[0] for c in codes if c != "9.01"] or \
                [ITEMS_8K.get(c, (f"Item {c}", False))[0] for c in codes]
        return " · ".join(names) or "No item list"
    return ""


def tone(f):
    """green / red / flag / '' for the row's summary color."""
    if f["form"] == "4" and f.get("insider"):
        buys, sales, _, _ = insider_totals(f["insider"])
        return "red" if sales and sales >= buys else "green" if buys else ""
    if f["form"] == "8-K":
        codes = [c.strip() for c in (f.get("items") or "").split(",")]
        return "flag" if any(ITEMS_8K.get(c, ("", False))[1] for c in codes) else ""
    if f["form"] in ("10-Q", "10-K") and f.get("numbers") and "pct" in f["numbers"][0]:
        return "green" if f["numbers"][0]["pct"] >= 0 else "red"
    return ""


# ---------------- dashboard ----------------

def detail_html(f):
    e = html.escape
    if f["form"] in ("10-Q", "10-K"):
        nums = f.get("numbers") or []
        if not f.get("read"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        if not nums:
            return '<p class="muted">This filing has no tagged numbers the crawler knows how to read.</p>'
        cards = []
        for n in nums:
            u = n["unit"]
            if "before" in n:
                up = n.get("pct", 0) >= 0
                head = (f"{e(n['label'])} {'rose' if up else 'fell'} from <b>{money(n['before'], u)}</b> to "
                        f"<b>{money(n['now'], u)}</b>")
                pct = f'<span class="pct {"up" if up else "down"}">{"+" if up else ""}{n["pct"]:.1f}%</span>' if "pct" in n else ""
                before = (f'<div class="bn"><span>Before</span><b>{money(n["before"], u)}</b>'
                          f'<small>{e(period_text(n.get("before_start"), n["before_end"], n["kind"]))}</small>'
                          f'<a href="{e(n["before_link"])}" target="_blank" rel="noopener">source</a></div>')
            else:
                head, pct, before = f"{e(n['label'])}: <b>{money(n['now'], u)}</b>", "", \
                    '<div class="bn"><span>Before</span><b>—</b><small>no year-ago number found</small></div>'
            now = (f'<div class="bn"><span>Now</span><b>{money(n["now"], u)}</b>'
                   f'<small>{e(period_text(n.get("now_start"), n["now_end"], n["kind"]))}</small>'
                   f'<a href="{e(f["link"])}" target="_blank" rel="noopener">source</a></div>')
            tag = '<span class="tag">Changed</span>' if "before" in n else '<span class="tag plain">Reported</span>'
            cards.append(f'<div class="change"><div class="ch-head">{tag}{pct}</div>'
                         f'<p>{head}</p><div class="bns">{before}{now}</div></div>')
        return ('<div class="changes">' + "".join(cards) + '</div>'
                '<p class="muted small">Numbers come from the data the company tagged in its filing. Tap "source" to check them on SEC.gov.</p>')
    if f["form"] == "4":
        if not f.get("read"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        ins = f["insider"]
        rows = "".join(
            f'<tr class="{t["kind"]}"><td>{e(t["date"])}</td><td><span class="dot"></span>{e(t["label"])}</td>'
            f'<td>{t["shares"]:,.0f}</td><td>{"$%.2f" % t["price"] if t["price"] else "—"}</td>'
            f'<td>{money(t["value"]) if t["value"] else "—"}</td></tr>' for t in ins["txs"])
        who = e(ins["owner"]) + (f' · <span class="muted">{e(ins["role"])}</span>' if ins["role"] else "")
        table = (f'<table><thead><tr><th>Date</th><th>Type</th><th>Shares</th><th>Price</th><th>Value</th></tr></thead>'
                 f'<tbody>{rows}</tbody></table>') if rows else '<p class="muted">No common stock traded (options or derivatives only).</p>'
        return f'<p class="who">{who}</p>{table}'
    if f["form"] == "8-K":
        codes = [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]
        if not codes:
            return '<p class="muted">The SEC didn\'t list items for this one. Open it to see what it\'s about.</p>'
        lis = "".join(
            f'<li class="{"flag" if ITEMS_8K.get(c, ("", False))[1] else ""}"><code>{e(c)}</code>'
            f'{e(ITEMS_8K.get(c, (f"Item {c}", False))[0])}'
            f'{" <em>worth a closer look</em>" if ITEMS_8K.get(c, ("", False))[1] else ""}</li>' for c in codes)
        return f'<ul class="items">{lis}</ul>'
    return ""


def timeline_svg(ticker, filings):
    """Insider buys (teal, above) and sales (orange, below) over the last 12 months."""
    today = date.today()
    start = today - timedelta(days=365)
    pts = []
    for f in filings:
        if f["ticker"] != ticker or f["form"] != "4" or not f.get("insider"):
            continue
        for t in f["insider"]["txs"]:
            if t["kind"] not in ("buy", "sale") or not t["date"]:
                continue
            try:
                d = date.fromisoformat(t["date"][:10])
            except ValueError:
                continue
            if d >= start:
                pts.append((d, t, f["insider"]["owner"]))
    w, h = 300, 54
    mid = h / 2
    out = [f'<svg viewBox="0 0 {w} {h}" class="tl">',
           f'<line x1="0" y1="{mid}" x2="{w}" y2="{mid}" class="axis"/>']
    top = max([p[1]["value"] for p in pts] or [1])
    for d, t, who in pts:
        x = (d - start).days / 365 * (w - 8) + 4
        r = 2.5 + 6 * (t["value"] / top) ** 0.5 if top else 3
        y = mid - 8 - r if t["kind"] == "buy" else mid + 8 + r
        y = max(r, min(h - r, y))
        tip = html.escape(f"{who}: {t['label'].lower()} {t['shares']:,.0f} shares, {money(t['value'])} on {t['date']}")
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" class="{t["kind"]}"><title>{tip}</title></circle>')
    out.append("</svg>")
    buys = sum(1 for p in pts if p[1]["kind"] == "buy")
    sales = sum(1 for p in pts if p[1]["kind"] == "sale")
    return "".join(out), buys, sales


def quote_hit(k, word, text, page):
    """A spider stop for a sentence (not a number), in the same shape find_hits makes."""
    return {"k": k, "word": word, "page": page, "label": word, "nums": [], "snippet": text[:400],
            "line": text[:220], "verified": False, "checkable": False}


def add_text_scan_parts(f, hits, view, asked, missing, obs):
    """Add the press release (8-K), new risk factors and red-flag phrases (10-Q/10-K) to what the spider reads.
    Each gets its own labelled part after the filing's main text. Changes the lists in place."""
    press = f.get("press") or {}
    pd = press.get("doc")
    if f["form"] == "8-K" and pd:
        view.append({"type": "part", "label": f"Press release ({press.get('exhibit', 'EX-99')})"})
        for h in pd["hits"]:
            hits.append({**h, "k": "p" + h["k"]})
        for v in pd["view"]:
            view.append({**v, "k": "p" + v["k"]} if v["type"] == "hit" else v)
        asked += [f"{w} (press release)" for w in pd["asked"]]
        missing += [f"{w} (press release)" for w in pd["missing"]]
    flags = (f.get("text_scan") or {}).get("flags", []) + press.get("flags", [])
    rf = (f.get("text_scan") or {}).get("rf") or {}
    if rf.get("status") == "ok" and rf.get("added"):
        view.append({"type": "part", "label": f"New risk-factor passages (vs the {f['form']} filed {nice_date(rf['against_date'])})"})
        for i, p in enumerate(rf["added"][:4]):
            k = f"rf{i}"
            hits.append(quote_hit(k, "New risk factor", p["text"], p["page"]))
            view += [{"type": "page", "page": p["page"]}, {"type": "hit", "k": k}]
        obs.append({"key": "rf0", "text": f"{rf['n_added']} new risk-factor sentence{'s' if rf['n_added'] != 1 else ''}, {rf['n_removed']} dropped",
                    "detail": f"Compared with the previous {f['form']}; {rf['kept']} sentences carried over"})
    if flags:
        view.append({"type": "part", "label": "Red-flag phrases"})
        for i, x in enumerate(flags[:4]):
            k = f"rx{i}"
            hits.append(quote_hit(k, x["label"], x["quote"], x["page"]))
            view += [{"type": "page", "page": x["page"]}, {"type": "hit", "k": k}]
            obs.append({"key": k, "text": "Worth a closer look", "detail": x["label"]})


def stage_item(f):
    """What the crawler animation reads from one filing. Real values only."""
    base = {"acc": f["accession"], "ticker": f["ticker"], "company": f["company"], "form": f["form"],
            "date": nice_date(f["date"]), "new": f["new"]}
    d = f.get("doc_read")
    if d and f["form"] == "4" and f.get("insider"):
        # the real Form 4: the same reading as below, with what the trades add up to as the observation
        ins = f["insider"]
        buys, sales, bsh, ssh = insider_totals(ins)
        first_tx = next((h["k"] for h in d["hits"] if h["checkable"]), None)
        obs = []
        if (sales or buys) and first_tx:
            sold = sales >= buys
            obs.append({"key": first_tx, "text": f"{'Sold' if sold else 'Bought'} {money(sales if sold else buys)} of stock",
                        "detail": f"{(ssh if sold else bsh):,.0f} shares by {ins['owner']}" + (f", {ins['role']}" if ins.get("role") else "")})
        hits = {h["k"]: h for h in d["hits"]}
        view = [{"type": "hit", "h": hits[v["k"]]} if v["type"] == "hit" else v for v in d["view"]]
        return {**base, "kind": "doc", "sec": True, "pages": d["pages"], "asked": d["asked"], "words": d["asked"],
                "hits": d["hits"], "missing": d["missing"], "observations": obs, "view": view, "owner": ins["owner"]}
    if d and f["form"] in ("10-Q", "10-K", "8-K"):
        # crawl the real filing text
        hit_for = {h["word"]: h["k"] for h in d["hits"]}
        obs = []
        if f["form"] in ("10-Q", "10-K"):
            nums = {n["label"]: n for n in f.get("numbers") or []}
            for n in sorted([n for n in nums.values() if "pct" in n], key=lambda n: -abs(n["pct"]))[:2]:
                if n["label"] in hit_for:
                    obs.append({"key": hit_for[n["label"]], "text": f"{n['label']} {'up' if n['pct'] >= 0 else 'down'} {abs(n['pct']):.1f}% vs a year ago",
                                "detail": f"{money(n['before'], n['unit'])} then, {money(n['now'], n['unit'])} now"})
            rev, ni = nums.get("Revenue"), nums.get("Net income")
            if rev and ni and rev["now"] and rev["now_end"] == ni["now_end"] and "Net income" in hit_for:
                obs.append({"key": hit_for["Net income"], "text": f"Net margin {ni['now'] / rev['now'] * 100:.1f}%",
                            "detail": f"Net income {money(ni['now'])} on revenue {money(rev['now'])}"})
        else:
            for h in d["hits"]:
                code = h["word"].replace("Item ", "")
                name, flag = ITEMS_8K.get(code, (h["word"], False))
                if flag:
                    obs.append({"key": h["k"], "text": "Worth a closer look", "detail": name})
        hits_list, view_raw = list(d["hits"]), list(d["view"])
        asked, missing = list(d["asked"]), list(d["missing"])
        add_text_scan_parts(f, hits_list, view_raw, asked, missing, obs)
        hits = {h["k"]: h for h in hits_list}
        view = [{"type": "hit", "h": hits[v["k"]]} if v["type"] == "hit" else v for v in view_raw]
        return {**base, "kind": "doc", "sec": True, "pages": d["pages"], "asked": asked, "words": asked,
                "hits": hits_list, "missing": missing, "observations": obs, "view": view}
    if f["form"] in ("10-Q", "10-K") and f.get("numbers"):
        flows, instants, obs = [], [], []
        for n in f["numbers"]:
            r = {"label": n["label"], "now": money(n["now"], n["unit"]),
                 "before": money(n["before"], n["unit"]) if "before" in n else "",
                 "instant": n["kind"] == "instant"}
            if "pct" in n:
                r["pct"] = f"{'+' if n['pct'] >= 0 else ''}{n['pct']:.1f}%"
                r["up"] = n["pct"] >= 0
            (instants if r["instant"] else flows).append(r)
        nums = {n["label"]: n for n in f["numbers"]}
        for n in sorted([n for n in f["numbers"] if "pct" in n], key=lambda n: -abs(n["pct"]))[:2]:
            obs.append({"key": n["label"], "text": f"{n['label']} {'up' if n['pct'] >= 0 else 'down'} {abs(n['pct']):.1f}% vs a year ago",
                        "detail": f"{money(n['before'], n['unit'])} then, {money(n['now'], n['unit'])} now"})
        rev, ni = nums.get("Revenue"), nums.get("Net income")
        if rev and ni and rev["now"] and rev["now_end"] == ni["now_end"]:
            obs.append({"key": "Net income", "text": f"Net margin {ni['now'] / rev['now'] * 100:.1f}%",
                        "detail": f"Net income {money(ni['now'])} on revenue {money(rev['now'])}"})
        first_flow = next((n for n in f["numbers"] if n["kind"] == "flow"), None)
        first_inst = next((n for n in f["numbers"] if n["kind"] == "instant"), None)
        return {**base, "kind": "fin", "flows": flows, "instants": instants, "observations": obs,
                "periodNow": nice_date(first_flow["now_end"]) if first_flow else "",
                "periodBefore": nice_date(first_flow["before_end"]) if first_flow and "before_end" in first_flow else "",
                "instNow": nice_date(first_inst["now_end"]) if first_inst else "",
                "instBefore": nice_date(first_inst["before_end"]) if first_inst and "before_end" in first_inst else ""}
    if f["form"] == "4" and f.get("insider") and f["insider"]["txs"]:
        ins = f["insider"]
        txs = [{"date": t["date"], "label": t["label"], "kind": t["kind"], "shares": f"{t['shares']:,.0f}",
                "price": f"${t['price']:,.2f}" if t["price"] else "", "value": money(t["value"]) if t["value"] else ""}
               for t in ins["txs"][:4]]
        buys, sales, bsh, ssh = insider_totals(ins)
        obs = []
        if sales or buys:
            sold = sales >= buys
            obs.append({"key": "tx0", "text": f"{'Sold' if sold else 'Bought'} {money(sales if sold else buys)} of stock",
                        "detail": f"{(ssh if sold else bsh):,.0f} shares by {ins['owner']}"})
        return {**base, "kind": "f4", "owner": ins["owner"], "role": ins["role"], "txs": txs, "observations": obs}
    if f["form"] == "8-K" and f.get("items"):
        items = []
        for c in [c.strip() for c in f["items"].split(",") if c.strip()][:6]:
            name, flag = ITEMS_8K.get(c, (f"Item {c}", False))
            items.append({"code": c, "name": name, "flag": flag})
        obs = [{"key": f"it{i}", "text": "Worth a closer look", "detail": x["name"]} for i, x in enumerate(items) if x["flag"]]
        return {**base, "kind": "8k", "items": items, "observations": obs}
    return None


def refresh_tag(seconds):
    """How often the open page reloads to pick up new data. The page's script does the reloading, so it can wait
    while you're using a pop-out window or have a document loaded; the <noscript> tag is the fallback."""
    return (f'<meta name="crawler-refresh" content="{seconds}">'
            f'<noscript><meta http-equiv="refresh" content="{seconds}"></noscript>')


def write_dashboard(filings, companies, updating=False):
    e = html.escape
    looping = "--loop" in sys.argv
    tickers = list(companies)
    by_acc = {f["accession"]: f for f in filings}

    # findings: worked out fresh from the saved filings every time (it takes a few milliseconds)
    try:
        found, fstats = findings.build_findings(filings, {t: SECTOR_OF.get(t, "Other") for t in companies}, FLAGGED_8K, companies, *outside_data().values())
    except Exception as ex:   # never let findings stop the dashboard
        print(f"Couldn't build findings for the dashboard: {ex}")
        found, fstats = [], {}
    # which findings each filing is behind, so the crawler can say so when it reads that filing
    finding_notes = {}
    for x in found:
        for acc in x["docs"]:
            finding_notes.setdefault(acc, []).append({"text": x["text"], "strength": x["strength"],
                                                      "why": x["strength_why"], "rule": findings_view.RULE_TITLES.get(x["rule"], x["rule"])})
    # what the crawler reads for each filing behind a finding (used by the "Watch the crawler read it" buttons)
    fdocs = {}
    for acc in dict.fromkeys(a for x in found for a in x["docs"]):
        item = stage_item(by_acc[acc]) if acc in by_acc else None
        if item:
            fdocs[acc] = {**item, "findings": finding_notes.get(acc, [])}
    try:
        findings_html = findings_view.render(found, fstats, filings, {t: SECTOR_OF.get(t, "Other") for t in companies},
                                             list(SECTORS), set(fdocs))
    except Exception as ex:
        print(f"Couldn't draw the findings section: {ex}")
        findings_html = f'<section id="findings"><h2>What stands out</h2><p class="muted">Couldn\'t draw the findings: {e(str(ex))}</p></section>'
    try:   # the company deep-dive panels (hidden until a "Deep dive" button opens one)
        findings_html += findings_view.deep_dives(found, fstats, filings, companies, load_news(), {t: SECTOR_OF.get(t, "Other") for t in companies})
    except Exception as ex:
        print(f"Couldn't draw the company deep-dives: {ex}")
    per_ticker = {}
    for x in found:
        per_ticker[x["ticker"]] = per_ticker.get(x["ticker"], 0) + 1

    # company cards
    cards = []
    for t, c in companies.items():
        svg, buys, sales = timeline_svg(t, filings)
        dl = c.get("deadline")
        if dl:
            days_left = (date.fromisoformat(dl["due"]) - date.today()).days
            dl_html = (f'<div class="dl"><span>Next {e(dl["form"])} due</span><b>{e(nice_date(dl["due"]))}</b>'
                       f'<small>in {days_left} days · estimated ({dl["days"]} days after {e(nice_date(dl["period_end"]))})</small></div>')
        else:
            dl_html = '<div class="dl"><span>Next filing</span><b>Unknown</b></div>'
        cards.append(f'''
      <div class="co" data-t="{e(t)}" data-s="{e(SECTOR_OF.get(t, "Other"))}" data-n="{per_ticker.get(t, 0)}" data-due="{e(dl["due"]) if dl else ""}">
        <div class="co-top"><b>{e(t)}</b><span>{e(c["name"])}</span><em class="sec">{e(SECTOR_OF.get(t, "Other"))}</em></div>
        {dl_html}
        <div class="tl-wrap">{svg}<div class="tl-legend"><span class="g">{buys} buys</span><span class="r">{sales} sales</span><span class="muted">last 12 months, from filings read</span></div></div>
        {f'<span class="co-fd">{per_ticker[t]} finding{"s" if per_ticker[t] != 1 else ""}</span>' if per_ticker.get(t) else ""}
        <button class="co-deep" data-t="{e(t)}">Deep dive ›</button>
      </div>''')

    sectors = list(dict.fromkeys(SECTOR_OF.get(t, "Other") for t in tickers))
    chips = '<button class="chip on" data-s="ALL">All sectors</button>' + "".join(
        f'<button class="chip" data-s="{e(x)}">{e(x)}</button>' for x in sectors)
    form_chips = '<button class="chip on" data-f="ALL">All types</button>' + "".join(
        f'<button class="chip" data-f="{e(f)}">{e(FORM_NAMES.get(f, f))}</button>' for f in sorted(FORMS))

    rows = []
    for f in filings:
        if f["ticker"] not in companies:
            continue
        cls = "f" + f["form"].replace("-", "")
        rows.append(f'''
      <div class="row" data-t="{e(f["ticker"])}" data-s="{e(SECTOR_OF.get(f["ticker"], "Other"))}" data-f="{e(f["form"])}" data-acc="{e(f["accession"])}" data-d="{e(f["date"][:7])}">
        <button class="line">
          <span class="tick">{e(f["ticker"])}</span>
          <span class="badge {cls}">{e(f["form"])}</span>
          <span class="what">{e(FORM_NAMES.get(f["form"], "Filing"))}<small class="{tone(f)}">{e(summary(f))}</small></span>
          {'<span class="new">NEW</span>' if f["new"] else ''}
          <span class="date">{e(nice_date(f["date"]))}</span>
          <span class="chev">›</span>
        </button>
        <div class="detail">{detail_html(f)}<a class="open" href="{e(f["link"])}" target="_blank" rel="noopener">Open the full filing on SEC.gov ↗</a></div>
      </div>''')

    new_count = sum(1 for f in filings if f["new"])
    # the page's title states what it found, not what it is
    lined_up = sum(1 for x in found if x["rule"] == "convergence")
    headline = (f"{len(found)} things stand out across {len(tickers)} companies"
                + (f", and {lined_up} where several sources line up" if lined_up else "")) if found else f"Watching {len(tickers)} companies"
    # what the crawler animation reads: newest filings first, NEW ones before everything
    stage = [x for x in (stage_item(f) for f in filings if f["ticker"] in companies) if x]
    for x in stage:
        x["findings"] = finding_notes.get(x["acc"], [])
    # NEW filings first, then the filings behind the strongest findings, then the rest
    top_strength = lambda x: max([findings.STRENGTH_RANK[n["strength"]] for n in x["findings"]] or [0])
    rank = lambda x: (not x["new"], -top_strength(x), 0 if x.get("sec") and x["form"] != "8-K" else 1 if x.get("sec") else 2 if x["kind"] == "fin" else 3)
    stage = sorted(stage, key=rank)[:12]
    page = (TEMPLATE
            .replace("__REFRESH__", refresh_tag(20) if updating else refresh_tag(CHECK_EVERY_MINUTES * 60) if looping else "")
            .replace("__FAVICON__", FAVICON)
            .replace("__TITLE__", f"Crawler ({new_count} new)" if new_count else "Crawler")
            .replace("__UPDATED__", '<b class="upd">Showing your saved data · checking the SEC for new filings, this page updates itself when done</b>' if updating
                     else "Updated " + e(time.strftime("%b %d, %I:%M %p")) + (f", refreshes every {CHECK_EVERY_MINUTES} min" if looping else ""))
            .replace("__HEADLINE__", e(headline))
            .replace("__NHIGH__", str(sum(1 for x in found if x["strength"] == "high")))
            .replace("__NCOS__", str(len(tickers)))
            .replace("__NFILINGS__", str(len(rows)))
            .replace("__NNEW__", str(new_count))
            .replace("__CARDS__", "".join(cards))
            .replace("__CHIPS__", chips)
            .replace("__FORMCHIPS__", form_chips)
            .replace("__STAGE__", json.dumps(stage).replace("</", "<\\/"))
            .replace("__FINDINGS_CSS__", findings_view.CSS)
            .replace("__SETTINGS_HEAD__", dashboard_settings.HEAD_JS)
            .replace("__SETTINGS_BTN__", dashboard_settings.BUTTON_HTML)
            .replace("__SETTINGS_CSS__", dashboard_settings.CSS)
            .replace("__SETTINGS_JS__", dashboard_settings.JS)
            .replace("__SETTINGS_PANEL__", dashboard_settings.PANEL_HTML)
            .replace("__FINDINGS__", findings_html)
            .replace("__FINDINGS_JS__", findings_view.JS.replace("__FDOCS__", json.dumps(fdocs).replace("</", "<\\/")))
            .replace("__ROWS__", "".join(rows) or '<div class="empty">No filings yet.</div>'))
    DASHBOARD.write_text(page, encoding="utf-8")


# the tab icon: the logo's sheet of microfiche film, one frame lit amber (an inline SVG, so no extra file)
FAVICON = "data:image/svg+xml," + ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%230f1923'/><rect x='4.5' y='7.5' width='23' height='17' rx='2.5' fill='none' stroke='%23e9eef3' stroke-width='2'/><rect x='7.5' y='10.5' width='5' height='5' rx='.6' fill='%23f0b45a'/><rect x='13.5' y='10.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='19.5' y='10.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='7.5' y='16.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='13.5' y='16.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='19.5' y='16.5' width='5' height='5' rx='.6' fill='%234a6178'/></svg>")

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
__REFRESH__
<title>__TITLE__</title>
<link rel="icon" type="image/svg+xml" href="__FAVICON__">
__SETTINGS_HEAD__
<style>
  /* IDEA   a microfiche reader: the SEC once shipped filings on film, so the ground is that deep blue-slate,
            the ink is film-white, and figures sit in a clean government face
     COLOUR ground #0f1923, surface #152331, ink #e9eef3, dim #93a4b3; data colours are fixed
            (buys/up #2bb3a3, sales/down #f0703c, highlight amber #f0b45a, the rest gray);
            actions are solid ink buttons; the spider's lime lives only inside the live crawl
     TYPE   Public Sans (the US government's typeface), one family, weight carries hierarchy; tabular figures
     LAYOUT headline + a ledger of key figures, a sticky bar to jump and filter, then sections on fine rules */
  @import url("https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700;800&display=swap");
  :root {
    --bg:#0f1923; --card:#152331; --card2:#1b2b3b; --line:#233444; --line2:#30455a;
    --text:#e9eef3; --dim:#93a4b3; --faint:#62778a;
    --accent:#2bb3a3; --red:#f0703c; --amber:#f0b45a;          /* data colours (colourblind-checked) */
    --act:#e9eef3; --link:#8fcbff;                              /* actions are ink; links a light blue */
    --r:14px; --r-sm:8px;
    --sans:"Public Sans", -apple-system, "Segoe UI", Roboto, sans-serif;
    --head:"Public Sans", -apple-system, "Segoe UI", sans-serif;
  }
  * { box-sizing:border-box; }
  html { scroll-behavior:smooth; }
  body { margin:0; background:var(--bg); color:var(--text); font:14.5px/1.5 var(--sans); -webkit-font-smoothing:antialiased; overflow-x:clip; }
  ::selection { background:color-mix(in srgb, var(--act) 40%, transparent); }
  a { color:var(--link); }
  button { font-family:inherit; }
  :focus-visible { outline:2px solid var(--act); outline-offset:2px; }
  .wrap { max-width:1240px; margin:0 auto; padding:0 max(20px, 3vw) 72px; }

  /* top: brand, status, headline and key figures */
  .top { padding:22px 0 18px; }
  .brand-row { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px 16px; }
  .logo { display:flex; align-items:center; gap:10px; font:800 17px var(--head); letter-spacing:-.02em; }
  /* a tiny sheet of microfiche: a grid of frames, one of them lit amber */
  .logo-mark { width:26px; height:20px; border-radius:3px; border:1.5px solid var(--text);
               background:linear-gradient(var(--amber) 0 0) 3px 3px / 5px 4px no-repeat, repeating-linear-gradient(90deg, transparent 0 7px, var(--line2) 7px 8px), repeating-linear-gradient(0deg, transparent 0 7px, var(--line2) 7px 8px); }
  .hero { display:grid; grid-template-columns:minmax(0, 1.25fr) minmax(0, 1fr); gap:24px 40px; align-items:end; margin-top:26px; }
  h1 { margin:0; font:700 clamp(30px, 3.8vw, 46px)/1.06 var(--head); letter-spacing:-.03em; text-wrap:balance; }
  .lede { margin:10px 0 0; color:var(--dim); font-size:15px; max-width:60ch; }
  h2 { margin:0; font:700 22px/1.2 var(--head); letter-spacing:-.015em; color:var(--text); }
  .sec-h { display:flex; align-items:baseline; justify-content:space-between; flex-wrap:wrap; gap:4px 16px; margin:52px 0 14px; padding-top:18px; border-top:1px solid var(--line); }
  .sec-h p { margin:0; color:var(--dim); font-size:13px; }
  .upd { color:var(--amber); font-weight:600; } .upd::before { content:"● "; animation:blink 1.2s infinite; }
  .meta, .muted { color:var(--dim); } .meta { font-size:12.5px; } .small { font-size:12px; }
  .stats { display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); border:1px solid var(--line); border-radius:var(--r); background:var(--card); }
  .stat { padding:14px 16px; border-left:1px solid var(--line); min-width:0; }
  .stat:first-child { border-left:0; }
  button.stat { all:unset; box-sizing:border-box; padding:14px 16px; border-left:1px solid var(--line); min-width:0; cursor:pointer; color:var(--text); }
  button.stat:first-child { border-left:0; }
  button.stat:hover { background:var(--card2); }
  button.stat:focus-visible { outline:2px solid var(--act); outline-offset:-2px; }
  button.stat:disabled { cursor:default; background:none; }
  .stat b { display:block; font:700 30px/1.1 var(--head); letter-spacing:-.02em; font-variant-numeric:tabular-nums; }
  .stat span { color:var(--dim); font-size:12px; }
  .stat.hl b { color:var(--amber); }

  /* company cards */
  .cos { display:grid; grid-template-columns:repeat(auto-fill, minmax(270px, 1fr)); gap:12px; }
  .co { background:var(--card); border:1px solid var(--line); border-radius:var(--r-sm); padding:14px 16px 12px; cursor:pointer; transition:border-color .15s, background .15s; display:flex; flex-direction:column; min-width:0; }
  .co:hover { border-color:var(--line2); background:var(--card2); }
  .co.on { border-color:var(--text); box-shadow:inset 0 0 0 1px var(--text); }
  .co-top { display:flex; align-items:baseline; gap:8px; min-width:0; }
  .co-top b { font:700 18px var(--head); letter-spacing:-.01em; }
  .co-top span { color:var(--dim); font-size:12.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; flex:1; }
  .sec, .co-top .sec { font-style:normal; font-size:11px; color:var(--dim); background:var(--card2); border:1px solid var(--line); border-radius:999px; padding:1px 8px; white-space:nowrap; flex:none; }
  .dl { margin:10px 0 8px; display:grid; grid-template-columns:auto 1fr; column-gap:10px; align-items:baseline; }
  .dl span { color:var(--dim); font-size:12px; } .dl b { font:600 15px var(--head); text-align:right; }
  .dl small { grid-column:1 / -1; color:var(--faint); font-size:11.5px; }
  .tl-wrap { border-top:1px solid var(--line); padding-top:8px; }
  .tl { width:100%; height:auto; display:block; } .tl .axis { stroke:var(--line2); stroke-width:1; }
  .tl .buy, .tl .sale { stroke:var(--card); stroke-width:1.2; }   /* a ring in the card colour keeps overlapping trades apart */
  .tl .buy { fill:var(--accent); } .tl .sale { fill:var(--red); }
  .co:hover .tl .buy, .co:hover .tl .sale { stroke:var(--card2); }
  .tl-legend { display:flex; flex-wrap:wrap; gap:4px 12px; font-size:11.5px; margin-top:2px; }
  .tl-legend .g { color:var(--accent); font-weight:600; } .tl-legend .r { color:var(--red); font-weight:600; } .tl-legend .muted { color:var(--faint); }

  /* chips (sector and form filters) */
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px; }
  .chip { background:transparent; color:var(--dim); border:1px solid var(--line); border-radius:999px; padding:5px 12px; font:500 13px var(--sans); cursor:pointer; transition:.15s; }
  .chip:hover { color:var(--text); border-color:var(--line2); }
  .chip.on { background:var(--text); color:var(--bg); border-color:var(--text); }

  /* filings list: aligned columns, fine rules */
  .list { position:relative; margin-top:10px; border:1px solid var(--line); border-radius:var(--r); overflow:hidden; background:var(--card); }
  .row { border-top:1px solid var(--line); transition:background .3s; } .row:first-of-type { border-top:none; }
  .line { all:unset; box-sizing:border-box; width:100%; display:grid; grid-template-columns:56px 56px minmax(0, 1fr) auto auto 18px; align-items:center; gap:14px; padding:11px 16px; cursor:pointer; }
  .line:hover { background:var(--card2); }
  .line:focus-visible { outline:2px solid var(--act); outline-offset:-2px; }
  .tick { font:700 14px var(--head); }
  .badge { font:600 11.5px var(--sans); padding:3px 0; border-radius:6px; text-align:center; border:1px solid; }
  .f10K { color:#8cc8ff; border-color:#2b4a6b; background:#122131; } .f10Q { color:#c3b5ff; border-color:#3e3768; background:#1b1830; }
  .f8K { color:#d5dbe3; border-color:#3a434e; background:#1a1f26; } .f4 { color:#9aa4b1; border-color:var(--line); background:transparent; }
  .what { min-width:0; font-weight:500; }
  .what small { display:block; color:var(--dim); font-weight:400; font-size:12.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .what small.green { color:var(--accent); } .what small.red { color:var(--red); } .what small.flag { color:var(--amber); }
  .new { background:var(--text); color:var(--bg); font-size:10.5px; font-weight:800; letter-spacing:.02em; padding:2px 7px; border-radius:5px; }
  .line > .new { grid-column:4; }
  .new.pop { animation:pop .5s ease 2; }
  .date { color:var(--dim); font-size:12.5px; font-variant-numeric:tabular-nums; white-space:nowrap; grid-column:5; }
  .chev { color:var(--faint); font-size:18px; transition:transform .2s; grid-column:6; } .row.expanded .chev { transform:rotate(90deg); color:var(--text); }
  .row.expanded { background:color-mix(in srgb, var(--card2) 60%, var(--card)); }
  .detail { display:none; padding:4px 16px 18px 142px; } .row.expanded .detail { display:block; }
  .open { display:inline-block; margin-top:12px; color:var(--link); font-size:13px; text-decoration:none; font-weight:500; }
  .open:hover { text-decoration:underline; }
  .empty { padding:30px; text-align:center; color:var(--dim); }

  /* inside an opened filing */
  .changes { display:grid; grid-template-columns:repeat(auto-fill, minmax(240px, 1fr)); gap:10px; }
  .change { background:var(--bg); border:1px solid var(--line); border-radius:10px; padding:12px; }
  .ch-head { display:flex; justify-content:space-between; align-items:center; }
  .tag { font-size:11px; font-weight:700; color:var(--amber); background:color-mix(in srgb, var(--amber) 12%, transparent); padding:2px 7px; border-radius:5px; }
  .tag.plain { color:var(--dim); background:var(--card2); }
  .pct { font-size:12px; font-weight:700; font-variant-numeric:tabular-nums; } .pct.up { color:var(--accent); } .pct.down { color:var(--red); }
  .change p { margin:8px 0 10px; font-size:14px; }
  .bns { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
  .bn { border-top:1px solid var(--line); padding-top:6px; } .bn span { display:block; font-size:11.5px; color:var(--dim); }
  .bn b { font-size:15px; font-variant-numeric:tabular-nums; } .bn small { display:block; color:var(--dim); font-size:11px; } .bn a { font-size:11px; color:var(--link); text-decoration:none; }
  .who { margin:6px 0 8px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th { text-align:left; color:var(--dim); font-weight:500; font-size:12px; padding:6px; border-bottom:1px solid var(--line2); }
  td { padding:7px 6px; border-top:1px solid var(--line); font-variant-numeric:tabular-nums; }
  .dot { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; background:var(--dim); }
  tr.buy .dot { background:var(--accent); } tr.sale .dot { background:var(--red); }
  .items { list-style:none; padding:0; margin:6px 0 0; } .items li { padding:7px 0; border-top:1px solid var(--line); font-size:14px; } .items li:first-child { border-top:none; }
  .items code { color:var(--dim); margin-right:10px; font-size:12px; } .items li.flag { color:var(--amber); }
  .items em { font-size:11px; font-style:normal; background:color-mix(in srgb, var(--amber) 12%, transparent); padding:1px 6px; border-radius:4px; margin-left:6px; }
  footer { margin-top:28px; padding-top:16px; border-top:1px solid var(--line); color:var(--faint); font-size:12px; }
  @media (max-width:860px) { .hero { grid-template-columns:1fr; align-items:start; } }
  @media (max-width:600px) {
    .stats { grid-template-columns:repeat(2, minmax(0, 1fr)); } .stat:nth-child(3) { border-left:0; } .stat:nth-child(n+3) { border-top:1px solid var(--line); }
    .line { grid-template-columns:48px 50px minmax(0, 1fr) auto 14px; gap:10px; padding:10px 12px; }
    .line > .new { grid-column:4; } .date { display:none; } .chev { grid-column:5; }
    .detail { padding:4px 12px 16px; }
  }

  /* the crawl stage */
  :root { --spider:#d7f542; --spider-tip:#ff5fa2; }
  .stage { display:grid; grid-template-columns:1.2fr 1fr; gap:12px; align-items:start; }
  .doc-wrap { border:1px solid var(--line); border-radius:var(--r); overflow:hidden; background:#050607; }
  .doc { position:relative; height:max(560px, calc(100vh - 190px)); overflow:hidden; background:#060708; transition:opacity .35s; }
  .doc.flip { opacity:0; }
  .doc-inner { position:relative; padding:42px 30px 60px 18px; color:#e9e9e9; font:11.5px/1.35 "Times New Roman", Georgia, serif; will-change:transform; }
  .cohead { text-align:center; font-weight:700; letter-spacing:.04em; margin-bottom:2px; }
  .sttl { text-align:center; font-weight:700; margin:16px auto 0; width:fit-content; padding:1px 6px; border-radius:2px; transition:.3s; }
  .sttl.hit { background:color-mix(in srgb, var(--spider) 85%, transparent); color:#111; }
  .ssub { text-align:center; color:#aaa; margin-bottom:8px; }
  .tr { display:grid; grid-template-columns:1fr 92px 92px; gap:8px; align-items:center; padding:4px 0; border-bottom:1px solid #2a2d31; }
  .tr.th { color:#ccc; font-weight:700; border-bottom:1px solid #777; } .tr.th .num { text-align:center; }
  .tr.item { grid-template-columns:90px 1fr; } .num.wide { text-align:left !important; }
  .tr:has(.wide):not(.item) { grid-template-columns:1fr 1.4fr; }
  .lab, .num { padding:1px 4px; border-radius:3px; transition:background .25s, box-shadow .25s, color .25s; }
  .num { text-align:right; font-variant-numeric:tabular-nums; }
  .tr.dim i, .para i { display:block; height:5px; border-radius:3px; background:#24272b; }
  .tr.dim .num i { width:60%; margin-left:auto; }
  .para { margin:10px 0; } .para i { margin:7px 0; background:#1d2023; }
  .foot { text-align:center; color:#bbb; margin:10px 0; }
  .lab.hit { box-shadow:0 0 0 1.5px var(--spider) inset; background:color-mix(in srgb, var(--spider) 22%, transparent); }
  .num.hit { box-shadow:0 0 0 1.5px var(--spider) inset; color:var(--spider); }
  .num.hit.pink { box-shadow:none; background:color-mix(in srgb, var(--spider-tip) 75%, transparent); color:#fff; }
  .gtag { position:absolute; transform:translateX(-50%); z-index:3; background:var(--spider); color:#0b0d10; font:800 15px/1 ui-monospace, Menlo, Consolas, monospace;
          padding:6px 10px; border-radius:7px; box-shadow:0 0 18px var(--spider); animation:pop .25s ease; transition:opacity .4s, transform .4s; white-space:nowrap; pointer-events:none; }
  .gtag.pink { background:var(--spider-tip); box-shadow:0 0 18px var(--spider-tip); color:#fff; }
  .gtag.out { opacity:0; transform:translateX(-50%) translateY(-8px); }
  @keyframes pop { from { transform:translateX(-50%) scale(.5); opacity:0; } }
  .callout { position:absolute; z-index:2; width:190px; background:#0b0d10; border:1.5px solid var(--spider); border-radius:8px; padding:7px 9px; box-shadow:0 0 14px color-mix(in srgb, var(--spider) 40%, transparent);
             font:11px/1.3 -apple-system, "Segoe UI", sans-serif; color:#ddd; animation:pop2 .3s ease; }
  .callout span { display:inline-block; font-size:9px; font-weight:800; letter-spacing:.06em; background:var(--spider); color:#111; padding:1px 5px; border-radius:3px; }
  .callout b { display:block; margin:4px 0 2px; color:#fff; font-size:12px; } .callout small { color:#999; }
  @keyframes pop2 { from { transform:scale(.8); opacity:0; } }
  #cv { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; z-index:4; }
  .rail { position:absolute; right:8px; top:10px; bottom:10px; width:4px; border-radius:2px; background:#1c1f23; z-index:5; }
  .rail b { position:absolute; left:-2px; width:8px; height:3px; border-radius:2px; background:#3a3f45; }
  .rail b.on { background:var(--spider); box-shadow:0 0 6px var(--spider); }
  .rail .thumb { position:absolute; left:-4px; width:12px; height:12px; margin-top:-6px; border-radius:50%; background:var(--spider); box-shadow:0 0 10px var(--spider); }
  .sbar { display:flex; flex-wrap:wrap; align-items:center; gap:6px; padding:9px 10px; border-top:1px solid #1c1f23; background:#0a0c0e; font:12px var(--sans); }
  .sb-name { background:#0f1a0a; border:1px solid var(--spider); color:var(--spider); border-radius:999px; padding:3px 10px; font-weight:700; }
  .sb-stat { color:var(--dim); } .sb-stat b { color:var(--text); font-weight:600; }
  .sbar button { background:#121417; color:#ccd3dc; border:1px solid #2a2d31; border-radius:7px; padding:4px 9px; font:inherit; cursor:pointer; }
  .sbar button:hover { color:var(--text); border-color:#4a5562; }
  .sbar button.on { border-color:var(--spider); color:var(--spider); }
  .live { color:#ff5f5f; font-weight:700; font-size:11px; } .live::before { content:"●"; margin-right:4px; animation:blink 1.2s infinite; }
  @keyframes blink { 50% { opacity:.3; } }
  .sbar .sw { width:22px; height:16px; padding:0 !important; margin:0; vertical-align:middle; } .sbar .sw i { display:block; height:100%; border-radius:4px; }
  .spacer { flex:1; }
  /* upload + find */
  .upl { display:grid; grid-template-columns:1fr 1.3fr; gap:12px; }
  .drop { position:relative; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:3px; text-align:center; min-height:190px;
          border:1.5px dashed var(--line2); border-radius:var(--r); background:var(--card); cursor:pointer; padding:16px; transition:.2s; }
  .drop:hover, .drop.over { border-color:var(--text); background:var(--card2); }
  .drop input { position:absolute; inset:0; opacity:0; cursor:pointer; }
  .dicon { font-size:26px; color:var(--spider); } .drop b { font-size:15px; word-break:break-all; } .drop span { color:var(--dim); font-size:13px; } .drop small { color:var(--dim); font-size:11px; margin-top:6px; }
  .find { background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:14px 16px; }
  .fh { font-weight:700; margin-bottom:6px; } .fh span { color:var(--dim); font-weight:400; font-size:12px; margin-left:6px; }
  .find textarea { width:100%; resize:vertical; background:var(--bg); color:var(--text); border:1px solid var(--line2); border-radius:8px; padding:8px 10px; font:13px/1.4 inherit; font-family:inherit; }
  .find textarea:focus { outline:none; border-color:var(--act); }
  .qchips { display:flex; flex-wrap:wrap; gap:6px; margin:8px 0 4px; }
  .qchip { background:transparent; color:var(--text); border:1px solid #3a4048; border-radius:7px; padding:3px 9px; font:inherit; font-size:12px; cursor:pointer; }
  .qchip:hover { border-color:var(--act); }
  .find small { color:var(--dim); font-size:12px; }
  .runrow { display:flex; flex-wrap:wrap; align-items:center; gap:10px; margin-top:10px; }
  #runBtn { background:var(--text); color:var(--bg); border:0; border-radius:8px; padding:9px 18px; font:700 14px inherit; font-family:inherit; cursor:pointer; }
  #uplMsg { font-size:12.5px; color:var(--dim); } #uplMsg.bad { color:#ff7b72; } #uplMsg.ok { color:var(--accent); }
  /* a page break in the real document: a rule with the page number, lit as the spider passes */
  .pgmark { display:flex; align-items:center; gap:10px; margin:18px 0 6px; font:600 10.5px var(--sans); letter-spacing:.05em; color:#5d636b; transition:color .3s; }
  .pgmark::before, .pgmark::after { content:""; flex:1; height:1px; background:#24272b; transition:background .3s; }
  .pgmark.hit { color:var(--spider); } .pgmark.hit::before, .pgmark.hit::after { background:color-mix(in srgb, var(--spider) 45%, transparent); }
  /* real table lines: words on the left, the filing's numbers in up to four right-aligned columns */
  .tr.d4 { grid-template-columns:minmax(0, 1fr) repeat(4, 74px); gap:6px; }
  .tr.ctx { color:#8c8f94; border-bottom-color:#1b1e21; } .tr.ctx .num { color:#9a9ea4; }
  .ssub.ask { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin-bottom:4px; }
  @media (max-width:560px) { .tr.d4 { grid-template-columns:minmax(0, 1fr) repeat(2, 62px); } .tr.d4 > :nth-child(n+4) { display:none; } }
  /* the strip across the top of the document: what it is, and which page the spider is on */
  .doc-top { position:absolute; z-index:3; top:0; left:0; right:0; display:flex; align-items:baseline; gap:10px; padding:9px 100px 8px 18px;
             background:linear-gradient(#060708 70%, rgba(6,7,8,0)); font:12px var(--sans); color:#8c8f94; pointer-events:none; white-space:nowrap; overflow:hidden; }
  .doc-top b { color:#e9e9e9; font-weight:700; } .doc-top .pg { margin-left:auto; color:var(--spider); font-weight:600; font-variant-numeric:tabular-nums; }
  .doc-top:empty { display:none; }
  .gapmark { text-align:center; color:#444; letter-spacing:.3em; margin:6px 0; }
  .tline { color:#8c8f94; padding:3px 0; border-bottom:1px solid #1b1e21; }
  .num.txt { display:inline; text-align:left; color:#ddd; }
  @media (max-width:760px) { .upl { grid-template-columns:1fr; } .drop { min-height:130px; } }
  /* popped-out crawler */
  .stage.popped { grid-template-columns:1fr; }
  .stage.popped .report { max-height:none; min-height:72vh; padding:22px 28px; font-size:14px; }
  .stage.popped #rpRows, .stage.popped #rpObs { display:grid; grid-template-columns:repeat(auto-fill, minmax(360px, 1fr)); gap:2px 28px; align-items:start; }
  .stage.popped #rpObs > h4, .stage.popped #rpObs > .rp-note { grid-column:1 / -1; }
  .pop-note { display:flex; justify-content:space-between; align-items:center; gap:10px; background:var(--card); border:1px dashed var(--line2); border-radius:var(--r); padding:10px 14px; color:var(--dim); font-size:13px; }
  .pop-note[hidden] { display:none; }
  .pop-note button { background:var(--spider); color:#0b0d10; border:0; border-radius:7px; padding:6px 12px; font:700 13px inherit; font-family:inherit; cursor:pointer; }
  body.popwin { margin:0; background:#050607; overflow:hidden; }
  body.popwin .doc-wrap { height:100vh; display:flex; flex-direction:column; border:0; border-radius:0; }
  body.popwin .doc { flex:1; height:auto; }
  /* the report, on paper like the video */
  .report { background:#f4f1e6; color:#222; border-radius:var(--r); padding:16px 18px; min-height:300px; max-height:max(620px, calc(100vh - 140px)); overflow:auto; font:13px/1.4 Georgia, "Times New Roman", serif; }
  .rp-top { display:flex; justify-content:space-between; align-items:baseline; border-bottom:1px solid #cfc9b6; padding-bottom:6px; }
  .brand { font:700 15px -apple-system, "Segoe UI", sans-serif; } .brand em { color:#2f7d4a; font-style:normal; }
  .rp-kind { font:11px ui-monospace, Menlo, monospace; letter-spacing:.12em; color:#2f7d4a; }
  .report h3 { margin:12px 0 2px; font-size:22px; } .report h3 small { font-size:12px; color:#2f7d4a; font-weight:400; }
  .rp-meta { color:#666; font-size:12px; }
  .rp-cov { margin:10px 0; background:#ebe6d6; border-radius:6px; padding:6px 9px; font-size:12px; color:#444; }
  .report h4 { color:#2f7d4a; font-size:17px; font-weight:400; margin:14px 0 6px; }
  .rp-row { padding:6px 0 8px; animation:land .35s ease; } .rp-row b { font-size:14px; }
  .rp-chg { margin:4px 0 2px; background:#ebe6d6; border-radius:4px; padding:4px 8px; font-size:12px; color:#444; }
  .rp-chg .up { color:#1f7a3a; font-weight:700; } .rp-chg .down { color:#b3261e; font-weight:700; }
  .rp-row small { display:block; color:#8a8573; font-size:11px; }
  .rp-quote { margin:6px 0 4px; padding:6px 10px; border-left:3px solid #cfc9b6; background:#ebe6d6; border-radius:0 4px 4px 0;
              font:12px/1.4 ui-monospace, Menlo, Consolas, monospace; color:#3a372e; word-break:break-word; }
  .rp-quote cite { display:block; font:11px -apple-system, "Segoe UI", sans-serif; color:#8a8573; margin-top:3px; font-style:normal; }
  .vok { color:#1f7a3a; font-weight:600; } .vno { color:#b3261e; font-weight:600; }
  .rp-note { font-size:11.5px; color:#7a7563; margin:-2px 0 6px; }
  .rp-ob { border-left:3px solid #2f7d4a; padding:4px 0 6px 10px; margin:6px 0; animation:land .35s ease; }
  .rp-ob span { font:800 9px -apple-system, sans-serif; letter-spacing:.06em; background:#2f7d4a; color:#fff; padding:1px 5px; border-radius:3px; }
  .rp-ob b { display:block; margin-top:3px; } .rp-ob small { color:#6b6656; }
  @keyframes land { from { transform:translateY(-6px); opacity:0; } }
  .chip-fly { position:fixed; z-index:50; left:0; top:0; color:#0b0d10; font:800 12px/1 ui-monospace, Menlo, monospace; padding:6px 9px; border-radius:7px;
              pointer-events:none; box-shadow:0 0 16px rgba(215,245,66,.5); transition:transform .75s cubic-bezier(.5,0,.25,1), opacity .25s; white-space:nowrap; }
  .row.scan { background:color-mix(in srgb, var(--spider) 8%, var(--card)); box-shadow:inset 3px 0 0 var(--spider); } .row.scan .tick { color:var(--spider); }
  @media (max-width:760px) { .stage { grid-template-columns:1fr; } .doc { height:460px; } .report { max-height:none; } }

__FINDINGS_CSS__
__SETTINGS_CSS__
</style></head>
<body><div class="wrap">
  <header class="top">
    <div class="brand-row"><div class="logo"><span class="logo-mark" aria-hidden="true"></span>Crawler</div><div class="top-right"><div class="meta">__UPDATED__</div>__SETTINGS_BTN__</div></div>
    <div class="hero">
      <div><h1>__HEADLINE__</h1>
        <p class="lede">From SEC filings, insider trades and public market data. Each finding says what happened and how strong the signal is, never why or what to do.</p></div>
      <div class="stats">
        <button type="button" class="stat hl" data-go="high" title="Show the high-strength findings"><b>__NHIGH__</b><span>High-strength findings</span></button>
        <button type="button" class="stat" data-go="companies" title="Go to the companies"><b>__NCOS__</b><span>Companies watched</span></button>
        <button type="button" class="stat" data-go="filings" title="Go to the filings"><b>__NFILINGS__</b><span>Filings read</span></button>
        <button type="button" class="stat" data-go="new" title="Show only the filings new this check"><b>__NNEW__</b><span>New this check</span></button>
      </div>
    </div>
  </header>
  <div class="filterbar">
    <nav class="jump" aria-label="Sections"><a href="#findings">Findings</a><a href="#stageWrap">Live crawl</a><a href="#readDoc">Read a document</a><a href="#companies">Companies</a><a href="#filingsSec">Filings</a></nav>
    <div class="chips"><span class="fb-label">Sector</span>__CHIPS__</div>
  </div>

  <div id="blocks">   <!-- each .blk is one section; Settings can hide them or change their order -->
  <div class="blk" data-blk="findings">
  __FINDINGS__
  </div>

  <div class="blk" data-blk="crawl">
  <div id="stageWrap">
  <div class="sec-h"><h2>Live crawl</h2><p>Watch the crawler read the filings behind the findings, number by number.</p></div>
  <div class="stage">
    <div class="doc-wrap">
      <div class="doc" id="doc"><div class="doc-inner" id="docInner"></div><div class="doc-top" id="docTop" aria-live="off"></div><canvas id="cv"></canvas>
        <div class="rail" id="rail"><div class="thumb" id="railThumb"></div></div></div>
      <div class="sbar">
        <span class="sb-name" id="sbName"></span><span class="sb-stat"><b id="sbFig">0 figures</b></span><span class="sb-stat"><b id="sbObs">0 observations</b></span>
        <span class="spacer"></span>
        <button id="sbPause">Pause</button>
        <button class="sp" data-s="0.5">0.5x</button><button class="sp on" data-s="1">1x</button><button class="sp" data-s="2">2x</button><button class="sp" data-s="4">4x</button>
        <button id="sbSkip">Next ›</button><button id="sbPop" title="Open the crawler in its own window" aria-label="Open the crawler in its own window">⧉</button><span class="live">LIVE</span>
        <button class="sw on" data-c="lime" title="Original lime + pink"><i style="background:linear-gradient(90deg,#d7f542 60%,#ff5fa2 0)"></i></button>
        <button class="sw" data-c="violet" title="Electric violet"><i style="background:linear-gradient(90deg,#b48cff 60%,#4de1ff 0)"></i></button>
        <button class="sw" data-c="cyan" title="Ice cyan"><i style="background:linear-gradient(90deg,#5ef0ff 60%,#ff6fd8 0)"></i></button>
        <button class="sw" data-c="ember" title="Ember"><i style="background:linear-gradient(90deg,#ff9d3c 60%,#ffe14d 0)"></i></button>
      </div>
    </div>
    <div class="pop-note" id="popNote" hidden><span>The crawler is running in its own window.</span><button id="popBack">Bring it back</button></div>
    <div class="report" id="rep"></div>
  </div>
  </div>
  </div>

  <div class="blk" data-blk="read">
  <div class="sec-h" id="readDoc"><h2>Read a document</h2><p>Drop in any filing and the crawler reads it here, in your browser.</p></div>
  <div class="upl">
    <label class="drop" id="drop"><input type="file" id="file" accept=".pdf,.htm,.html,.xhtml,.txt">
      <span class="dicon">⇪</span><b>Drop a filing here</b><span>or tap to pick one</span>
      <small>PDF, HTML or text. It's read in your browser and never uploaded anywhere.</small></label>
    <div class="find">
      <div class="fh">Find <span>optional</span></div>
      <textarea id="findBox" rows="4" placeholder="One per line, for example:&#10;revenue&#10;share repurchases&#10;how much cash"></textarea>
      <div class="qchips"><button class="qchip" data-w="revenue">+ Revenue</button><button class="qchip" data-w="net income">+ Net income</button>
        <button class="qchip" data-w="diluted eps">+ Diluted EPS</button><button class="qchip" data-w="cash">+ Cash</button>
        <button class="qchip" data-w="share repurchases">+ Share repurchases</button><button class="qchip" data-w="debt">+ Debt</button></div>
      <small>Leave it empty and the spider reads the main line items it can find.</small>
      <div class="runrow"><button id="runBtn">Run the crawler</button><span id="uplMsg"></span></div>
    </div>
  </div>
  </div>

  <div class="blk" data-blk="companies">
  <div class="sec-h" id="companies"><h2>Your companies</h2><p>Insider buys and sales over the last year, and when each company's next report is due. Click a card to filter.</p></div>
  <div class="cos" id="cos">__CARDS__</div>
  </div>

  <div class="blk" data-blk="filings">
  <div class="sec-h" id="filingsSec"><h2>Filings</h2><p>Everything the crawler saved, newest first. Open one to see what it said.</p></div>
  <div class="ftools"><input type="search" id="fq" placeholder="Search filings by ticker, company or words" aria-label="Search filings"><span id="fCount" aria-live="polite"></span>
    <button type="button" class="newonly" id="newOnly" hidden>Only new filings <span aria-hidden="true">×</span></button></div>
  <div class="chips">__FORMCHIPS__</div>
  <div class="list" id="list">
    __ROWS__
    <div class="empty" id="none" hidden>Nothing matches those filters.</div>
  </div>
  <div class="fmore"><button id="rowMore" hidden></button></div>
  </div>
  </div>
  <footer>Data from SEC EDGAR, FINRA and GDELT. Open a filing for details, or use "source" to check a number on SEC.gov. Deadlines are estimates. Not investment advice.</footer>
</div>
__SETTINGS_PANEL__
<script>
  let t = "ALL", f = "ALL", sct = "ALL", q = "", newOnly = false;   // ticker, form type, sector, search words, only new filings
  // Pop-out windows: a section moved into its own window leaves this document, but the filters, counts and
  // controls should keep finding it. So every lookup also searches the open pop-out windows.
  const POPWINS = new Set();
  const popDocs = () => [...POPWINS].filter(w => !w.closed).map(w => w.document);
  const _byId = document.getElementById.bind(document), _qs = document.querySelector.bind(document);
  document.getElementById = id => _byId(id) || popDocs().map(d => d.getElementById(id)).find(Boolean) || null;
  document.querySelector = sel => _qs(sel) || popDocs().map(d => d.querySelector(sel)).find(Boolean) || null;
  const $$ = s => [document, ...popDocs()].flatMap(d => [...d.querySelectorAll(s)]);
  // the sector filter can also be "PINNED": only the companies you starred (saved in Settings)
  const PINS = new Set(SETTINGS.pins || []);
  const sectorOk = (s, tk) => sct === "ALL" || (sct === "PINNED" ? PINS.has(tk) : s === sct);
  // the filings list is long (over a thousand rows), so it shows one page at a time
  const pageSize = () => +SETTINGS.rows || Infinity;
  let rowLimit = pageSize();
  const coName = {};
  $$(".co").forEach(c => coName[c.dataset.t] = (c.querySelector(".co-top span") || {}).textContent || "");
  // what the search box matches: ticker, company name, form and the one-line summary
  $$(".row").forEach(r => r.isNew = !!r.querySelector(".new"));
  $$(".row").forEach(r => r.q = (r.dataset.t + " " + (coName[r.dataset.t] || "") + " " + [...r.querySelectorAll(".line span, .line small")].map(x => x.textContent).join(" ")).toLowerCase());
  function apply() {
    let shown = 0, match = 0;
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    $$(".row").forEach(r => {
      const ok = (t === "ALL" || r.dataset.t === t) && (f === "ALL" || r.dataset.f === f) && sectorOk(r.dataset.s, r.dataset.t)
                 && words.every(w => r.q.includes(w)) && (!newOnly || r.isNew);
      if (ok) match++;
      r.matched = ok;
      const show = ok && match <= rowLimit;
      r.style.display = show ? "" : "none"; if (show) shown++;
    });
    drawMonths();
    document.getElementById("none").hidden = match > 0;
    document.getElementById("fCount").textContent = match ? `Showing ${shown.toLocaleString()} of ${match.toLocaleString()}` : "0 filings match";
    const more = document.getElementById("rowMore");
    more.hidden = shown >= match;
    more.textContent = `Show ${Math.min(pageSize(), match - shown).toLocaleString()} more`;
    $$(".co").forEach(c => { c.classList.toggle("on", c.dataset.t === t); c.style.display = sectorOk(c.dataset.s, c.dataset.t) ? "" : "none"; });
    if (typeof filterFindings === "function") filterFindings();   // the sector and company filters scope the findings too
  }
  // a heading above each month of filings, with how many filings in that month match the filters
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function drawMonths() {
    const list = document.getElementById("list");
    list.querySelectorAll(".grp").forEach(g => g.remove());
    const rows = [...list.querySelectorAll(".row")];
    const matched = {};   // month -> matching filings, counting ones past the current page too
    rows.forEach(r => { if (r.matched) matched[r.dataset.d] = (matched[r.dataset.d] || 0) + 1; });
    let last = null;
    rows.forEach(r => {
      if (r.style.display === "none" || r.dataset.d === last) return;
      last = r.dataset.d;
      const [y, m] = last.split("-"), n = matched[last];
      const g = document.createElement("div");
      g.className = "grp";
      g.innerHTML = `<b>${MONTHS[+m - 1]} ${y}</b><span>${n} filing${n === 1 ? "" : "s"}</span>`;
      r.before(g);
    });
  }
  function setChip(group, val) {
    $$(".chip[data-" + group + "]").forEach(x => x.classList.toggle("on", x.dataset[group] === val));
    if (group === "t") t = val; else if (group === "s") { sct = val; t = "ALL"; } else f = val;
    rowLimit = pageSize();   // a new filter starts again from the first page
    apply();
  }
  $$(".chip").forEach(c => c.onclick = () => c.dataset.s !== undefined ? setChip("s", c.dataset.s) : setChip("f", c.dataset.f));
  $$(".co").forEach(c => c.onclick = () => setChip("t", t === c.dataset.t ? "ALL" : c.dataset.t));
  $$(".line").forEach(b => b.onclick = () => b.parentElement.classList.toggle("expanded"));
  document.getElementById("rowMore").onclick = () => { rowLimit += pageSize(); apply(); };
  let qTimer;   // wait for a short pause in typing before filtering 1,000+ rows
  document.getElementById("fq").addEventListener("input", ev => { clearTimeout(qTimer); qTimer = setTimeout(() => { q = ev.target.value; rowLimit = pageSize(); apply(); }, 120); });

  // ---- the crawler: a neon spider that reads each filing and builds the report ----
  const STAGE = __STAGE__;
  const docEl = document.getElementById("doc"), inner = document.getElementById("docInner");
  const cv = document.getElementById("cv"), ctx = cv.getContext("2d");
  const rail = document.getElementById("rail"), thumb = document.getElementById("railThumb");
  const sbName = document.getElementById("sbName"), sbFig = document.getElementById("sbFig"), sbObs = document.getElementById("sbObs");
  const rep = document.getElementById("rep");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const COLORS = {
    lime:   { leg: "#d7f542", tip: "#ff5fa2", glow: "rgba(215,245,66,.55)" },
    violet: { leg: "#b48cff", tip: "#4de1ff", glow: "rgba(180,140,255,.55)" },
    cyan:   { leg: "#5ef0ff", tip: "#ff6fd8", glow: "rgba(94,240,255,.5)" },
    ember:  { leg: "#ff9d3c", tip: "#ffe14d", glow: "rgba(255,157,60,.5)" },
  };
  let C = COLORS.lime;

  let W = 0, H = 0, item = null, idx = -1, targets = [], scroll = 0, maxScroll = 0;
  let body = { x: 0, y: 0 }, legs = [], tethers = [], speed = 1, paused = false;
  let calloutEnd = {};
  let mode = "read", grab = null, clock = 0, doneAt = 0, figs = 0, obs = 0, last = 0;

  function size() {
    const r = docEl.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    W = r.width; H = r.height; cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  // ---------- the filing page ----------
  const filler = (n, seed, cols = 2) => {
    let h = "";
    for (let k = 0; k < n; k++) {
      const w = 28 + ((seed * 7 + k * 13) % 34);
      h += `<div class="tr dim"><span class="lab"><i style="width:${w}%"></i></span>${"<span class='num'><i></i></span>".repeat(cols)}</div>`;
    }
    return h;
  };
  const para = (n, seed) => { let h = '<div class="para">'; for (let k = 0; k < n; k++) h += `<i style="width:${70 + ((seed + k * 17) % 28)}%"></i>`; return h + "</div>"; };

  // the words of a table line, and the numbers at its end (up to four); null if it isn't a table line
  const NUMTOK = /^(\(?\$?\d[\d,]*(\.\d+)?\)?%?|—|–)$/;
  function splitRow(text) {
    const toks = text.split(" "), nums = [];
    while (toks.length > 1 && NUMTOK.test(toks[toks.length - 1])) nums.unshift(toks.pop());
    const label = toks.join(" ");
    return nums.length && nums.length <= 4 && /[a-z]{3}/i.test(label) && nums.some(n => /\d/.test(n)) ? { label, nums } : null;
  }
  // the strip across the top of the page: what's being read, and (for real documents) which page the spider is on
  let pageMarks = [], shownPage = null;
  function drawDocTop(it) {
    const top = document.getElementById("docTop");
    const what = it.kind === "doc" && !it.sec ? "Your document" : it.form === "4" ? "Form 4" : "Form " + it.form;
    top.innerHTML = `<b>${esc(it.ticker === "DOC" ? it.company : it.ticker)}</b><span>${esc(what)}, ${it.sec ? "filed " : ""}${esc(it.date)}</span>`
      + (it.pages ? `<span class="pg" id="docPage"></span>` : "");
    shownPage = null;
  }
  function updPage() {
    const el = document.getElementById("docPage");
    if (!el || !pageMarks.length) return;
    const look = scroll + body.y;   // where the spider is, in page coordinates
    let pg = pageMarks[0].page;
    pageMarks.forEach(m => { if (m.y <= look) pg = m.page; });
    if (pg !== shownPage) { shownPage = pg; el.textContent = `Page ${pg} of ${item.pages}`; }
  }

  function buildDoc(it) {
    drawDocTop(it);
    let h = `<div class="cohead">${esc(it.company.toUpperCase())}</div>`;
    if (it.kind === "fin") {
      const row = (r, sec) => `<div class="tr"><span class="lab" data-k="${esc(r.label)}">${esc(r.label)}</span>
        <span class="num" data-k="${esc(r.label)}" data-v="now">${esc(r.now)}</span>
        <span class="num" data-k="${esc(r.label)}" data-v="before">${esc(r.before || "—")}</span></div>`;
      h += `<div class="sttl" data-h>Condensed Consolidated Statements of Operations</div><div class="ssub">(Unaudited)</div>
        <div class="tr th"><span class="lab"></span><span class="num">${esc(it.periodNow)}</span><span class="num">${esc(it.periodBefore)}</span></div>`;
      h += filler(2, 1);
      it.flows.forEach((r, i) => { h += row(r) + filler(1 + (i % 2), i + 3); });
      h += `<div class="foot">See accompanying Notes to Condensed Consolidated Financial Statements.</div>${para(4, 2)}`;
      if (it.instants.length) {
        h += `<div class="sttl" data-h>Condensed Consolidated Balance Sheets</div><div class="ssub">(Unaudited)</div>
          <div class="tr th"><span class="lab"></span><span class="num">${esc(it.instNow)}</span><span class="num">${esc(it.instBefore)}</span></div>`;
        h += filler(2, 5);
        it.instants.forEach((r, i) => { h += row(r) + filler(2, i + 9); });
      }
      h += `<div class="sttl" data-h>Notes to Condensed Consolidated Financial Statements</div>` + para(6, 4) + para(5, 8);
    } else if (it.kind === "f4") {
      h += `<div class="sttl" data-h>Form 4 · Statement of Changes in Beneficial Ownership</div>
        <div class="tr"><span class="lab">Reporting person</span><span class="num wide" data-k="owner">${esc(it.owner)}</span></div>
        <div class="tr"><span class="lab">Relationship</span><span class="num wide" data-k="role">${esc(it.role || "—")}</span></div>
        ${para(3, 3)}<div class="sttl" data-h>Table I · Non-Derivative Securities Acquired, Disposed of, or Owned</div>
        <div class="tr th"><span class="lab">Transaction</span><span class="num">Shares</span><span class="num">Price</span></div>`;
      it.txs.forEach((t, i) => {
        h += `<div class="tr"><span class="lab" data-k="tx${i}">${esc(t.date)} · ${esc(t.label)}</span>
          <span class="num" data-k="tx${i}" data-v="now">${esc(t.shares)}</span><span class="num" data-k="tx${i}" data-v="before">${esc(t.price || "—")}</span></div>` + filler(1, i);
      });
      h += para(5, 6) + `<div class="sttl" data-h>Explanation of Responses</div>` + para(7, 9);
    } else if (it.kind === "doc") {
      const ask = "Looking for: " + it.asked.join(", ");
      h = `<div class="cohead">${esc(it.company)}</div><div class="ssub ask" title="${esc(ask)}">${esc(ask)}</div>`;
      it.view.forEach(v => {
        if (v.type === "page") h += `<div class="pgmark" data-h data-p="${v.page}">Page ${v.page}</div>`;
        else if (v.type === "gap") h += `<div class="gapmark">· · ·</div>`;
        else if (v.type === "part") h += `<div class="sttl" data-h>${esc(v.label)}</div>`;   // press release, risk factors, red flags
        else if (v.type === "ctx") {
          const r = splitRow(v.text);   // a table line gets its numbers in columns, like the filing lays them out
          h += r ? `<div class="tr d4 ctx"><span class="lab">${esc(r.label)}</span>${r.nums.map(n => `<span class="num">${esc(n)}</span>`).join("")}${"<span></span>".repeat(4 - r.nums.length)}</div>`
                 : `<div class="tline">${esc(v.text)}</div>`;
        }
        else if (v.h.nums.length) h += `<div class="tr d4"><span class="lab" data-k="${v.h.k}">${esc(v.h.label)}</span>
            <span class="num" data-k="${v.h.k}" data-v="now">${esc(v.h.nums[0])}</span>${v.h.nums[1] ? `<span class="num" data-k="${v.h.k}" data-v="before">${esc(v.h.nums[1])}</span>` : "<span></span>"}<span></span><span></span></div>`;
        else h += `<div class="tline hitline"><span class="num txt" data-k="${v.h.k}" data-v="now">${esc(v.h.line || v.h.snippet)}</span></div>`;   // the line exactly as it is in the filing
      });
    } else {
      h += `<div class="sttl" data-h>Form 8-K · Current Report</div>` + para(4, 1);
      it.items.forEach((t, i) => {
        h += `<div class="tr item"><span class="lab" data-k="it${i}">Item ${esc(t.code)}</span><span class="num wide" data-k="it${i}" data-v="now">${esc(t.name)}</span></div>` + para(3, i + 2);
      });
      h += `<div class="sttl" data-h>Signatures</div>` + para(4, 7);
    }
    inner.innerHTML = h;
    inner.style.transform = "translateY(0)";

    // reading targets, top to bottom, in page coordinates
    const base = inner.getBoundingClientRect();
    const box = el => { const r = el.getBoundingClientRect(); return { x: r.left - base.left + r.width / 2, y: r.top - base.top + r.height / 2 }; };
    const keys = [...new Set([...inner.querySelectorAll(".num[data-k]")].map(e => e.dataset.k))];
    targets = keys.map(k => {
      const now = inner.querySelector(`.num[data-k="${k}"][data-v="now"]`) || inner.querySelector(`.num[data-k="${k}"]`);
      const bef = inner.querySelector(`.num[data-k="${k}"][data-v="before"]`);
      const lab = inner.querySelector(`.lab[data-k="${k}"]`);
      return { k, now, bef, lab, p: box(now), pb: bef && box(bef), pl: lab && box(lab), done: false };
    }).sort((a, b) => a.p.y - b.p.y);
    targets.heads = [...inner.querySelectorAll("[data-h]")].map(el => ({ el, p: box(el), done: false }));
    pageMarks = [...inner.querySelectorAll(".pgmark[data-p]")].map(el => ({ y: box(el).y, page: +el.dataset.p }));
    maxScroll = Math.max(0, inner.scrollHeight - H + 40);

    rail.querySelectorAll("b").forEach(b => b.remove());
    targets.forEach(t => { const b = document.createElement("b"); b.style.top = (t.p.y / inner.scrollHeight * 100) + "%"; rail.appendChild(b); t.mark = b; });
  }

  // ---------- the report ----------
  function startReport(it) {
    const kind = it.form === "4" ? "Insider trade"
      : (it.kind === "fin" || (it.sec && it.form !== "8-K")) ? (it.form === "10-K" ? "Annual report" : "Quarterly report")
      : it.kind === "f4" ? "Insider trade" : it.sec ? "Current report" : it.kind === "doc" ? "Document report" : "Current report";
    rep.innerHTML = `<div class="rp-top"><span class="brand">Crawler <em>↗</em></span><span class="rp-kind">${esc(kind.toUpperCase())}</span></div>
      <h3>${esc(it.company)} <small>${it.kind === "doc" && !it.sec ? "" : esc(it.ticker)}</small></h3>
      <div class="rp-meta">${it.sec ? `${esc(it.form === "4" ? "Form 4" : it.form)} · filed ${esc(it.date)} · ${it.pages} page${it.pages === 1 ? "" : "s"} · read from the filing on SEC.gov`
        : it.kind === "doc" ? `Your document · ${it.pages} pages · read ${esc(it.date)} · looking for ${esc(it.words.length ? it.words.join(", ") : "the main line items")}`
        : `${esc(it.form === "4" ? "Form 4" : it.form)} · filed ${esc(it.date)}${it.periodNow ? " · period ended " + esc(it.periodNow) : ""}`}</div>
      <div class="rp-cov" id="rpCov">Reading… 0 figures</div>
      <h4>${esc(kind)}</h4><div id="rpRows"></div><div id="rpObs"></div>`;
  }
  function addRow(t) {
    const it = item, rows = document.getElementById("rpRows"), d = document.createElement("div");
    d.className = "rp-row";
    if (it.kind === "fin") {
      const r = [...it.flows, ...it.instants].find(r => r.label === t.k);
      d.innerHTML = `<b>${esc(r.label)}: ${esc(r.now)}</b>` + (r.pct ? `<div class="rp-chg">Change vs ${esc(r.instant ? "as of " + it.instBefore : it.periodBefore)}: <span class="${r.up ? "up" : "down"}">${esc(r.pct)}</span></div>` : "")
        + `<small>Reported figure, from the company's tagged data in this filing.</small>`;
    } else if (it.kind === "f4") {
      if (t.k === "owner") d.innerHTML = `<b>Insider: ${esc(it.owner)}</b>`;
      else if (t.k === "role") d.innerHTML = `<b>Role: ${esc(it.role || "—")}</b>`;
      else { const x = it.txs[+t.k.slice(2)]; d.innerHTML = `<b>${esc(x.label)}: ${esc(x.shares)} shares${x.price ? " at " + esc(x.price) : ""}</b>${x.value ? `<div class="rp-chg">Total value: <span class="${x.kind === "buy" ? "up" : x.kind === "sale" ? "down" : ""}">${esc(x.value)}</span></div>` : ""}<small>${esc(x.date)}</small>`; }
    } else if (it.kind === "doc") {
      const x = it.hits.find(h => h.k === t.k);
      // show the actual line from the document, where it is, and whether it matches the reported number
      const f4 = it.form === "4";   // a Form 4 row is checked against the trade data in the same filing
      const check = x.checkable ? (x.verified ? `<span class="vok">✓ ${f4 ? "Shares and price match the filing's trade data" : `Matches the number ${esc(it.ticker)} reported to the SEC`}</span>`
                                              : `<span class="vno">${f4 ? "Shares found, but the price didn't match the filing's trade data. Double-check it." : "Couldn't match this to the reported number. Double-check it."}</span>`) : "";
      d.innerHTML = `<b>${esc(x.nums.length ? (f4 ? `${x.word}: ${x.nums[0]} shares${x.nums[1] ? " at " + x.nums[1] : ""}` : x.label + ": " + x.nums[0]) : x.word)}</b>`
        + `<blockquote class="rp-quote">${esc(x.nums.length ? (x.line || x.label + " " + x.nums.join(" ")) : x.snippet)}<cite>p. ${x.page}</cite></blockquote>`
        + (check ? `<small>${check}</small>` : "") + (it.sec ? "" : `<small>You asked for "${esc(x.word)}"</small>`);
    } else {
      const x = it.items[+t.k.slice(2)];
      d.innerHTML = `<b>Item ${esc(x.code)}: ${esc(x.name)}</b>${x.flag ? `<div class="rp-chg"><span class="down">Worth a closer look</span></div>` : ""}`;
    }
    rows.appendChild(d);
    rep.scrollTo({ top: rows.offsetTop + rows.offsetHeight - rep.clientHeight + 60, behavior: "smooth" });
    if (mode !== "done") document.getElementById("rpCov").textContent = `Reading… ${figs} figure${figs === 1 ? "" : "s"}`;
  }
  function addObs(o) {
    const box = document.getElementById("rpObs");
    if (!box.children.length) box.insertAdjacentHTML("beforeend", "<h4>Findings</h4>" + (item.kind === "doc" && !item.sec ? '<div class="rp-note">Compares the first two number columns on each line. Check the filing\'s column headers to see which periods they are.</div>' : ""));
    box.insertAdjacentHTML("beforeend", `<div class="rp-ob"><span>OBSERVATION</span><b>${esc(o.text)}</b><small>${esc(o.detail)}</small></div>`);
  }

  // ---------- spider legs ----------
  const LEGS = 10, L1 = 66, L2 = 78;
  function initLegs() {
    legs = [];
    for (let i = 0; i < LEGS; i++) {
      const side = i < 5 ? -1 : 1, j = i % 5;
      const a = side < 0 ? Math.PI + (-.95 + j * .48) * -1 : (-.95 + j * .48);   // fan out left and right
      const reach = 100 + (j === 0 || j === 4 ? 22 : 0);
      const f = { x: body.x + Math.cos(a) * reach, y: body.y + scroll + Math.sin(a) * reach };
      legs.push({ a, reach, foot: { ...f }, from: { ...f }, to: { ...f }, t: 1, group: (i + j) % 2 });
    }
  }
  function stepLegs(dt) {
    const moving = legs.some(l => l.t < 1);
    for (const l of legs) {
      if (l.t < 1) {
        l.t = Math.min(1, l.t + dt * 7);
        const e = l.t < .5 ? 2 * l.t * l.t : 1 - Math.pow(-2 * l.t + 2, 2) / 2;
        l.foot.x = l.from.x + (l.to.x - l.from.x) * e; l.foot.y = l.from.y + (l.to.y - l.from.y) * e;
        continue;
      }
      const rx = body.x + Math.cos(l.a) * l.reach, ry = body.y + scroll + Math.sin(l.a) * l.reach;
      const d = Math.hypot(l.foot.x - rx, l.foot.y - ry);
      const otherSetMoving = legs.some(o => o !== l && o.t < 1 && o.group !== l.group);   // alternate legs, like a real walk
      if ((d > 42 && !otherSetMoving) || d > 85) {
        l.from = { ...l.foot }; l.to = { x: rx + (rx - l.foot.x) * .3, y: ry + (ry - l.foot.y) * .35 }; l.t = 0;
      }
    }
    return moving;
  }
  function knee(h, f, side) {
    const dx = f.x - h.x, dy = f.y - h.y, d = Math.min(Math.hypot(dx, dy), L1 + L2 - 1);
    const a = (L1 * L1 - L2 * L2 + d * d) / (2 * d), hh = Math.sqrt(Math.max(0, L1 * L1 - a * a));
    const ux = dx / (Math.hypot(dx, dy) || 1), uy = dy / (Math.hypot(dx, dy) || 1);
    const mx = h.x + ux * a, my = h.y + uy * a;
    return { x: mx - uy * hh * side, y: my + ux * hh * side - hh * .35 };   // knees bend up and out
  }

  // ---------- drawing ----------
  function draw() {
    ctx.clearRect(0, 0, W, H);
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    // tethers: long straight lines out to whatever it's reading
    for (const t of tethers) {
      const e = Math.min(1, t.age / .25), fade = t.age > t.life ? Math.max(0, 1 - (t.age - t.life) / .4) : 1;
      const tx = t.p.x, ty = t.p.y - scroll, x = body.x + (tx - body.x) * e, y = body.y + (ty - body.y) * e;
      ctx.globalAlpha = fade; ctx.strokeStyle = t.pink ? C.tip : C.leg; ctx.lineWidth = t.pink ? 1.4 : 2;
      ctx.shadowColor = t.pink ? C.tip : C.glow; ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.moveTo(body.x, body.y + 6); ctx.lineTo(x, y); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    // legs
    ctx.shadowColor = C.glow; ctx.shadowBlur = 7;
    for (let i = 0; i < legs.length; i++) {
      const l = legs[i], side = i < 5 ? -1 : 1;
      const hip = { x: body.x + side * 4, y: body.y - 6 + (i % 5) * 3.2 };
      const f = { x: l.foot.x, y: l.foot.y - scroll - (l.t < 1 ? Math.sin(l.t * Math.PI) * 10 : 0) };
      const k = knee(hip, f, side);
      ctx.strokeStyle = C.leg; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(hip.x, hip.y); ctx.lineTo(k.x, k.y); ctx.lineTo(f.x, f.y); ctx.stroke();
      ctx.fillStyle = C.leg; ctx.beginPath(); ctx.arc(k.x, k.y, 1.6, 0, 7); ctx.fill();
      ctx.fillStyle = C.tip; ctx.beginPath(); ctx.arc(f.x, f.y, 2.4, 0, 7); ctx.fill();
    }
    // body: tall outlined box with a dot, like the video
    ctx.shadowBlur = 10; ctx.fillStyle = "#0b0d10"; ctx.strokeStyle = C.leg; ctx.lineWidth = 2.2;
    ctx.beginPath(); ctx.roundRect(body.x - 7, body.y - 13, 14, 26, 3); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.leg; ctx.beginPath(); ctx.arc(body.x, body.y + 6, 2.6, 0, 7); ctx.fill();
    ctx.shadowBlur = 0;
  }

  // ---------- the loop ----------
  function next() {
    if (!STAGE.length) return;
    idx = (idx + 1) % STAGE.length; item = STAGE[idx];
    mode = "loading";   // wait for the new page to be built before reading
    docEl.classList.add("flip");
    setTimeout(() => {
      buildDoc(item); startReport(item); docEl.classList.remove("flip");
      scroll = 0; figs = 0; obs = 0; tethers = []; grab = null; mode = "read"; calloutEnd = {}; doneKeys = new Set();
      body = { x: W * .5, y: H * .46 }; initLegs();
      sbName.textContent = `${item.ticker} ${item.form === "4" ? "Form 4" : item.form} ${item.date}`;
      updateBar();
      $$(".row.scan").forEach(r => r.classList.remove("scan"));
      const row = document.querySelector(`.row[data-acc="${item.acc}"]`); if (row) row.classList.add("scan");
      if (still) { targets.forEach(t => hit(t, true)); finish(); }
    }, 400);
  }
  function updateBar() {
    sbFig.textContent = `${figs} figure${figs === 1 ? "" : "s"}`;
    sbObs.textContent = `${obs} observation${obs === 1 ? "" : "s"}`;
  }
  function tag(p, text, pink) {
    const g = document.createElement("div"); g.className = "gtag" + (pink ? " pink" : "");
    g.textContent = text.length > 34 ? text.slice(0, 32) + "…" : text; g.style.left = p.x + "px"; g.style.top = (p.y - 26) + "px";
    inner.appendChild(g); setTimeout(() => g.classList.add("out"), 1500); setTimeout(() => g.remove(), 2000);
  }
  function callout(t, o) {
    const c = document.createElement("div"); c.className = "callout";
    c.innerHTML = `<span>OBSERVATION</span><b>${esc(o.text)}</b><small>${esc(o.detail)}</small>`;
    const left = body.x > W / 2;
    c.style.left = (left ? 10 : Math.max(10, inner.clientWidth - 230)) + "px";
    inner.appendChild(c);
    // stack cards so they never cover each other
    const side = left ? "L" : "R", top = Math.max(t.p.y + 14, (calloutEnd[side] || 0) + 6);
    c.style.top = top + "px"; calloutEnd[side] = top + c.offsetHeight;
  }
  let doneKeys = new Set();   // what's been read on this filing, so a re-layout doesn't lose it
  function hit(t, quiet) {
    t.done = true; figs++; doneKeys.add(t.k);
    t.now.classList.add("hit"); if (t.bef) t.bef.classList.add("hit", "pink"); if (t.lab) t.lab.classList.add("hit");
    if (t.mark) t.mark.classList.add("on");
    if (!quiet) { tag(t.p, t.now.textContent, false); if (t.bef && t.bef.textContent !== "—") setTimeout(() => tag(t.pb, t.bef.textContent, true), 250); fly(t); }
    else addRow(t);
    // observations go in the report only, so they never cover the document
    (item.observations || []).filter(o => o.key === t.k).forEach(o => { obs++; addObs(o); });
    updateBar();
  }
  function fly(t) {
    if (popup) { const it = item; setTimeout(() => { if (item === it) addRow(t); }, 300); return; }   // can't fly between windows
    const from = t.now.getBoundingClientRect(), to = document.getElementById("rpRows").getBoundingClientRect();
    const chip = document.createElement("div"); chip.className = "chip-fly"; chip.textContent = t.now.textContent.length > 30 ? t.now.textContent.slice(0, 28) + "…" : t.now.textContent;
    chip.style.background = C.leg; chip.style.transform = `translate(${from.left}px, ${from.top}px)`;
    document.body.appendChild(chip);
    requestAnimationFrame(() => requestAnimationFrame(() => chip.style.transform = `translate(${to.left + 8}px, ${to.bottom}px) scale(.85)`));
    const forItem = item;   // if you skip ahead while it's flying, don't drop it into the next report
    setTimeout(() => { chip.style.opacity = 0; if (item === forItem) addRow(t); setTimeout(() => chip.remove(), 250); }, 760);
  }
  function finish() {
    mode = "done"; doneAt = clock;
    const cov = document.getElementById("rpCov");
    if (cov) cov.innerHTML = item.kind === "doc"
      ? `Found <b>${item.asked.length - item.missing.length} of ${item.asked.length}</b> ${item.sec ? "in the filing" : "things looked for"} · ${figs} matches · ${obs} observations`
      : `Coverage: <b>complete</b> · ${figs} figures · ${obs} observations`;
    const rpObs = document.getElementById("rpObs");
    if (item.kind === "doc" && item.missing.length && rpObs) rpObs.insertAdjacentHTML("beforeend",
      `<h4>Not found</h4><div class="rp-row"><b>${item.missing.map(esc).join(", ")}</b><small>${item.sec ? "Not in this filing's text." : "Try different words, like the exact line name in the filing."}</small></div>`);
    // if this filing is behind something on the Findings list, say what, once the page has been read
    if ((item.findings || []).length && rpObs) rpObs.insertAdjacentHTML("beforeend", "<h4>On the Findings list</h4>" + item.findings.map(x =>
      `<div class="rp-ob rp-fd"><span>${esc(x.strength.toUpperCase())} · ${esc(x.rule.toUpperCase())}</span><b>${esc(x.text)}</b><small>Why ${esc(x.why)}</small></div>`).join(""));
    sbFig.textContent = `${figs} figures ✓`;
  }

  function frame(ts) {
    const dt = Math.min(.05, Math.max(0, (ts - (last || ts)) / 1000)) * (paused ? 0 : speed); last = ts;
    clock += dt;
    tethers.forEach(t => t.age += dt); tethers = tethers.filter(t => t.age < t.life + .4);
    // light up section headings as it passes them
    (targets.heads || []).forEach(hd => { if (!hd.done && hd.p.y - scroll < body.y + 40) { hd.done = true; hd.el.classList.add("hit"); tethers.push({ p: hd.p, age: 0, life: .5, pink: false }); } });

    const t = targets.find(t => !t.done);
    if (mode === "read") {
      if (t && (t.p.y - scroll <= body.y + 14 || body.y >= H * .88)) { mode = "grab"; grab = { t, k: 0, step: 0 }; }
      else if (!t && scroll >= maxScroll) finish();
      else if (scroll >= maxScroll) body.y = Math.min(H * .88, body.y + 46 * dt);   // page can't scroll further: walk down to what's left
      else scroll = Math.min(maxScroll, scroll + 46 * dt);
      const goal = t ? Math.max(W * .2, Math.min(W * .8, t.p.x * .45 + W * .3)) : W * .5;
      body.x += (goal + Math.sin(clock * 1.3) * 18 - body.x) * Math.min(1, dt * 1.6);
      if (!t && scroll >= maxScroll && mode === "read") finish();
    } else if (mode === "grab") {
      grab.k += dt;
      const g = grab;
      if (g.step === 0) { tethers.push({ p: g.t.p, age: 0, life: 1, pink: false }); if (g.t.pl) tethers.push({ p: g.t.pl, age: 0, life: 1, pink: true }); if (g.t.pb) tethers.push({ p: g.t.pb, age: 0, life: 1, pink: true }); g.step = 1; }
      if (g.step === 1 && g.k > .3) { hit(g.t); g.step = 2; }
      if (g.k > .95) mode = "read";
    } else if (mode === "done" && STAGE.length > 1 && clock - doneAt > (item.kind === "doc" ? 10 : 3)) next();   // give your own document's report time to be read

    if (!still) stepLegs(dt);
    inner.style.transform = `translateY(${-scroll}px)`;
    thumb.style.top = (maxScroll ? scroll / maxScroll * 100 : 0) + "%";
    updPage();
    draw();
    schedule();
  }
  let loopGen = 0;
  function schedule() {
    const g = loopGen;
    (popup || window).requestAnimationFrame(ts => { if (g === loopGen) frame(ts); });
  }

  // ---- read your own document + Find ----
  const PDFJS = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/";
  // what each search word also matches in filings (lowercase)
  const SYNONYMS = {
    "revenue": ["total revenue", "net revenue", "revenues", "revenue", "total net sales", "net sales"],
    "net income": ["net income (loss)", "net income", "net earnings", "net loss"],
    "operating income": ["operating income", "income from operations", "operating profit", "operating loss"],
    "gross margin": ["gross margin", "gross profit"],
    "diluted eps": ["diluted", "earnings per share"],
    "eps": ["diluted", "earnings per share"],
    "cash": ["cash and cash equivalents", "cash, cash equivalents"],
    "how much cash": ["cash and cash equivalents", "cash, cash equivalents"],
    "share repurchases": ["repurchase", "repurchased", "buyback", "buy back"],
    "buybacks": ["repurchase", "repurchased", "buyback"],
    "debt": ["long-term debt", "term debt", "total debt", "notes payable"],
    "research and development": ["research and development"],
    "r&d": ["research and development"],
    "dividends": ["dividend"],
    "total assets": ["total assets"],
    "total liabilities": ["total liabilities"],
    "free cash flow": ["cash generated by operating", "net cash provided by operating", "operating activities"],
  };
  const DEFAULT_FIND = ["revenue", "net income", "operating income", "gross margin", "diluted eps", "cash", "total assets", "total liabilities", "share repurchases"];
  const NUM = /\(?\$?\s?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?%?/g;

  const fileIn = document.getElementById("file"), drop = document.getElementById("drop");
  const findBox = document.getElementById("findBox"), uplMsg = document.getElementById("uplMsg");
  let loaded = null;   // { name, lines: [{text, page}], pages }

  function loadScript(src) {
    return new Promise((ok, bad) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = () => bad(new Error("couldn't load " + src)); document.head.appendChild(s); });
  }

  async function readPdf(buf) {
    if (!window.pdfjsLib) await loadScript(PDFJS + "pdf.min.js");
    try {   // run the PDF worker from a blob so it works when the dashboard is opened as a local file
      const w = await fetch(PDFJS + "pdf.worker.min.js").then(r => r.text());
      pdfjsLib.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([w], { type: "text/javascript" }));
    } catch (e) { pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS + "pdf.worker.min.js"; }
    const pdf = await pdfjsLib.getDocument({ data: buf }).promise, lines = [];
    for (let p = 1; p <= pdf.numPages; p++) {
      uplMsg.textContent = `Reading page ${p} of ${pdf.numPages}…`;
      const tc = await (await pdf.getPage(p)).getTextContent();
      const rows = new Map();   // group text pieces into lines by their height on the page
      for (const it of tc.items) {
        if (!it.str.trim()) continue;
        const y = Math.round(it.transform[5] / 3) * 3;
        if (!rows.has(y)) rows.set(y, []);
        rows.get(y).push({ x: it.transform[4], s: it.str });
      }
      [...rows.entries()].sort((a, b) => b[0] - a[0]).forEach(([, parts]) => {
        parts.sort((a, b) => a.x - b.x);
        let text = "", lastX = -1e9;
        for (const q of parts) { text += (text && q.x - lastX > 4 ? "  " : "") + q.s; lastX = q.x + q.s.length * 4; }
        lines.push({ text: text.replace(/\s+/g, " ").trim(), page: p });
      });
    }
    return { lines, pages: pdf.numPages };
  }

  function readHtml(src) {
    const d = new DOMParser().parseFromString(src, "text/html");
    d.querySelectorAll("script, style, ix\\:header, [style*='display:none'], [style*='display: none']").forEach(e => e.remove());
    let page = 1;
    // SEC filings mark page breaks with page-break styles; use them to count pages
    d.querySelectorAll("[style*='page-break-before'], [style*='page-break-after'], [style*='break-before'], [style*='break-after']").forEach(e => {
      const after = /page-break-after|break-after/.test(e.getAttribute("style"));
      e[after ? "after" : "before"](d.createTextNode("\n\f\n"));
    });
    d.querySelectorAll("td, th").forEach(e => e.append(d.createTextNode("  ")));
    d.querySelectorAll("tr, p, div, br, li, h1, h2, h3, h4, h5, h6").forEach(e => e.append(d.createTextNode("\n")));
    const lines = [];
    for (const raw of (d.body ? d.body.textContent : "").split("\n")) {
      if (raw.includes("\f")) { page++; continue; }
      const text = raw.replace(/\s+/g, " ").replace(/\$ (\d)/g, "$$$1").replace(/\( (\d)/g, "($1").replace(/(\d) \)/g, "$1)").trim();
      if (text) lines.push({ text, page });
    }
    return { lines, pages: page };
  }

  function readText(src) {
    let page = 1; const lines = [];
    for (const raw of src.split("\n")) { if (raw.includes("\f")) page++; const t = raw.replace(/\s+/g, " ").trim(); if (t) lines.push({ text: t, page }); }
    return { lines, pages: page };
  }

  async function loadFile(f) {
    uplMsg.textContent = `Opening ${f.name}…`; uplMsg.className = "";
    try {
      const ext = f.name.toLowerCase().split(".").pop();
      let r;
      if (ext === "pdf") r = await readPdf(await f.arrayBuffer());
      else if (ext === "htm" || ext === "html" || ext === "xhtml") r = readHtml(await f.text());
      else r = readText(await f.text());
      const numeric = r.lines.filter(l => (l.text.match(NUM) || []).length).length;
      if (!r.lines.length) throw new Error("no text found. If it's a scanned PDF, it's just a picture of text and can't be read.");
      loaded = { name: f.name, ...r };
      drop.querySelector("b").textContent = f.name;
      uplMsg.textContent = `Loaded ${r.pages} page${r.pages === 1 ? "" : "s"}, ${r.lines.length.toLocaleString()} lines (${numeric.toLocaleString()} with numbers). Hit Run.`;
    } catch (e) { uplMsg.textContent = "Couldn't read that file: " + e.message; uplMsg.className = "bad"; }
  }

  // a readable quote: if the sentence started on the line before (wrapped PDF text), start there; add the next line too
  function snippetAt(doc, li) {
    const l = doc.lines[li], prev = doc.lines[li - 1], nxt = doc.lines[li + 1];
    let t = l.text;
    if (/^[a-z$(0-9]/.test(t) && prev && prev.page === l.page) t = prev.text + " " + t;
    if (nxt && nxt.page === l.page && !/[.!?]$/.test(t)) t += " " + nxt.text;
    return t.length > 260 ? t.slice(0, 258) + "…" : t;
  }

  // find what you asked for
  function analyze(doc, words) {
    const asked = words.length ? words : DEFAULT_FIND;
    const hits = [], missing = [], used = new Set();
    asked.forEach((w, wi) => {
      const key = w.toLowerCase().trim(), terms = SYNONYMS[key] || [key];
      const matches = [];
      doc.lines.forEach((l, li) => {
        if (used.has(li)) return;
        const low = l.text.toLowerCase(), term = terms.find(t => low.includes(t));
        if (!term) return;
        let nums = (l.text.match(NUM) || []).filter(n => /\d{2,}|\d\.\d/.test(n) && !/^(19|20)\d\d$/.test(n.replace(/\D/g, "")));
        // a table row has its numbers at the end; if words keep going after the last number, it's a sentence
        const lastNum = nums.length ? l.text.lastIndexOf(nums[nums.length - 1]) + nums[nums.length - 1].length : 0;
        const isRow = nums.length && (l.text.slice(lastNum).match(/[a-z]/gi) || []).length < 3 && l.text.length < 140;
        if (!isRow) nums = [];
        const at = low.indexOf(term);
        const label = (nums.length ? l.text.slice(0, l.text.indexOf(nums[0])) : l.text).replace(/[$(\s.:]+$/, "").trim() || l.text.slice(at, at + term.length);
        // score: short labelled number rows (like a statement line) beat long sentences
        const score = (nums.length ? 10 : 0) + (low.startsWith(term) ? 5 : 0) - Math.min(8, l.text.length / 40);
        matches.push({ li, label, nums, score, starts: terms.some(t => label.toLowerCase().startsWith(t)), sentence: !nums.length });
      });
      matches.sort((a, b) => b.score - a.score);
      // best match, plus a second one only if that line also starts with what you asked for (so "revenue" skips "Cost of revenue")
      const take = matches.slice(0, 1).concat(words.length ? matches.slice(1).filter(m => m.starts).slice(0, 1) : []);
      if (!take.length) { missing.push(w); return; }
      take.forEach((m, j) => {
        used.add(m.li);
        const l = doc.lines[m.li];
        hits.push({ k: `q${wi}_${j}`, word: w, li: m.li, page: l.page, label: m.sentence ? w : m.label.slice(0, 70), line: l.text.slice(0, 220),
                    nums: m.sentence ? [] : m.nums.slice(0, 2),
                    // sentences often wrap onto the next line in PDFs, so take that too
                    snippet: m.sentence ? snippetAt(doc, m.li) : "" });
      });
    });
    hits.sort((a, b) => a.li - b.li);

    // observations: only math on numbers that are really in the document
    const val = s => { const neg = /\(/.test(s); const v = parseFloat(s.replace(/[^0-9.]/g, "")); return neg ? -v : v; };
    let observations = [];
    hits.forEach(h => {
      if (h.nums.length === 2 && !/%/.test(h.nums.join(""))) {
        const a = val(h.nums[0]), b = val(h.nums[1]);
        if (b) observations.push({ key: h.k, size: Math.abs((a - b) / b), text: `${h.label}: ${a >= b ? "+" : ""}${((a - b) / Math.abs(b) * 100).toFixed(1)}% vs the next column`,
                                   detail: `${h.nums[1]} → ${h.nums[0]} · p. ${h.page}` });
      }
    });
    observations = observations.sort((a, b) => b.size - a.size).slice(0, 3);   // only the biggest moves

    // the page the spider walks: matched lines plus a little real context around each
    const keep = new Set();
    hits.forEach(h => { for (let i = h.li - 3; i <= h.li + 2; i++) if (i >= 0 && i < doc.lines.length) keep.add(i); });
    const view = []; let prev = -2, prevPage = 0;
    [...keep].sort((a, b) => a - b).forEach(i => {
      const l = doc.lines[i];
      if (l.page !== prevPage) view.push({ type: "page", page: l.page });
      else if (i !== prev + 1) view.push({ type: "gap" });
      const h = hits.find(h => h.li === i);
      view.push(h ? { type: "hit", h } : { type: "ctx", text: l.text.slice(0, 160) });
      prev = i; prevPage = l.page;
    });
    return { kind: "doc", acc: "upload", ticker: "DOC", company: doc.name, form: "Document", date: new Date().toLocaleDateString(),
             pages: doc.pages, asked, words, hits, missing, observations, view };
  }

  // hook the UI up
  fileIn.onchange = () => fileIn.files[0] && loadFile(fileIn.files[0]);
  ["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", e => e.dataTransfer.files[0] && loadFile(e.dataTransfer.files[0]));
  $$(".qchip").forEach(c => c.onclick = () => { const v = findBox.value.trim(); if (!v.toLowerCase().split("\n").includes(c.dataset.w)) findBox.value = (v ? v + "\n" : "") + c.dataset.w; });
  document.getElementById("runBtn").onclick = () => {
    if (!loaded) { uplMsg.textContent = "Pick a document first."; uplMsg.className = "bad"; return; }
    const words = findBox.value.split("\n").map(s => s.trim()).filter(Boolean);
    const it = analyze(loaded, words);
    if (!it.hits.length) { uplMsg.textContent = `Didn't find ${words.length ? "any of those" : "any of the usual line items"} in ${loaded.name}. Try other words.`; uplMsg.className = "bad"; return; }
    uplMsg.textContent = `Found ${it.hits.length} match${it.hits.length === 1 ? "" : "es"}${it.missing.length ? `, couldn't find: ${it.missing.join(", ")}` : ""}. Watch the crawler ↓`; uplMsg.className = "ok";
    STAGE.splice(idx + 1, 0, it);
    showBlock("crawl");
    document.getElementById("stageWrap").style.display = "";
    document.getElementById("stageWrap").scrollIntoView({ behavior: "smooth" });
    if (!started) start(); else { mode = "done"; doneAt = -99; }
  };

  // controls
  document.getElementById("sbPause").onclick = e => { paused = !paused; e.target.textContent = paused ? "Play" : "Pause"; };
  $$(".sp").forEach(b => b.onclick = () => { speed = +b.dataset.s; $$(".sp").forEach(x => x.classList.toggle("on", x === b)); });
  $$(".sw").forEach(b => b.onclick = () => { C = COLORS[b.dataset.c]; $$(".sw").forEach(x => x.classList.toggle("on", x === b)); [document, popup && popup.document].forEach(d => { if (d) { d.documentElement.style.setProperty("--spider", C.leg); d.documentElement.style.setProperty("--spider-tip", C.tip); } }); });
  document.getElementById("sbSkip").onclick = () => { mode = "done"; doneAt = -99; };

  // ---------- pop the crawler out into its own window ----------
  let popup = null, popWatch = null;
  const stageEl = document.querySelector(".stage"), docWrap = document.querySelector(".doc-wrap");
  const popBtn = document.getElementById("sbPop"), popNote = document.getElementById("popNote");
  // rebuild the page for the new window size, keeping where the spider was and everything it already read
  function reflow() {
    if (!item || mode === "loading") return;
    const sc = scroll;
    buildDoc(item);
    targets.forEach(t => {
      if (!doneKeys.has(t.k)) return;
      t.done = true; t.now.classList.add("hit");
      if (t.bef) t.bef.classList.add("hit", "pink"); if (t.lab) t.lab.classList.add("hit"); if (t.mark) t.mark.classList.add("on");
    });
    scroll = Math.min(sc, maxScroll);
    body = { x: W * .5, y: H * .46 }; initLegs();
    (targets.heads || []).forEach(h => { if (h.p.y - scroll < body.y + 40) { h.done = true; h.el.classList.add("hit"); } });
    tethers = []; grab = null; if (mode === "grab") mode = "read";
  }
  function relayout() { loopGen++; last = 0; size(); lastW = W; reflow(); schedule(); }
  let repWent = false;   // did the paper report go into the window too (a Settings choice)
  async function popOut() {
    const w = await getWindow("live", "Live crawl");   // size, place, on-top: Settings (dashboard_settings.py)
    if (!w) { popBtn.textContent = "Allow pop-ups ⧉"; alertBlocked(); return; }
    repWent = !!SETTINGS.popReport;
    w.document.body.className = "popwin" + (repWent ? " withrep" : "");
    w.document.body.appendChild(w.document.adoptNode(docWrap));   // the same crawler, moved into the new window
    if (repWent) w.document.body.appendChild(w.document.adoptNode(rep));
    popup = w; POPWINS.add(w);
    stageEl.classList.add("popped"); popNote.hidden = false; popBtn.textContent = "Pop back in";
    if (repWent) stageEl.classList.add("rep-gone");
    w.addEventListener("resize", onResize);
    w.addEventListener("pagehide", popIn);
    popWatch = setInterval(() => { if (popup && popup.closed) popIn(); else if (popup) rememberPop("live", popup); }, 1000);
    relayout(); drawOpenList();
  }
  function popIn() {
    if (!popup) return;
    clearInterval(popWatch);
    const w = popup; popup = null; POPWINS.delete(w);
    rememberPop("live", w);
    stageEl.insertBefore(document.adoptNode(docWrap), stageEl.firstChild);
    if (repWent) { stageEl.appendChild(document.adoptNode(rep)); stageEl.classList.remove("rep-gone"); repWent = false; }
    stageEl.classList.remove("popped"); popNote.hidden = true; popBtn.textContent = "⧉";
    try { if (!w.closed) w.close(); } catch (e) {}
    relayout(); drawOpenList();
  }
  popBtn.onclick = () => popup ? popIn() : popOut();
  document.getElementById("popBack").onclick = popIn;
  addEventListener("beforeunload", () => { try { popup && popup.close(); } catch (e) {} });

  let started = false, lastW = 0;
  function onResize() { size(); if (Math.abs(W - lastW) > 2 && item) { lastW = W; reflow(); } }
  function start() {
    started = true; size(); next();
    lastW = W;   // phones fire resize when the address bar slides; only restart if the width really changed
    addEventListener("resize", onResize);
    schedule();
  }
__FINDINGS_JS__
  if (!STAGE.length) document.getElementById("stageWrap").style.display = "none";
  else start();
__SETTINGS_JS__
</script>
</body></html>"""


# ---------------- reading the actual filing document ----------------
# For the live crawl, the crawler downloads each recent 10-Q / 10-K / 8-K and finds the real lines
# (with page numbers) where the numbers appear. Each number is checked against the tagged XBRL value.

from html.parser import HTMLParser
import re

DOC_DAYS = 180     # press releases and risk-factor scans: filings from the last ~6 months
READ_DAYS = 400    # the crawler reads the actual document of any saved filing from the last ~13 months
NUM_RE = re.compile(r"\(?\$?\s?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?%?")
DOC_TERMS = {
    "Revenue": ["total revenue", "total net revenue", "net revenue", "revenues", "revenue", "total net sales", "net sales"],
    "Net income": ["net income", "net earnings"],
    "Operating income": ["operating income", "income from operations", "operating profit"],
    "Diluted EPS": ["diluted"],
    "Revenue under contract, not yet delivered": ["remaining performance obligation"],
    "Cash": ["cash and cash equivalents"],
    "Share repurchases": ["repurchase", "repurchased", "buyback"],
}
BLOCK_TAGS = {"p", "div", "tr", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
VOID_TAGS = {"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr"}


DOC_VERSION = 3   # bump to re-read filings whose text couldn't be read before (3: Form 4s and older filings too)

# hidden parts of a filing that aren't meant to be read: the XBRL data header, scripts, styles
HIDDEN_RE = re.compile(r"<ix:header\b.*?</ix:header>|<script\b.*?</script>|<style\b.*?</style>", re.S | re.I)


class _TextOut(HTMLParser):
    """Filing HTML -> plain text lines, with \\f at page breaks."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []

    def handle_starttag(self, tag, attrs):
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        if style and re.search(r"page-break-before:always|break-before:page", style):
            self.out.append("\n\f\n")
        if tag in BLOCK_TAGS:
            self.out.append("\n")
        if tag == "hr" and re.search(r"page-break-after:always|break-after:page", style):
            self.out.append("\n\f\n")
        elif style and re.search(r"page-break-after:always|break-after:page", style):
            self.pending_break = True

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.out.append("  ")
        elif tag in BLOCK_TAGS:
            self.out.append("\n")
        if getattr(self, "pending_break", False) and tag in ("div", "p"):
            self.out.append("\n\f\n")
            self.pending_break = False

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_data(self, data):
        self.out.append(data)


def html_lines(src):
    src = HIDDEN_RE.sub(" ", src)
    p = _TextOut()
    p.feed(src)
    lines, page = [], 1
    for raw in "".join(p.out).split("\n"):
        if "\f" in raw:
            page += 1
            continue
        t = re.sub(r"\s+", " ", raw.replace("\xa0", " "))
        t = re.sub(r"\$ (\d)", r"$\1", t)
        t = re.sub(r"\( (\d)", r"(\1", t)
        t = re.sub(r"(\d) \)", r"\1)", t).strip()
        if t:
            lines.append((t, page))
    return lines, page


def num_val(s):
    neg = "(" in s
    try:
        v = float(re.sub(r"[^0-9.]", "", s))
    except ValueError:
        return None
    return -v if neg else v


def row_numbers(text):
    """Numbers on a line, only if it reads like a table row (numbers at the end)."""
    nums = [n for n in NUM_RE.findall(text) if re.search(r"\d{2,}|\d\.\d", n) and not re.fullmatch(r"(19|20)\d\d", re.sub(r"\D", "", n))]
    if not nums:
        return []
    last = text.rfind(nums[-1]) + len(nums[-1])
    if len(re.findall(r"[a-z]", text[last:], re.I)) >= 3 or len(text) >= 140:
        return []
    return [n.strip() for n in nums]


def same_number(doc_s, value, unit):
    v = num_val(doc_s)
    if v is None or value is None:
        return False
    if unit == "USD/shares":
        return abs(abs(v) - abs(value)) < 0.006
    return any(abs(abs(v) * scale - abs(value)) <= abs(value) * 0.005 for scale in (1, 1e3, 1e6))


def snippet_at(lines, i):
    t, page = lines[i]
    if re.match(r"^[a-z$(0-9]", t) and i > 0 and lines[i - 1][1] == page:
        t = lines[i - 1][0] + " " + t
    if i + 1 < len(lines) and lines[i + 1][1] == page and not re.search(r"[.!?]$", t):
        t += " " + lines[i + 1][0]
    return t[:258] + "…" if len(t) > 260 else t


def read_document(f):
    """Download the filing and find where its numbers (or 8-K items) are, with page numbers."""
    src = get(f["link"]).text
    lines, pages = html_lines(src)
    if not lines:
        return None
    wanted = []   # (word, terms, value, unit)
    if f["form"] in ("10-Q", "10-K"):
        for n in f.get("numbers") or []:
            wanted.append((n["label"], DOC_TERMS.get(n["label"], [n["label"].lower()]), n["now"], n["unit"]))
        wanted.append(("Share repurchases", DOC_TERMS["Share repurchases"], None, None))
    else:   # 8-K: find each item heading
        for c in [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]:
            wanted.append((f"Item {c}", [f"item {c}"], None, None))
    return find_hits(lines, pages, wanted, f["form"])


def find_hits(lines, pages, wanted, form):
    """Find each wanted thing in a document's lines, with page numbers, and build the page the spider walks.
    wanted: [(word, terms, value, unit)]; value is the reported number to verify, or None.
    Split out of read_document so press releases can be read the same way."""
    hits, missing, used = [], [], set()
    for wi, (word, terms, value, unit) in enumerate(wanted):
        exact, fallback, best_score = None, None, None
        for li, (t, page) in enumerate(lines):
            if li in used:
                continue
            low = t.lower()
            term = next((x for x in terms if x in low), None)
            if not term:
                continue
            nums = row_numbers(t)
            if value is not None:
                # the line with the exact reported number is the one we want; take the first one
                j = next((j for j, n in enumerate(nums) if same_number(n, value, unit)), None)
                if j is not None:
                    exact = (li, nums[j:j + 2])
                    break
                if fallback is None and nums and low.startswith(term):
                    fallback = (li, nums[:2])
            else:
                score = (10 if nums else 0) + (5 if low.startswith(term) else 0) - min(8, len(t) / 40)
                if best_score is None or score > best_score:
                    fallback, best_score = (li, nums[:2]), score
        pick = exact or fallback
        if not pick:
            missing.append(word)
            continue
        li, nums = pick
        used.add(li)
        t, page = lines[li]
        sentence = not nums
        label = word if sentence else (t[:t.find(nums[0])].rstrip(" $(:.") or word)[:70]
        hits.append({"k": f"q{wi}", "word": word, "li": li, "page": page, "label": label,
                     "nums": [] if sentence else nums,
                     # for an 8-K item, the news is in the paragraph under the heading
                     "snippet": (snippet_at(lines, li) if form != "8-K" else
                                 (t + " " + lines[li + 1][0] if li + 1 < len(lines) and lines[li + 1][1] == page else t)[:260]) if sentence else "",
                     "line": t[:220], "verified": exact is not None, "checkable": value is not None})
    hits.sort(key=lambda h: h["li"])
    if not hits:
        return None
    return build_view(lines, pages, hits, missing, [w[0] for w in wanted])


def build_view(lines, pages, hits, missing, asked):
    """The page the spider walks: each match (hits carry their line number as "li") plus a few real lines around it."""
    keep = sorted({i for h in hits for i in range(h["li"] - 3, h["li"] + 3) if 0 <= i < len(lines)})
    view, prev, prev_page = [], -2, 0
    by_li = {h["li"]: h for h in hits}
    for i in keep:
        t, page = lines[i]
        if page != prev_page:
            view.append({"type": "page", "page": page})
        elif i != prev + 1:
            view.append({"type": "gap"})
        view.append({"type": "hit", "k": by_li[i]["k"]} if i in by_li else {"type": "ctx", "text": t[:160]})
        prev, prev_page = i, page
    for h in hits:
        del h["li"]
    return {"pages": pages, "hits": hits, "missing": missing, "view": view, "asked": asked}


def read_form4_document(f):
    """The actual Form 4, as the SEC shows it: find who filed it, each trade's row in Table I, and any footnote
    about a 10b5-1 trading plan. Each trade row is checked against the trade data saved from the same filing."""
    src = get(f["link"]).content.decode("utf-8", "replace")   # the SEC sends no character set; the page is UTF-8
    lines, pages = html_lines(src)
    if not lines:
        return None
    ins = f["insider"]
    hits, missing, asked, used = [], [], [], set()

    def sentence(k, word, li):
        used.add(li)
        t, page = lines[li]
        hits.append({"k": k, "word": word, "li": li, "page": page, "label": word, "nums": [], "snippet": snippet_at(lines, li),
                     "line": t[:220], "verified": False, "checkable": False})

    # who filed it: the reporting person's name, on its own line near the top
    asked.append("Reporting person")
    name = set(ins["owner"].lower().replace(",", " ").split())   # the form writes names surname first
    li = next((i for i, (t, _) in enumerate(lines[:60]) if set(t.lower().replace(",", " ").split()) == name), None)
    if li is None:
        missing.append("Reporting person")
    else:
        sentence("own", "Reporting person", li)

    # each trade: the row with its date and share count; the price on that row should match too
    for i, tx in enumerate(ins["txs"][:6]):
        y, m, d = tx["date"].split("-")
        when = f"{m}/{d}/{y}"   # how the form writes dates
        word = f"{tx['label']} {when}"
        asked.append(word)
        for li, (t, page) in enumerate(lines):
            if li in used or when not in t:
                continue
            after = t[t.find(when) + len(when):]
            toks = re.findall(r"\$?[\d,]+(?:\.\d+)?", after)
            num = lambda x: float(x.lstrip("$").replace(",", ""))
            share_tok = next((x for x in toks if not x.startswith("$") and abs(num(x) - tx["shares"]) <= max(0.01, tx["shares"] * 1e-4)), None)
            if not share_tok:
                continue
            price_tok = next((x for x in toks if x.startswith("$")), None)
            # the form rounds prices to the cent; a gift or award shows $0 or no price
            price_ok = abs((num(price_tok) if price_tok else 0) - (tx["price"] or 0)) < 0.01
            used.add(li)
            hits.append({"k": f"tx{i}", "word": word, "li": li, "page": page, "label": (t[:t.find(when)].strip() or tx["label"])[:60] + " " + when,
                         "nums": [share_tok] + ([price_tok] if price_tok else []), "snippet": "", "line": t[:220],
                         "verified": bool(price_ok), "checkable": True})
            break
        else:
            missing.append(word)

    # a footnote saying the trade was made under a pre-arranged plan (quoted as written, not interpreted)
    li = next((i for i, (t, _) in enumerate(lines) if i not in used and "10b5-1" in t and not t.lower().startswith("check this box")), None)
    if li is not None:
        asked.append("Trading plan note")
        sentence("plan", "Trading plan note", li)
    hits.sort(key=lambda h: h["li"])
    if not any(h["checkable"] for h in hits):
        return None   # no trade rows found: better to show nothing than a half-read form
    return build_view(lines, pages, hits, missing, asked)


# ---------------- Markdown notes: Market Ideas ----------------
# Exports a small "Market Ideas" folder of plain Markdown notes (any notes app can open them). It only writes:
#   - Companies/<TICKER>.md : the section between the crawler markers, plus the crawler's own properties.
#     Everything else in those notes (your writing, your status) is left alone.
#   - Filings/<date> <TICKER> <form>.md : one note per filing worth a look. Never rewritten once made.
#   - Market Ideas.md : only if it doesn't exist yet.
#   - If the folder is inside an Obsidian vault, also Market Ideas.base and Templates/Market Idea Template.md
#     (again only if they don't exist yet).

START, END = "<!-- crawler:start -->", "<!-- crawler:end -->"
# properties the crawler owns in company notes; any other property is yours and is kept as is
MANAGED_KEYS = ["type", "ticker", "company", "sector", "last_report", "revenue", "revenue_change", "insider_buys_12m",
                "insider_sales_12m", "next_filing", "next_due", "updated"]


def yaml_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def split_frontmatter(text):
    """-> (list of (key, block_lines), body). Keeps each property's block exactly as written."""
    if not text.startswith("---\n"):
        return [], text
    end = text.find("\n---", 4)
    if end == -1:
        return [], text
    blocks, cur = [], None
    for line in text[4:end].split("\n"):
        if line and not line[0].isspace() and not line.startswith("-") and ":" in line:
            cur = (line.split(":", 1)[0].strip(), [line])
            blocks.append(cur)
        elif cur:
            cur[1].append(line)
    body = text[end + 4:]
    return blocks, body[1:] if body.startswith("\n") else body


def join_frontmatter(blocks, body):
    return "---\n" + "\n".join("\n".join(lines) for _, lines in blocks) + "\n---\n" + body


def write_if_changed(path, text):
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def worth_a_look(f):
    """Only filings worth a note: reports, insider buys, and 8-Ks with a flagged item."""
    if f["form"] in ("10-Q", "10-K"):
        return bool(f.get("numbers"))
    if f["form"] == "4" and f.get("insider"):
        buys, sales, _, _ = insider_totals(f["insider"])
        return buys > 0 and buys > sales   # skip same-day round trips and net sellers
    if f["form"] == "8-K":
        return any(ITEMS_8K.get(c.strip(), ("", False))[1] for c in (f.get("items") or "").split(","))
    return False


def why_text(f):
    if f["form"] in ("10-Q", "10-K"):
        return "New annual report" if f["form"] == "10-K" else "New quarterly report"
    if f["form"] == "4":
        return "Insider bought stock"
    codes = [c.strip() for c in (f.get("items") or "").split(",")]
    return "; ".join(ITEMS_8K[c][0] for c in codes if ITEMS_8K.get(c, ("", False))[1])


def filing_note_name(f):
    return f"{f['date']} {f['ticker']} {'Form 4' if f['form'] == '4' else f['form']}"


def filing_note(f, today):
    lines = ["---", "type: filing", f"ticker: {yaml_str(f['ticker'])}", f"company: {yaml_str('[[' + f['ticker'] + ']]')}",
             f"form: {yaml_str(f['form'])}", f"filed: {f['date']}", f"why: {yaml_str(why_text(f))}",
             f"sec_link: {yaml_str(f['link'])}", f"accession: {yaml_str(f['accession'])}", f"updated: {today}",
             'sensitivity: "public"', "tags:", "  - market-ideas", "  - filing", "---", "",
             f"# {filing_note_name(f)}", "",
             f"**{f['company']}** ([[{f['ticker']}]]) · {why_text(f)} · [Open on SEC.gov]({f['link']})", ""]
    if f["form"] in ("10-Q", "10-K"):
        lines += ["## Numbers", "", "| Line item | Now | Year ago | Change |", "| --- | --- | --- | --- |"]
        for n in f["numbers"]:
            before = money(n["before"], n["unit"]) if "before" in n else "—"
            pct = f"{'+' if n['pct'] >= 0 else ''}{n['pct']:.1f}%" if "pct" in n else "—"
            lines.append(f"| {n['label']} | {money(n['now'], n['unit'])} | {before} | {pct} |")
        lines += ["", f"Period: {period_text(f['numbers'][0].get('now_start'), f['numbers'][0]['now_end'], f['numbers'][0]['kind'])}."]
    elif f["form"] == "4":
        ins = f["insider"]
        lines += ["## Insider trade", "", f"{ins['owner']}" + (f", {ins['role']}" if ins["role"] else ""), "",
                  "| Date | Type | Shares | Price | Value |", "| --- | --- | --- | --- | --- |"]
        for t in ins["txs"]:
            lines.append(f"| {t['date']} | {t['label']} | {t['shares']:,.0f} | {'$%.2f' % t['price'] if t['price'] else '—'} | {money(t['value']) if t['value'] else '—'} |")
    else:
        lines += ["## What it's about", ""]
        for c in [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]:
            name, flag = ITEMS_8K.get(c, (f"Item {c}", False))
            lines.append(f"- Item {c}: {name}" + (" (worth a closer look)" if flag else ""))
    lines += ["", "## My notes", "", "", "## Source", "",
              f"Pulled automatically from SEC EDGAR by the crawler on {today}. Numbers are what the company tagged in its filing; check them against the [filing]({f['link']}) before relying on them.", ""]
    return "\n".join(lines)


def finding_line(x, with_ticker=False):
    """One finding as a Markdown bullet: strength, date, the sentence, the numbers, a source link."""
    nums = "; ".join(f"{a}: {b}" for a, b in x["numbers"][:4])
    who = f"[[{x['ticker']}]] " if with_ticker else ""
    return (f"  - **{x['strength'].capitalize()}** · {x['date']} · {who}{x['text']}"
            f"{f' ({nums})' if nums else ''} [source]({x['link']})")


def company_section(ticker, c, mine, filing_names, today, top=(), acct=None):
    out = [START, f"*Updated {today} by the SEC crawler. It rewrites only this section; write your own notes below.*", ""]
    conv = next((x for x in top if x["rule"] == "convergence"), None)
    if conv:   # the "several sources lined up" sentence goes first: it's the summary of the rest
        out += [f"> [!note] Several sources lined up ({conv['strength']})", f"> {conv['text']} [source]({conv['link']})", ""]
    report = next((f for f in mine if f["form"] in ("10-Q", "10-K") and f.get("numbers")), None)
    if report:
        name = filing_names.get(report["accession"])
        out.append(f"- **Latest report:** {report['form']} filed {nice_date(report['date'])}" + (f" ([[{name}]])" if name else ""))
        for n in report["numbers"][:4]:
            chg = f" ({'+' if n['pct'] >= 0 else ''}{n['pct']:.1f}% vs a year ago)" if "pct" in n else ""
            out.append(f"  - {n['label']}: {money(n['now'], n['unit'])}{chg}")
    _, buys, sales = timeline_svg(ticker, mine)
    out.append(f"- **Insider trades, last 12 months** (from filings read): {buys} buy{'' if buys == 1 else 's'}, {sales} sale{'' if sales == 1 else 's'}")
    dl = c.get("deadline")
    if dl:
        out.append(f"- **Next filing:** {dl['form']} due about {nice_date(dl['due'])} (estimated)")
    look = [f for f in mine if f["accession"] in filing_names][:6]
    if look:
        out.append("- **Worth a look:** " + " · ".join(f"[[{filing_names[f['accession']]}]]" for f in look))
    if top:   # already ranked strongest first, then newest
        rest = [x for x in top if x["rule"] != "convergence"]
        if rest:
            out.append(f"- **Top findings** ({len(rest)} of the crawler's strongest for {ticker}):")
            out += [finding_line(x) for x in rest]
    if acct:   # the five accounting checks: flagged / checked / couldn't run, so a gap is never silent
        out += ["", "| Accounting check | Result |", "| --- | --- |"]
        out += [f"| {name} | {st.replace('flag:', 'flagged, ')} |" for name, st in acct.items()]
    out.append(END)
    return "\n".join(out)


def company_props(ticker, c, mine, today):
    report = next((f for f in mine if f["form"] in ("10-Q", "10-K") and f.get("numbers")), None)
    rev = next((n for n in (report or {}).get("numbers", []) if n["label"] == "Revenue"), None)
    _, buys, sales = timeline_svg(ticker, mine)
    dl = c.get("deadline")
    props = {"type": "type: company", "ticker": f"ticker: {yaml_str(ticker)}", "company": f"company: {yaml_str(c['name'])}",
             "sector": f"sector: {yaml_str(SECTOR_OF.get(ticker, 'Other'))}",
             "last_report": f"last_report: {report['date']}" if report else "last_report:",
             "revenue": f"revenue: {yaml_str(money(rev['now']))}" if rev else "revenue:",
             "revenue_change": f"revenue_change: {round(rev['pct'], 1)}" if rev and "pct" in rev else "revenue_change:",
             "insider_buys_12m": f"insider_buys_12m: {buys}", "insider_sales_12m": f"insider_sales_12m: {sales}",
             "next_filing": f"next_filing: {yaml_str(dl['form'])}" if dl else "next_filing:",
             "next_due": f"next_due: {dl['due']}" if dl else "next_due:", "updated": f"updated: {today}"}
    return props


def write_digest(folder, found, today):
    """Digests/Week of <Monday>.md: this week's findings, strongest first. Like company notes, the crawler
    only rewrites between its markers, so notes written below them survive every update."""
    monday = date.today() - timedelta(days=date.today().weekday())
    week = [x for x in found if x["date"] >= monday.isoformat()]
    counts = {s: sum(1 for x in week if x["strength"] == s) for s in ("high", "medium", "low")}
    out = [START, f"*Updated {today} by the SEC crawler. Findings dated {monday.isoformat()} or later, strongest first."
           " Facts from filings, not advice.*", "",
           f"**{len(week)} finding{'s' if len(week) != 1 else ''}** this week: {counts['high']} high, {counts['medium']} medium, {counts['low']} low.", ""]
    by_rule = {}
    for x in week:
        by_rule[x["rule"]] = by_rule.get(x["rule"], 0) + 1
    if by_rule:
        out += ["| Rule | Findings |", "| --- | --- |"] + [f"| {findings_view.RULE_TITLES.get(r, r)} | {n} |" for r, n in
                                                         sorted(by_rule.items(), key=lambda kv: -kv[1])] + [""]
    out += [finding_line(x, with_ticker=True)[2:] for x in week[:15]] or ["- Nothing has stood out yet this week."]
    if len(week) > 15:
        out.append(f"- …and {len(week) - 15} more on the dashboard.")
    out.append(END)
    section = "\n".join(out)
    path = folder / "Digests" / f"Week of {monday.isoformat()}.md"
    if path.exists():
        text = path.read_text(encoding="utf-8")
        if START not in text or END not in text:   # someone removed the markers: leave the note alone
            print(f"  {path.name} has no crawler markers, so it wasn't updated.")
            return False
        text = text[:text.index(START)] + section + text[text.index(END) + len(END):]
    else:
        text = (f"---\ntype: digest\nweek_of: {monday.isoformat()}\nsensitivity: \"public\"\ntags:\n  - market-ideas\n  - digest\n---\n\n"
                f"# Week of {monday.isoformat()}\n\n{section}\n\n## My notes\n\n\n## Related\n\n[[Market Ideas]]\n")
    return write_if_changed(path, text)


def write_notes(filings, companies):
    if NOTES_FOLDER.lower() == "off":
        return
    folder = Path(NOTES_FOLDER).expanduser()
    if not folder.is_absolute():
        folder = HERE / folder   # "notes" means the notes folder next to this file
    if not folder.parent.exists():   # a typo in NOTES_FOLDER shouldn't quietly make folders somewhere odd
        print(f"Notes: {folder.parent} doesn't exist, skipping the Markdown notes.")
        return
    # an Obsidian vault is any folder holding a .obsidian folder; the notes can sit anywhere inside one
    vault = next((p for p in [folder, *folder.parents] if (p / ".obsidian").is_dir()), None)
    today = date.today().isoformat()
    cutoff = (date.today() - timedelta(days=NOTES_DAYS)).isoformat()
    written = 0

    # filing notes: only new filings worth a look; existing ones are never rewritten
    filing_names = {}
    for f in filings:
        if f["ticker"] not in companies or not worth_a_look(f) or f["date"] < cutoff:
            continue
        name = filing_note_name(f)
        path = folder / "Filings" / f"{name}.md"
        if path.exists() and f["accession"] not in path.read_text(encoding="utf-8"):
            name = f"{name} {f['accession'][-6:]}"   # two of the same form on one day
            path = folder / "Filings" / f"{name}.md"
        filing_names[f["accession"]] = name
        if not path.exists():
            write_if_changed(path, filing_note(f, today)); written += 1

    # findings come from findings.json, which check() wrote just before this; missing file = no findings section
    try:
        saved = json.loads(FINDINGS_FILE.read_text()) if FINDINGS_FILE.exists() else {}
        found, acct = saved.get("findings", []), saved.get("sector_stats", {}).get("accounting", {})
    except Exception as e:
        print(f"  couldn't read findings for the notes: {e}")
        found, acct = [], {}
    found = [x for x in found if x["ticker"] in companies]
    if write_digest(folder, found, today):
        written += 1

    # company notes: refresh the crawler's section and properties, keep everything else
    for t, c in companies.items():
        mine = [f for f in filings if f["ticker"] == t]
        path = folder / "Companies" / f"{t}.md"
        theirs = [x for x in found if x["ticker"] == t]
        theirs = [x for x in theirs if x["rule"] == "convergence"] + [x for x in theirs if x["rule"] != "convergence"][:5]
        section = company_section(t, c, mine, filing_names, today, theirs, acct.get(t))
        props = company_props(t, c, mine, today)
        if path.exists():
            blocks, body = split_frontmatter(path.read_text(encoding="utf-8"))
            have = {k for k, _ in blocks}
            blocks = [(k, [props[k]] if k in props else lines) for k, lines in blocks]
            blocks += [(k, [props[k]]) for k in MANAGED_KEYS if k not in have]
            if START in body and END in body:
                body = body[:body.index(START)] + section + body[body.index(END) + len(END):]
            else:
                body = section + "\n\n" + body
        else:
            blocks = [(k, [props[k]]) for k in MANAGED_KEYS]
            blocks += [("status", ['status: "watching"']), ("sensitivity", ['sensitivity: "public"']),
                       ("tags", ["tags:", "  - market-ideas", "  - company"])]
            body = (f"\n# {t} · {c['name']}\n\n## Latest from the crawler\n\n{section}\n\n"
                    f"## My take\n\n\n## Ideas\n\nIdeas that link to [[{t}]] show up in this note's backlinks.\n\n"
                    f"## Related\n\n[[Market Ideas]]\n")
        if write_if_changed(path, join_frontmatter(blocks, body)):
            written += 1

    # one-time setup files
    if not (folder / "Market Ideas.md").exists():
        write_if_changed(folder / "Market Ideas.md", HUB_NOTE.replace("__TODAY__", today)); written += 1
    if vault:   # extras that only an Obsidian vault understands: a table view and a note template
        if not (folder / "Market Ideas.base").exists():
            write_if_changed(folder / "Market Ideas.base", BASE_FILE.replace("__FOLDER__", folder.relative_to(vault).as_posix())); written += 1
        tpl = vault / "Templates" / "Market Idea Template.md"
        if (vault / "Templates").exists() and not tpl.exists():
            write_if_changed(tpl, IDEA_TEMPLATE); written += 1
    print(f"Notes: {written} note{'' if written == 1 else 's'} written or updated in {folder.name}.")


HUB_NOTE = """---
type: "project"
status: "active"
updated: __TODAY__
sensitivity: "public"
aliases:
  - Trading Ideas
tags:
  - market-ideas
---

# Market Ideas

My watchlist and trading ideas. The SEC crawler keeps the company notes and filing notes up to date; the ideas are mine.

## How it works

- **Companies/**: one note per ticker. The crawler rewrites only the section between its markers. My take goes below it.
- **Filings/**: a note for each filing worth a look (new 10-Qs and 10-Ks, insider buys, and 8-Ks with a flagged item).
- **Ideas/**: my own ideas, made from [[Market Idea Template]]. Link the company (like `[[NVDA]]`) so it shows up there.

## Watchlist

![[Market Ideas.base#Watchlist]]

## Worth a look

![[Market Ideas.base#Worth a look]]

## My ideas

![[Market Ideas.base#My ideas]]

> [!note] Not investment advice
> Data is pulled from SEC EDGAR. Check numbers against the filing before relying on them.
"""

BASE_FILE = """filters:
  and:
    - file.inFolder("__FOLDER__")
    - 'file.ext == "md"'

formulas:
  days_to_next: 'if(next_due, (date(next_due) - today()).days, "")'

properties:
  company:
    displayName: Company
  sector:
    displayName: Sector
  status:
    displayName: Status
  revenue:
    displayName: Revenue
  revenue_change:
    displayName: "Revenue change %"
  insider_buys_12m:
    displayName: "Insider buys (12m)"
  insider_sales_12m:
    displayName: "Insider sales (12m)"
  next_filing:
    displayName: "Next filing"
  formula.days_to_next:
    displayName: "Days to next"
  ticker:
    displayName: Ticker
  form:
    displayName: Form
  filed:
    displayName: Filed
  why:
    displayName: "Why it's here"
  thesis:
    displayName: Thesis

views:
  - type: table
    name: "Watchlist"
    filters:
      and:
        - 'type == "company"'
    groupBy:
      property: sector
      direction: ASC
    order:
      - file.name
      - company
      - status
      - revenue
      - revenue_change
      - insider_buys_12m
      - insider_sales_12m
      - next_filing
      - formula.days_to_next
  - type: table
    name: "Worth a look"
    filters:
      and:
        - 'type == "filing"'
    groupBy:
      property: ticker
      direction: ASC
    order:
      - file.name
      - form
      - filed
      - why
  - type: cards
    name: "My ideas"
    filters:
      and:
        - 'type == "market-idea"'
    order:
      - file.name
      - ticker
      - status
      - thesis
      - updated
"""

IDEA_TEMPLATE = """---
type: market-idea
ticker: ""
company: ""
status: "watching"
thesis: ""
updated:
sensitivity: "personal"
tags:
  - market-ideas
  - idea
---

# Idea name

Save a copy in `Market Ideas/Ideas/`. Status is one of: watching, in, passed, closed.

## The idea

What I think will happen, in a sentence or two.

## Why

What makes me think so. Link the filing notes that back it up.

## What would make it happen

The catalyst, like an earnings report or a product launch, and roughly when.

## What would prove me wrong

The sign I'd be wrong, decided before I'm in.

## Log

- {{date:YYYY-MM-DD}}: Started watching.
"""


if __name__ == "__main__":
    opened = False
    if DATA_FILE.exists():
        # show what you already have right away; the page refreshes itself when the new check finishes
        try:
            saved = json.loads(DATA_FILE.read_text())
            write_dashboard(saved["filings"], {t: saved["companies"][t] for t in TICKERS if t in saved["companies"]}, updating=True)
            webbrowser.open(DASHBOARD.resolve().as_uri()); opened = True
            print("Opened your saved dashboard. Checking the SEC for new filings...")
        except Exception as e:
            print(f"Couldn't open the saved dashboard first ({e}); it'll open when the check is done.")
    ciks = get_ciks(TICKERS)
    check(ciks)
    if not opened:
        webbrowser.open(DASHBOARD.resolve().as_uri())
    if "--loop" in sys.argv:
        while True:
            time.sleep(CHECK_EVERY_MINUTES * 60)
            check(ciks)
