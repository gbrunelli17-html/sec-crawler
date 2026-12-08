"""
Crawler: SEC filing watcher + dashboard.

Watches the companies you list and builds dashboard.html, where a little bug crawls down
your filings. For each filing it shows real info pulled from the SEC:
  - 10-Q / 10-K: key numbers (revenue, net income, EPS...) as Before -> Now, with links
  - Form 4: who traded, buy or sale, shares, price, total value
  - 8-K: what it's about, in plain English (earnings, exec change, etc.)
  - Per company: insider buy/sale timeline + estimated next filing deadline
  - Notes: exports a Markdown note per company (and per filing worth a look) to a folder (notes.py)
Uses the SEC's free EDGAR API. No API key needed.

Setup:
  pip install requests
  Make a file called .env in this folder with your name + email (the SEC requires it):
    SEC_USER_AGENT=Your Name you@example.com
  .env is kept out of git, so your email never lands in the code.

Run:
  python sec_crawler.py            # check once and open the dashboard
  python sec_crawler.py --loop     # keep checking; dashboard refreshes itself
  python sec_crawler.py --daily    # one check, no browser (what the daily schedule runs; see schedule.py)
  python sec_crawler.py --news     # only fill in news from GDELT (no SEC requests), up to an hour
  python sec_crawler.py --serve    # show the saved dashboard at http://127.0.0.1:8000 with fresh FRED economy numbers
                                   # (add --loop to keep checking too). Ctrl+C stops it.
The first run takes a minute or two because it reads every recent filing.
"""

import fcntl   # file locks (Mac and Linux), so two checks never ask the SEC at the same time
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
import watchlist  # reads watchlist.txt, the companies to watch

sys.modules.setdefault("sec_crawler", sys.modules[__name__])   # see notes.py: one copy of this file, not two
from findings import rules as findings   # the rules that spot what stands out (findings/rules.py)
from findings import alerts as finding_alerts   # a Mac notification for new high-strength findings
from findings import log as findings_log   # an append-only record of when findings first appeared
from dashboard import view as findings_view   # draws them on the dashboard (dashboard/view.py)
from dashboard import controls                     # the Run button and panel (dashboard/controls.py)
from dashboard import big_picture                  # the Big picture tab (dashboard/big_picture.py)
from dashboard import compare as compare_view     # the Compare tab (dashboard/compare.py)
from dashboard import themes                       # colour themes and spider colours (dashboard/themes.py)
from dashboard import settings as dashboard_settings   # the Settings drawer and pop-out windows (dashboard/settings.py)
from dashboard import tape as tape_view, heatmap as heatmap_view, coverage as coverage_view, command_bar
from dashboard.template import TEMPLATE   # the page itself (dashboard/template.py)
from sources import sec_text   # reads the words in filings: press releases, risk factors, red flags
from sources.sec_documents import (DOC_DAYS, DOC_VERSION, F4_RETRY, NUMBER_CHECK_V, OWNER_DOC_V, READ_DAYS,   # reads the actual filing documents
                                   find_hits, html_lines, read_document, read_form4_document,
                                   read_form144_document, read_schedule13_document)
from sources import xbrl_series   # quarter-by-quarter history from the XBRL numbers
from sources import news as news_source   # news volume from GDELT
from sources import shorts as short_source   # off-exchange short volume from FINRA
from sources import short_interest as short_interest_source   # FINRA short interest, twice a month
from sources import holdings_13f as holdings_source   # big funds' holdings (Form 13F data sets)
from sources import frames as frames_source   # one number for every company, to place the watched ones among all
from sources import insider_history   # the SEC's quarterly insider data sets: older trades to compare with

# ---- settings you change ----
# Companies to watch, by sector: they live in watchlist.txt (read by watchlist.py), so changing the list never
# means editing Python. A "TICKER = Name" line there also tells the news search what to look for.
SECTORS, NEWS_NAMES = watchlist.load(Path(__file__).parent / "watchlist.txt")
news_source.add_names(NEWS_NAMES)
TICKERS = [t for group in SECTORS.values() for t in group]
SECTOR_OF = {t: name for name, group in SECTORS.items() for t in group}
FORMS = {"10-K", "10-Q", "8-K", "4", "144", "13G", "13D",   # filing types you care about (144 = notice of a planned
         "10-K/A", "10-Q/A", "8-K/A"}                        # sale; 13G / 13D = someone owning 5%+ of the company)
# Amendments: a 4/A restates the whole Form 4, so it's saved as a Form 4 with amend=True and replaces its original
# (see link_amendments). 10-K/A, 10-Q/A and 8-K/A keep their own names: they're often partial (only Part III, say),
# so the rules never read numbers from them and they never replace the full report.
AMENDS = {"4/A": "4"}
REPORT_AMENDMENTS = ("10-K/A", "10-Q/A", "8-K/A")
KEEP_AMENDMENTS = 6   # recent 10-K/A, 10-Q/A and 8-K/A filings to keep per company
# the SEC calls them "SCHEDULE 13G" and "SCHEDULE 13G/A" (an amendment); both are saved as "13G" with an "amend" flag
SCHEDULES = {"SCHEDULE 13G": "13G", "SCHEDULE 13G/A": "13G", "SCHEDULE 13D": "13D", "SCHEDULE 13D/A": "13D"}
# The SEC requires a real name + email with every request. It lives in .env (kept out of git) as
#   SEC_USER_AGENT=Your Name you@example.com
USER_AGENT = os.environ.get("SEC_USER_AGENT", "").strip()
CHECK_EVERY_MINUTES = 5
KEEP_PER_COMPANY = 15                               # recent filings to keep per company (lower = faster runs)
KEEP_144 = 10                                       # recent Form 144s (planned sales) to keep per company
KEEP_13 = 12                                        # recent 13G / 13D filings (5%+ owners) to keep per company
# -----------------------------

HERE = Path(__file__).parent
DASHBOARD = HERE / "dashboard.html"     # the page you open
PUBLIC_PAGE = HERE / "public" / "index.html"   # --public: a copy safe to put online (no FINRA, no FRED)
PUBLIC_NEVER = ("finra.org", "FINRA-reported", "reported to FINRA", "Off-exchange short volume", "Short interest",
                "short_volume", "short_interest", "id=\"econ\"")   # must not appear in the public page
DATA = HERE / "data"                    # everything the crawler saves and rebuilds itself (git-ignored)
DATA.mkdir(exist_ok=True)
DATA_FILE = DATA / "filings.json"       # every saved filing and company record
FINDINGS_FILE = DATA / "findings.json"
FINDINGS_LOG_FILE = DATA / "findings_log.jsonl"   # append-only: when each finding was first seen (findings/log.py)
SHORTS_FILE = DATA / "shorts.json"      # FINRA off-exchange short volume, watched tickers only
SHORT_INTEREST_FILE = DATA / "short_interest.json"   # FINRA short interest, watched tickers only (personal use)
HOLDINGS_13F_FILE = DATA / "holdings_13f.json"   # big funds holding each company (SEC 13F data sets), a small summary
FRAMES_FILE = DATA / "frames.json"      # SEC frames: every large company's revenue and profit, last two quarters
INSIDER_HISTORY_FILE = DATA / "insider_history.json"   # Form 4s from the SEC's quarterly data sets, watched companies only
NEWS_FILE = DATA / "news.json"          # GDELT headline counts per company (sources/news.py)
NEWS_BUDGET_MIN = 12                     # most minutes one check spends on news; the rest waits for the next check
HEADERS = {"User-Agent": USER_AGENT}

FORM_NAMES = {"10-K": "Annual report", "10-Q": "Quarterly report", "8-K": "Major event", "4": "Insider trade",
              "144": "Planned sale", "13G": "5%+ owner", "13D": "5%+ owner (13D)",
              "10-K/A": "Annual report (amended)", "10-Q/A": "Quarterly report (amended)", "8-K/A": "Major event (amended)"}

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

# The lines some findings rest on (inventory, receivables, ...), read the same way but kept apart from "numbers",
# which feed the filings list and the revenue rules. The tags match sources/xbrl_series.py, so the spider checks the
# same values the accounting checks use.
EVIDENCE_METRICS = [
    ("Inventory", ["InventoryNet"], "USD", "instant"),
    ("Receivables", ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"], "USD", "instant"),
    ("Gross profit", ["GrossProfit"], "USD", "flow"),
    ("Diluted shares", ["WeightedAverageNumberOfDilutedSharesOutstanding"], "shares", "flow"),
    ("Long-term debt", ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"], "USD", "instant"),
    # a 10-Q's cash flow statement is year to date, so this is the year-to-date number the report prints
    ("Operating cash flow", ["NetCashProvidedByUsedInOperatingActivities",
                             "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"], "USD", "ytd"),
]
EVIDENCE_V = 2   # bump when EVIDENCE_METRICS changes, so saved reports get the new lines once. 2: operating cash flow

TX_CODES = {"P": ("Buy", "buy"), "S": ("Sale", "sale"), "A": ("Stock grant", "other"),
            "M": ("Option exercise", "other"), "F": ("Shares withheld for taxes", "other"),
            "G": ("Gift", "other"), "C": ("Conversion", "other"), "D": ("Returned to company", "other")}


# ---------------- fetching ----------------

REQUEST_GAP = 0.15        # seconds before every SEC request: stays well under the SEC's 10 requests/second limit
RETRY_WAITS = [2, 6, 20]  # seconds to wait before the 2nd, 3rd and 4th try (growing, so a busy server gets room)
RETRY_STATUS = {429, 500, 502, 503, 504}   # "too many requests" and temporary server trouble: worth another try
MAX_RETRY_AFTER = 120     # if the SEC says "come back in N seconds", wait at most this long
SEC_PAUSE_MINUTES = 30    # after a 403 (or 429s on every try), no SEC requests at all for this long
STATS = {"requests": 0, "retries": 0, "failures": 0, "documents": 0}   # counted for the summary at the end of each check
SEC_PAUSED = {"until": 0.0}   # time.time() until which SEC requests are paused (a dict, so get() can change it)
pause = time.sleep        # a name of its own, so the tests can skip the real waiting


class SecRefused(requests.HTTPError):
    """The SEC said 403 (refused), or SEC requests are paused after a refusal. Never retried."""


def retry_after_seconds(r):
    """The server's Retry-After header in seconds: a number, or a date (then how long until it). None if missing."""
    value = (r.headers or {}).get("Retry-After", "").strip()
    if value.isdigit():
        return int(value)
    try:
        from email.utils import parsedate_to_datetime
        return max(0, int(parsedate_to_datetime(value).timestamp() - time.time()))
    except (TypeError, ValueError, IndexError):
        return None


def get(url):
    """Every SEC request goes through here. It keeps the speed limit, retries the problems that usually pass
    (timeouts, dropped connections, 429 and 5xx answers) with growing waits, and never retries a 403."""
    if not USER_AGENT:   # the SEC blocks requests without a contact, so stop with a clear message instead
        raise SystemExit("Missing SEC_USER_AGENT. Add a line like this to the .env file in this folder:\n"
                         "  SEC_USER_AGENT=Your Name you@example.com")
    if time.time() < SEC_PAUSED["until"]:
        raise SecRefused(f"SEC requests are paused for {SEC_PAUSE_MINUTES} minutes after a refusal")
    refusals, problem = 0, None
    for attempt in range(len(RETRY_WAITS) + 1):
        pause(REQUEST_GAP)
        STATS["requests"] += 1
        wait = None
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
        except (requests.Timeout, requests.ConnectionError) as e:
            problem = e
        else:
            if r.status_code == 403:   # the SEC refuses: retrying would make it worse, so stop asking for a while
                STATS["failures"] += 1
                SEC_PAUSED["until"] = time.time() + SEC_PAUSE_MINUTES * 60
                raise SecRefused(f"403 from the SEC for {url}; SEC requests paused for {SEC_PAUSE_MINUTES} minutes", response=r)
            if r.status_code not in RETRY_STATUS:
                if r.status_code >= 400:
                    STATS["failures"] += 1   # a 404 and the like won't change by asking again
                r.raise_for_status()
                return r
            refusals += r.status_code == 429
            problem = requests.HTTPError(f"{r.status_code} from the SEC for {url}", response=r)
            wait = retry_after_seconds(r)
        if attempt == len(RETRY_WAITS):
            break   # that was the last try
        STATS["retries"] += 1
        pause(min(MAX_RETRY_AFTER, wait if wait is not None else RETRY_WAITS[attempt]))
    STATS["failures"] += 1
    if refusals == len(RETRY_WAITS) + 1:   # "too many requests" every single time: give the SEC a long rest
        SEC_PAUSED["until"] = time.time() + SEC_PAUSE_MINUTES * 60
    raise problem


DOC_CACHE = {}   # url -> answer, for the company being checked only; emptied before the next company, never saved


def get_document(url):
    """A filing document, downloaded once even if two readers want it (the numbers check and the text scan both read
    the latest report). Lives in memory only while one company is checked."""
    if url not in DOC_CACHE:
        DOC_CACHE[url] = get(url)
    return DOC_CACHE[url]


def get_ciks(tickers):
    """Turn tickers into the SEC's company ID numbers (CIKs)."""
    cache = DATA / "tickers_cache.json"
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
        amend = form.endswith("/A")
        form = SCHEDULES.get(form, AMENDS.get(form, form))
        if form not in FORMS:
            continue
        acc, doc = rec["accessionNumber"][i], rec["primaryDocument"][i]
        # a bank's own list also holds the 13Gs IT filed about stakes in other companies; those start with its own CIK
        if form in ("13G", "13D") and acc.split("-")[0] == cik.zfill(10):
            continue
        folder = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}"
        filings.append({
            "ticker": ticker, "company": data["name"], "form": form,
            "date": rec["filingDate"][i], "period": col("reportDate", i),
            "accession": acc, "link": f"{folder}/{doc}", "folder": folder,
            "doc": doc, "items": col("items", i), "new": False, **({"amend": amend} if form in ("13G", "13D", "4") else {}),
        })
    info = {
        "ticker": ticker, "name": data["name"], "cik": cik,
        "category": data.get("category") or "", "fye": data.get("fiscalYearEnd") or "",
        "deadline": next_deadline(last_report, data.get("category") or "", data.get("fiscalYearEnd") or ""),
        "more_files": bool(data["filings"].get("files")),   # older filings were moved to extra files (not fetched)
    }
    return info, filings


# ---------------- reading filings ----------------

def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def read_numbers(f, facts, metrics=None):
    """Before -> Now numbers for a 10-Q / 10-K, from the XBRL data the company tagged (METRICS unless told otherwise)."""
    want = (70, 110) if f["form"] == "10-Q" else (340, 380)
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out = []
    for label, concepts, unit, kind in (metrics or METRICS):
        for concept in concepts:
            rows = gaap.get(concept, {}).get("units", {}).get(unit, [])
            if kind == "flow":
                ok = lambda x: "start" in x and want[0] <= days_between(x["start"], x["end"]) <= want[1]
            elif kind == "ytd":   # any period; the longest one ending on the report date is the year to date
                ok = lambda x: "start" in x
            else:
                ok = lambda x: "start" not in x
            mine = [x for x in rows if x.get("accn") == f["accession"] and ok(x)]
            if not mine:
                continue
            now = max(mine, key=lambda x: (x["end"], days_between(x["start"], x["end"]) if "start" in x else 0))
            target = date.fromisoformat(now["end"]) - timedelta(days=365)
            older = [x for x in rows if ok(x) and abs((date.fromisoformat(x["end"]) - target).days) <= 20]
            if kind == "ytd":   # the same number of months, a year earlier
                length = days_between(now["start"], now["end"])
                older = [x for x in older if abs(days_between(x["start"], x["end"]) - length) <= 10]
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


def mdy_to_iso(text):
    """"11/27/2026" -> "2026-11-27"; anything else -> "" (left out rather than guessed)."""
    try:
        m, d, y = text.strip().split("/")
        return date(int(y), int(m), int(d)).isoformat()
    except (ValueError, AttributeError):
        return ""


def read_form144(f):
    """A Form 144: someone telling the SEC they plan to sell shares. It is filed on or before the sale day,
    and the Form 4 that reports the actual sale comes later. Who, how many shares, about what they're worth, when."""
    root = ET.fromstring(get(f"{f['folder']}/{f['doc'].split('/')[-1]}").content)
    for el in root.iter():   # drop the XML namespaces so the paths below stay short
        el.tag = el.tag.split("}")[-1]
    txt = lambda node, path: (node.findtext(path) or "").strip()
    num = lambda s: float(s.replace(",", "")) if s else 0.0
    # one block per class of shares to be sold; nearly always just one
    blocks = list(root.iter("securitiesInformation"))
    sold = [{"date": mdy_to_iso(txt(x, "saleDate")), "shares": num(txt(x, "amountOfSecuritiesSold")),
             "proceeds": num(txt(x, "grossProceeds"))} for x in root.iter("securitiesSoldInPast3Months")]
    return {
        "seller": txt(root, ".//nameOfPersonForWhoseAccountTheSecuritiesAreToBeSold"),
        "relationship": ", ".join(r.text.strip() for r in root.iter("relationshipToIssuer") if r.text and r.text.strip()),
        "shares": sum(num(txt(b, "noOfUnitsSold")) for b in blocks),
        "value": sum(num(txt(b, "aggregateMarketValue")) for b in blocks),
        "approx_date": mdy_to_iso(txt(blocks[0], "approxSaleDate")) if blocks else "",
        "notice_date": mdy_to_iso(txt(root, ".//noticeSignature/noticeDate")),
        # a sale under a pre-arranged 10b5-1 plan lists the day the plan was adopted
        "plan_dates": [d for d in (mdy_to_iso(p.text or "") for p in root.iter("planAdoptionDate")) if d],
        "sold_3m": [s for s in sold if s["date"]],
    }


def read_schedule13(f):
    """A Schedule 13G or 13D: someone owning more than 5% of a class of the company's shares. 13G is the short form for
    owners who certify they're passive (index funds, most banks); 13D is the longer one for everyone else.
    Only the newer XML versions (from 2025 on) can be read; older ones are HTML and are left out."""
    if not f["doc"].endswith(".xml"):
        return {"unreadable": "older filing, not in the SEC's structured format"}
    root = ET.fromstring(get(f"{f['folder']}/{f['doc'].split('/')[-1]}").content)
    for el in root.iter():   # drop the XML namespaces so the paths below stay short
        el.tag = el.tag.split("}")[-1]
    txt = lambda node, *paths: next(((node.findtext(p) or "").strip() for p in paths if (node.findtext(p) or "").strip()), "")
    num = lambda s: float(s.replace(",", "")) if s else None
    issuer = txt(root, ".//issuerInfo/issuerCik", ".//issuerInfo/issuerCIK").lstrip("0")
    if issuer and issuer != f["cik"].lstrip("0"):
        # filed by this company about its stake in a different one (a bank's own holdings, a fund it runs)
        return {"other_issuer": txt(root, ".//issuerInfo/issuerName")}
    people = []
    # 13G lists each owner in a coverPageHeaderReportingPersonDetails block, 13D in reportingPersonInfo
    for p in list(root.iter("coverPageHeaderReportingPersonDetails")) + list(root.iter("reportingPersonInfo")):
        people.append({"name": txt(p, "reportingPersonName"),
                       "shares": num(txt(p, "reportingPersonBeneficiallyOwnedAggregateNumberOfShares", "aggregateAmountOwned")),
                       "pct": num(txt(p, "classPercent", "percentOfClass"))})
    people = [p for p in people if p["name"] and p["pct"] is not None]
    return {"owners": people, "class": txt(root, ".//coverPageHeader/securitiesClassTitle"),
            "event_date": mdy_to_iso(txt(root, ".//eventDateRequiresFilingThisStatement", ".//dateOfEvent")),
            "amend": f.get("amend", False)}


def shares_text(p):
    return f"{p['shares']:,.0f}" if p["shares"] else "—"


def main_owner(stake):
    """A filing often lists the parent and its funds or affiliates; the one with the largest share speaks for it."""
    owners = (stake or {}).get("owners") or []
    return max(owners, key=lambda p: p["pct"]) if owners else None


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
    out = {"owner": nice_name(name), "role": role, "txs": txs, "plan_10b5_1": plan_10b5_1}
    if txt(root, "dateOfOriginalSubmission"):   # only on a 4/A: when the Form 4 it corrects was filed
        out["original_date"] = txt(root, "dateOfOriginalSubmission")
    return out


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

DOC_MAX_TRIES = 3   # a document that failed to download is tried again in later checks, at most this many times in all


def doc_due(f):
    """Should this filing's actual document be read (again) in this check? Kept apart from fetch_document so the
    tests can ask it directly. "failed" (the download broke) and "nothing found" (read fine, nothing to point to)
    are different: only a failure is tried again, a limited number of times."""
    if f["form"] not in ("10-Q", "10-K", "8-K", "4", "144", "13G", "13D"):
        return False
    if f["date"] < (date.today() - timedelta(days=READ_DAYS)).isoformat():
        return False
    if f["form"] in ("144", "13G", "13D"):   # planned sales and 5%+ owners: only recent ones, and only when there's data to check
        if f["date"] < (date.today() - timedelta(days=DOC_DAYS)).isoformat():
            return False
        if f["form"] == "144" and not (f.get("planned") or {}).get("shares"):
            return False
        if f["form"] != "144" and not (f.get("stake") or {}).get("owners"):
            return False
    if f["form"] == "4" and not (f.get("insider") or {}).get("txs"):
        return False   # nothing traded, nothing to point to
    if f.get("doc_status") == "failed":
        return f.get("doc_fails", 0) < DOC_MAX_TRIES
    if f.get("doc_read_v") != DOC_VERSION:
        return True    # never read, or read by an older reader
    if "doc_status" not in f and not f.get("doc_read"):
        return True    # saved before statuses existed: an empty reading may have been a failed download, so one more try
    if f["form"] == "4" and not f.get("doc_read") and f.get("f4_retry") != F4_RETRY:
        return True    # a newer Form 4 reader (F4_RETRY) may manage what the old one couldn't
    if f["form"] in ("10-Q", "10-K") and f.get("number_check_v") != NUMBER_CHECK_V:
        return True    # read again with the newer number check (scale and rounding), once
    if f["form"] in ("144", "13G", "13D") and f.get("owner_doc_v") != OWNER_DOC_V:
        return True    # read again with the newer Form 144 / Schedule 13 reader, once
    return False


def fetch_document(f):
    """Read the real filing document (once; the result is saved): reports, 8-Ks, and Form 4s with trades.
    Only the matched lines and a few around them are kept, never the whole document."""
    if not doc_due(f):
        return
    try:
        reader = {"4": read_form4_document, "144": read_form144_document,
                  "13G": read_schedule13_document, "13D": read_schedule13_document}.get(f["form"], read_document)
        result = reader(f)
    except Exception as e:
        # not marked as read, so a later check tries again (up to DOC_MAX_TRIES); an earlier reading, if any, is kept
        f["doc_status"] = "failed"
        f["doc_fails"] = f.get("doc_fails", 0) + 1
        f["doc_error"] = str(e)[:200]
        again = "will try again next check" if f["doc_fails"] < DOC_MAX_TRIES else f"gave up after {f['doc_fails']} tries"
        print(f"  couldn't read the text of {f['ticker']} {f['form']} {f['accession']} ({again}): {e}")
        return
    STATS["documents"] += 1
    f["doc_read"] = result
    f["doc_read_v"] = DOC_VERSION
    if f["form"] == "4":
        f["f4_retry"] = F4_RETRY
    if f["form"] in ("10-Q", "10-K"):
        f["number_check_v"] = NUMBER_CHECK_V
    if f["form"] in ("144", "13G", "13D"):
        f["owner_doc_v"] = OWNER_DOC_V
    f["doc_status"] = "read" if result else "nothing found"
    f.pop("doc_fails", None)
    f.pop("doc_error", None)
    if not result:
        print(f"  read {f['ticker']} {f['form']} {f['accession']} but found nothing to point to")


def recent(f):
    return f["date"] >= (date.today() - timedelta(days=DOC_DAYS)).isoformat()


def scan_report_text(f, prev):
    """Latest 10-Q/10-K: red-flag phrases, and risk-factor paragraphs compared with `prev`
    (the company's previous filing of the same form). Saves only quotes and counts, not the document."""
    lines, _ = html_lines(get_document(f["link"]).text)   # usually already downloaded by read_document
    scan = {"v": sec_text.VERSION, "flags": sec_text.red_flags(lines), "rf": None}
    paras, status = sec_text.risk_factor_paragraphs(lines)
    if not prev:
        scan["rf"] = {"status": f"no earlier {f['form']} to compare with"}
    elif status != "ok":
        scan["rf"] = {"status": "couldn't find the risk-factors section in this filing"}
    else:
        old_paras, old_status = sec_text.risk_factor_paragraphs(html_lines(get_document(prev["link"]).text)[0])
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


def check_summary(stats, filings, checked, failed):
    """A few plain lines for the end of a check: how much was asked of the SEC, and what's still waiting."""
    plural = lambda n, word: f"{n} {word}{'' if n == 1 else 's'}"
    not_read = sum(1 for f in filings if not f.get("read"))
    retry = sum(1 for f in filings if f.get("doc_status") == "failed" and f.get("doc_fails", 0) < DOC_MAX_TRIES)
    gave_up = sum(1 for f in filings if f.get("doc_status") == "failed" and f.get("doc_fails", 0) >= DOC_MAX_TRIES)
    lines = [f"Check summary: {checked} companies checked, {plural(stats['requests'], 'SEC request')}, "
             f"{plural(stats['documents'], 'document')} read, {plural(stats['retries'], 'retry').replace('retrys', 'retries')}, "
             f"{stats['failures']} failed."]
    waiting = []
    if failed:
        waiting.append(f"{plural(len(failed), 'company')} couldn't be checked ({', '.join(failed)})".replace("companys", "companies"))
    if not_read:
        waiting.append(f"{plural(not_read, 'filing')} not read yet")
    if retry:
        waiting.append(f"{plural(retry, 'document')} to try again next check")
    if gave_up:
        waiting.append(f"{plural(gave_up, 'document')} given up on after {DOC_MAX_TRIES} tries")
    lines.append("Waiting: " + "; ".join(waiting) + "." if waiting else "Nothing waiting.")
    return "\n".join(lines)


def pick_filings(filings, since, form4_since=None):
    """Which of a company's filings (newest first, as the SEC lists them) this check reads.
    The latest few of each form, as always (the cap only trims the often huge pile of Form 4s), PLUS every watched
    filing since `since`, the day of the company's last complete check, so a long break never leaves a gap,
    PLUS every Form 4 since `form4_since`, the day after the newest SEC insider data set ends, so the history
    (sources/insider_history.py) and the saved Form 4s join up without a hole between them."""
    keep = ([f for f in filings if f["form"] in ("10-Q", "10-K")][:2] + [f for f in filings if f["form"] == "8-K"][:6]
            + [f for f in filings if f["form"] == "4"][:KEEP_PER_COMPANY]
            + [f for f in filings if f["form"] == "144"][:KEEP_144]
            + [f for f in filings if f["form"] in ("13G", "13D")][:KEEP_13]
            + [f for f in filings if f["form"] in REPORT_AMENDMENTS][:KEEP_AMENDMENTS])
    if since:
        taken = {f["accession"] for f in keep}
        keep += [f for f in filings if f["form"] in FORMS and f["date"] >= since and f["accession"] not in taken]
    if form4_since:
        taken = {f["accession"] for f in keep}
        keep += [f for f in filings if f["form"] == "4" and f["date"] >= form4_since and f["accession"] not in taken]
    keep.sort(key=lambda f: f["date"], reverse=True)
    return keep


def list_misses_some(filings, since, full_list):
    """True if the SEC's list of recent filings stops after `since`, so filings from the gap aren't in it.
    The list holds about the last 1,000 filings; full_list says older ones were moved to extra files."""
    return bool(since and full_list and filings and min(f["date"] for f in filings) > since)


def link_amendments(filings):
    """Connect amendments to what they amend, in one company's saved filings, so nothing is counted twice.
    - A 4/A restates the whole Form 4: it replaces the original Form 4 filed on its "date of original submission" by
      the same insider. The original's trades move to "insider_superseded" (kept, not deleted), so every part of the
      crawler that adds up trades (it looks for "insider") now sees only the corrected ones.
    - A 10-K/A, 10-Q/A or 8-K/A is linked to the latest earlier filing of the same form for the same period. It is
      only shown and linked: its numbers never replace the original's (many amendments only add one part).
    If the original isn't saved, the amendment stands on its own. Running this twice changes nothing."""
    for a in filings:
        if a.get("amends"):
            continue
        if a["form"] == "4" and a.get("amend") and (a.get("insider") or {}).get("original_date"):
            owner, when = a["insider"]["owner"], a["insider"]["original_date"]
            orig = next((x for x in filings if x["form"] == "4" and x["accession"] != a["accession"] and x["date"] == when
                         and (x.get("insider") or x.get("insider_superseded") or {}).get("owner") == owner), None)
            if orig:
                a["amends"] = orig["accession"]
                orig["superseded_by"] = a["accession"]
                if "insider" in orig:
                    orig["insider_superseded"] = orig.pop("insider")
        elif a["form"] in REPORT_AMENDMENTS:
            base = a["form"][:-2]
            same = [x for x in filings if x["form"] == base and x.get("period") == a.get("period") and x["date"] <= a["date"]]
            if same:
                orig = max(same, key=lambda x: x["date"])
                a["amends"] = orig["accession"]
                orig.setdefault("amended_by", [])
                if a["accession"] not in orig["amended_by"]:
                    orig["amended_by"].append(a["accession"])


F4_VERSION = 4   # v4: shares owned after each trade. Bump when read_form4 learns something new, so saved Form 4s get re-read once
                 # 2 = skips stakes in other companies, 3 = reads the 10b5-1 plan checkbox


def upgrade_form4s(known, ciks):
    """Re-read every saved Form 4 that an older read_form4 read, so all of them have the same fields.
    Runs once after an upgrade (about 0.2 seconds per filing), then never again."""
    old = [f for f in known.values() if f["form"] == "4" and f.get("read") and f.get("f4v") != F4_VERSION
           and f["ticker"] in ciks and not f.get("superseded_by")]   # a replaced Form 4 stays replaced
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


def outside_data(public=False):
    """The saved outside sources, for the findings and the dashboard.
    public=True leaves out FINRA (short volume and short interest): its terms allow personal use only."""
    # FRED isn't here on purpose: its numbers are never saved (fetched fresh by --serve instead)
    history = load_cache(INSIDER_HISTORY_FILE)   # SEC data, public
    return {"news": load_news(), "shorts": load_cache(SHORTS_FILE), "frames": load_cache(FRAMES_FILE),
            "short_interest": load_cache(SHORT_INTEREST_FILE), "insider_history": history} if not public else \
        {"news": load_news(), "frames": load_cache(FRAMES_FILE), "insider_history": history}


LOCK_FILE = DATA / "crawler.lock"


def check(ciks):
    """One full check, but only if no other check is running (a scheduled one and one you started yourself,
    for example): two at once could go over the SEC's 10-requests-a-second limit. Returns False if it skipped."""
    with open(LOCK_FILE, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)   # NB: don't wait, just say if it's taken
        except BlockingIOError:
            print("Another check is already running, so this one is skipped (the SEC allows 10 requests a second in all).")
            return False
        run_check(ciks)
        return True   # the lock is let go when the file closes


def run_check(ciks):
    old = json.loads(DATA_FILE.read_text()) if DATA_FILE.exists() else None
    first_run = old is None
    known = {f["accession"]: f for f in (old or {}).get("filings", [])}
    companies = (old or {}).get("companies", {})
    for f in known.values():
        f["new"] = False
    upgrade_form4s(known, ciks)
    # a form type the crawler only just started saving: its filings aren't "new", they're just newly collected
    known_forms = {f["form"] for f in known.values()}
    # the day each company's last check went through completely: everything filed since then is read this time
    last_ok = {t: (c or {}).get("last_ok") for t, c in companies.items()}

    new, companies_failed, checked = [], [], 0   # (the news step below has its own "failed" count)
    for key in STATS:   # count this check only (--loop runs many checks in one go)
        STATS[key] = 0
    history = load_cache(INSIDER_HISTORY_FILE)
    try:   # an SEC source, so through get(); each quarter's file is downloaded once
        got = insider_history.refresh(history, get, {str(c).lstrip("0"): t for t, c in ciks.items()})
        if got:
            INSIDER_HISTORY_FILE.write_text(json.dumps(history))
        print(f"Insider history (SEC data sets): " + (f"{got} quarter(s) saved, " if got else "up to date, ")
              + f"{len(history.get('filings', {}))} Form 4s through {history.get('through')}.")
    except Exception as e:
        print(f"Couldn't get the SEC insider data sets: {e}")
    # every Form 4 after the newest data set is read by this check, so the two join up
    form4_since = ((date.fromisoformat(history["through"]) + timedelta(days=1)).isoformat()
                   if history.get("through") else None)
    for n, (ticker, cik) in enumerate(ciks.items(), 1):
        print(f"  [{n}/{len(ciks)}] {ticker}", end="\r", flush=True)
        DOC_CACHE.clear()   # the previous company's documents aren't needed any more
        try:
            info, filings = company_info(ticker, cik)
            old_history = (companies.get(ticker) or {}).get("history")   # info replaces the old record, so carry it over
            info["last_ok"] = last_ok.get(ticker)   # set to today only once this company's check has gone through
            companies[ticker] = info
            facts = None
            since = last_ok.get(ticker)
            keep = pick_filings(filings, since, form4_since)
            # Form 4s added only to fill the gap after the insider data sets are older news, not new filings
            backfill = {f["accession"] for f in keep} - {f["accession"] for f in pick_filings(filings, since)}
            if list_misses_some(filings, since, info.get("more_files")):
                print(f"  {ticker}: the SEC's recent list doesn't reach back to the last check ({since}); "
                      f"older filings from the gap aren't fetched")
            for f in keep:
                f["cik"] = cik
                if f["accession"] in known and known[f["accession"]].get("read"):
                    old_f = known[f["accession"]]
                    if old_f["form"] in ("10-Q", "10-K") and old_f.get("evidence_v") != EVIDENCE_V:
                        try:   # a report saved before evidence lines existed: get them before its document is re-read
                            if facts is None:
                                facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
                            old_f["evidence_numbers"] = read_numbers(old_f, facts, EVIDENCE_METRICS)
                            old_f["evidence_v"] = EVIDENCE_V
                            old_f["number_check_v"] = None   # read the document again, to find the new lines
                        except Exception as e:   # the document is still read, just without the evidence lines
                            print(f"  couldn't get {ticker}'s evidence numbers: {e}")
                    fetch_document(old_f)   # older saved filings may not have their text read yet
                    continue
                f["new"] = (not first_run and f["accession"] not in known and f["form"] in known_forms
                            and f["accession"] not in backfill)
                try:
                    if f["form"] in ("10-Q", "10-K"):
                        if facts is None:
                            facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
                        f["numbers"] = read_numbers(f, facts)
                        f["evidence_numbers"] = read_numbers(f, facts, EVIDENCE_METRICS)
                        f["evidence_v"] = EVIDENCE_V
                    elif f["form"] == "4":
                        f["insider"] = read_form4(f); f["f4v"] = F4_VERSION
                    elif f["form"] == "144":
                        f["planned"] = read_form144(f)
                    elif f["form"] in ("13G", "13D"):
                        f["stake"] = read_schedule13(f)
                    # 10-K/A, 10-Q/A, 8-K/A: nothing to read; they're linked to the filing they amend below
                    f["read"] = True
                    fetch_document(f)
                except Exception as e:  # keep going; it'll show "Not read yet" and retry next check
                    print(f"  couldn't read {ticker} {f['form']} {f['accession']}: {e}")
                    f["read"] = False
                known[f["accession"]] = f
                if f["new"]:
                    new.append(f)
            link_amendments([x for x in known.values() if x["ticker"] == ticker])   # amendments <-> what they amend
            # saved filings no longer in the recent pile: a failed (or old, empty) document reading gets its retries too
            kept = {f["accession"] for f in keep}
            for old_f in [x for x in known.values() if x["ticker"] == ticker and x["accession"] not in kept and x.get("read")]:
                fetch_document(old_f)   # does nothing unless doc_due() says so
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
            if all(known[f["accession"]].get("read") for f in keep):
                info["last_ok"] = date.today().isoformat()   # nothing left behind: next time, start from today
        except SecRefused as e:   # the SEC said no: stop asking it for anything else in this check
            print(f"Stopped the SEC part at {ticker}: {e}")
            companies_failed += list(ciks)[n - 1:]   # this company and every one after it weren't checked
            break
        except requests.RequestException as e:
            print(f"Error checking {ticker}: {e}")
            companies_failed.append(ticker)
        else:
            checked += 1

    print(" " * 40, end="\r")   # clear the progress counter
    DOC_CACHE.clear()   # free the last company's documents
    filings = sorted(known.values(), key=lambda f: f["date"], reverse=True)
    DATA_FILE.write_text(json.dumps({"filings": filings, "companies": companies}, indent=1))
    news = load_news()
    try:   # news is an outside source: if GDELT is down, the SEC part still finishes
        print("Checking news (GDELT, one request every 10 seconds)...")
        done, failed = news_source.refresh(news, list(ciks), NEWS_BUDGET_MIN,
                                           save=lambda: NEWS_FILE.write_text(json.dumps(news, indent=1)))
        NEWS_FILE.write_text(json.dumps(news, indent=1))
        print(f"News: {done} companies updated" + (f", {failed} couldn't be fetched" if failed else "") + ".")
    except Exception as e:
        print(f"Couldn't check news: {e}")
    shorts = load_cache(SHORTS_FILE)
    try:
        got = short_source.refresh(shorts, list(ciks))
        SHORTS_FILE.write_text(json.dumps(shorts))
        print(f"Short volume (FINRA): {got} new trading day{'s' if got != 1 else ''} saved.")
    except Exception as e:
        print(f"Couldn't check FINRA short volume: {e}")
    short_interest = load_cache(SHORT_INTEREST_FILE)
    try:   # a different number from short volume: shares sold short and not yet bought back, twice a month
        got = short_interest_source.refresh(short_interest, list(ciks))
        SHORT_INTEREST_FILE.write_text(json.dumps(short_interest))
        print(f"Short interest (FINRA): " + (f"{got} new report{'s' if got != 1 else ''} saved." if got else "already up to date."))
    except Exception as e:
        print(f"Couldn't check FINRA short interest: {e}")
    frames = load_cache(FRAMES_FILE)
    try:   # an SEC source, so it goes through get(); once a day is enough
        got = frames_source.refresh(frames, get)
        FRAMES_FILE.write_text(json.dumps(frames))
        print(f"All large companies (SEC frames): " + (f"{got} frames saved." if got else "already up to date today."))
    except Exception as e:
        print(f"Couldn't get SEC frames: {e}")
    holdings = load_cache(HOLDINGS_13F_FILE)
    try:   # an SEC source (big funds' quarterly holdings); downloads only when the SEC publishes a new data set
        got = holdings_source.refresh(holdings, get, companies, filings)
        HOLDINGS_13F_FILE.write_text(json.dumps(holdings))
        print("Big funds (SEC 13F): " + (f"{got} companies summarized ({holdings['windows'][0]})." if got else "already up to date."))
    except Exception as e:
        print(f"Couldn't get SEC 13F holdings: {e}")
    try:   # findings are extra; if they break, the dashboard and notes still get made
        found, stats = findings.build_findings(filings, SECTOR_OF, FLAGGED_8K, companies, news=news, shorts=shorts, frames=frames,
                                                       short_interest=short_interest, insider_history=history)
        # before saving over the old findings: alert about high-strength ones that weren't there last time
        old = json.loads(FINDINGS_FILE.read_text())["findings"] if FINDINGS_FILE.exists() else None
        finding_alerts.alert_new(old, found)
        try:   # the log is a record for you; if it breaks, the check carries on
            logged = findings_log.update_log(found, FINDINGS_LOG_FILE, today=date.today().isoformat())
            print(f"Findings log: {logged['logged']} new line(s)" +
                  (" (" + ", ".join(f"{n} {why}" for why, n in logged["kinds"].items()) + ")" if logged["kinds"] else "") + ".")
        except Exception as e:
            print(f"Couldn't update the findings log: {e}")
        FINDINGS_FILE.write_text(json.dumps({"findings": found, "sector_stats": stats}, indent=1))
        counts = {s: sum(1 for x in found if x["strength"] == s) for s in ("high", "medium", "low")}
        print(f"Findings: {len(found)} ({counts['high']} high, {counts['medium']} medium, {counts['low']} low). "
              f"Run python3 -m findings to see them.")
    except Exception as e:
        print(f"Couldn't build findings: {e}")
    write_dashboard(filings, {t: companies[t] for t in ciks if t in companies})
    try:
        import notes   # imported here, once this file is fully loaded, because notes.py borrows helpers from it
        notes.write_notes(filings, {t: companies[t] for t in ciks if t in companies})
    except Exception as e:   # the notes are a bonus; never let them stop the crawler
        print(f"Couldn't update the Markdown notes: {e}")

    if first_run:
        print(f"First run: read {len(filings)} recent filings. Dashboard is open.")
    elif new:
        for f in new:
            print(f"NEW: {f['ticker']} filed a {f['form']} on {f['date']}: {summary(f)}\n     {f['link']}")
    else:
        print(time.strftime("%H:%M") + " no new filings")
    print(check_summary(STATS, filings, checked, companies_failed))   # SEC requests here include the frames step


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


def amendment_note(f):
    """One plain line about an amendment or a replaced Form 4, or "" if it's neither."""
    if f.get("superseded_by"):
        return "Corrected by a later amendment (4/A); only the corrected trades are counted"
    if f["form"] in REPORT_AMENDMENTS:
        what = f"{f['form'][:-2]} for the period ending {f['period']}" if f.get("period") else f"earlier {f['form'][:-2]}"
        return f"Amends the {what}" if f.get("amends") else f"Amends an {what} that isn't saved here"
    return ""


def summary(f):
    if amendment_note(f):
        return amendment_note(f)
    if not f.get("read") and f["form"] in ("10-Q", "10-K", "4", "144", "13G", "13D"):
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
        who = ("Corrected (4/A): " if f.get("amend") else "") + ins["owner"] + (f" ({ins['role']})" if ins["role"] else "")
        buys, sales, bsh, ssh = insider_totals(ins)
        if sales and sales >= buys:
            return f"{who} sold {ssh:,.0f} shares for {money(sales)}"
        if buys:
            return f"{who} bought {bsh:,.0f} shares for {money(buys)}"
        kinds = sorted({t["label"] for t in ins["txs"]}) or ["No stock traded (options only)"]
        return f"{who}: {', '.join(kinds).lower()}"
    if f["form"] in ("13G", "13D") and f.get("stake"):
        st = f["stake"]
        if st.get("other_issuer"):
            return f"Not about {f['ticker']}: {f['ticker']} reporting its stake in {st['other_issuer'].title()}"
        if st.get("unreadable"):
            return "Older format, not read"
        top = main_owner(st)
        if not top:
            return "No owner listed"
        when = f" as of {nice_date(st['event_date'])}" if st["event_date"] else ""
        return (f"{findings.plain_name(top['name'])} {'reports' if st['amend'] else 'newly reports'} {top['pct']:g}% "
                f"of the {findings.share_class(st['class'])}{when}")
    if f["form"] == "144" and f.get("planned"):
        p = f["planned"]
        who = p["seller"].title() + (f" ({p['relationship']})" if p["relationship"] else "")
        when = f" around {nice_date(p['approx_date'])}" if p["approx_date"] else ""
        return f"{who} plans to sell {p['shares']:,.0f} shares, about {money(p['value'])}{when}"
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
    if f["form"] == "144" and f.get("planned"):
        return "red"   # a sale, even if it hasn't happened yet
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
    if amendment_note(f):
        return f'<p class="muted">{e(amendment_note(f))}.</p>'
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
    if f["form"] in ("13G", "13D"):
        st = f.get("stake") or {}
        if not f.get("read"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        if st.get("other_issuer") or st.get("unreadable") or not st.get("owners"):
            return f'<p class="muted">{e(summary(f))}.</p>'
        rows = "".join(f'<tr><td>{e(p["name"])}</td><td>{shares_text(p)}</td>'
                       f'<td>{p["pct"]:g}%</td></tr>' for p in st["owners"])
        what = ("A 13D is the longer form, for 5%+ owners who don't certify that they are passive investors."
                if f["form"] == "13D" else "A 13G is the short form for 5%+ owners who certify that they are passive investors.")
        return (f'<table><thead><tr><th>Owner</th><th>Shares</th><th>Of the class</th></tr></thead><tbody>{rows}</tbody></table>'
                f'<p class="muted small">{e(what)} {"This one updates an earlier filing." if st["amend"] else "This is the first filing, not an update."} '
                f'Class: {e(st["class"] or "not given")}. As of {e(nice_date(st["event_date"]) or "a date not given")}.</p>')
    if f["form"] == "144":
        if not f.get("planned"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        p = f["planned"]
        who = e(p["seller"].title()) + (f' · <span class="muted">{e(p["relationship"])}</span>' if p["relationship"] else "")
        rows = (f'<tr class="sale"><td>{e(nice_date(p["approx_date"]) or "not given")}</td><td><span class="dot"></span>Planned sale</td>'
                f'<td>{p["shares"]:,.0f}</td><td>—</td><td>{money(p["value"]) if p["value"] else "—"}</td></tr>')
        rows += "".join(f'<tr><td>{e(nice_date(s["date"]))}</td><td>Sold in the 3 months before</td><td>{s["shares"]:,.0f}</td>'
                        f'<td>—</td><td>{money(s["proceeds"]) if s["proceeds"] else "—"}</td></tr>' for s in p["sold_3m"])
        plan = (f'<p class="muted small">Says it is under a trading plan adopted {e(", ".join(nice_date(d) for d in p["plan_dates"]))}.</p>'
                if p["plan_dates"] else "")
        return (f'<p class="who">{who}</p><table><thead><tr><th>Date</th><th>Type</th><th>Shares</th><th>Price</th><th>Value</th>'
                f'</tr></thead><tbody>{rows}</tbody></table>{plan}'
                '<p class="muted small">A Form 144 is a notice of a planned sale. The value is the seller\'s estimate on the notice day. '
                'The Form 4 filed after the sale says what actually happened.</p>')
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
    if d and f["form"] in ("144", "13G", "13D"):
        # the real Form 144 / Schedule 13: what it says, checked against the saved numbers
        obs, first = [], next((h["k"] for h in d["hits"] if h["checkable"]), None)
        if f["form"] == "144" and f.get("planned") and first:
            pl = f["planned"]
            obs.append({"key": first, "text": f"Plans to sell {money(pl['value'])} of stock",
                        "detail": f"{pl['shares']:,.0f} shares" + (f", around {pl['approx_date']}" if pl.get("approx_date") else "")})
        elif f.get("stake") and first:
            top = main_owner(f["stake"])
            if top:
                obs.append({"key": first, "text": f"{top['pct']:g}% of the class", "detail": f"{top['name']}"})
        hits = {h["k"]: h for h in d["hits"]}
        view = [{"type": "hit", "h": hits[v["k"]]} if v["type"] == "hit" else v for v in d["view"]]
        return {**base, "kind": "doc", "sec": True, "pages": d["pages"], "asked": d["asked"], "words": d["asked"],
                "hits": d["hits"], "missing": d["missing"], "observations": obs, "view": view}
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


def write_dashboard(filings, companies, updating=False, public=False):
    """public=True: the copy for a public website, in public/index.html. It leaves out FINRA data and the FRED
    slot, never refreshes itself, and refuses to save if FINRA content got in anyway."""
    e = html.escape
    looping = "--loop" in sys.argv and not public
    updating = updating and not public
    tickers = list(companies)
    by_acc = {f["accession"]: f for f in filings}

    # findings: worked out fresh from the saved filings every time (it takes a few milliseconds)
    try:
        found, fstats = findings.build_findings(filings, {t: SECTOR_OF.get(t, "Other") for t in companies}, FLAGGED_8K, companies, **outside_data(public))
        fstats["public"] = public
        fstats["holdings_13f"] = load_cache(HOLDINGS_13F_FILE).get("companies", {})   # public SEC data, fine in both copies
    except Exception as ex:   # never let findings stop the dashboard
        print(f"Couldn't build findings for the dashboard: {ex}")
        found, fstats = [], {"public": public}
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
    sector_of = {t: SECTOR_OF.get(t, "Other") for t in companies}
    try:   # the insider tape and the data coverage table: extras, so a problem in one never stops the page
        tape_html = tape_view.insider_tape(filings, sector_of)
    except Exception as ex:
        print(f"Couldn't draw the insider tape: {ex}")
        tape_html = f'<p class="muted">Couldn\'t draw the insider tape: {e(str(ex))}</p>'
    try:   # the Compare tab: two companies side by side, from what's already saved (dashboard/compare.py)
        conv = fstats.get("convergence") or {}
        first_two = [p["ticker"] for p in big_picture.ranked_companies(found, conv)][:2]
        compare_html = compare_view.render(found, filings, companies, sector_of, conv, money, timeline_svg, first_two)
    except Exception as ex:
        print(f"Couldn't draw the Compare tab: {ex}")
        compare_html = f'<div class="sec-h" id="compareSec"><h2>Compare</h2><p class="muted">Couldn\'t draw it: {e(str(ex))}</p></div>'
    try:   # the Big picture tab: a summary of everything above (dashboard/big_picture.py)
        # the findings log stays off the public copy (it holds FINRA-based findings too)
        big_html = big_picture.render(found, fstats, filings, sector_of, list(SECTORS),
                                      None if public else findings_log.read_log(FINDINGS_LOG_FILE))
    except Exception as ex:
        print(f"Couldn't draw the Big picture: {ex}")
        big_html = f'<div class="sec-h" id="bigPicture"><h2>Big picture</h2><p class="muted">Couldn\'t draw it: {e(str(ex))}</p></div>'
    try:
        coverage_html = coverage_view.coverage(filings, companies, outside_data(public), public,
                                               {"4": KEEP_PER_COMPANY, "144": KEEP_144, "13": KEEP_13})
    except Exception as ex:
        print(f"Couldn't draw the data coverage table: {ex}")
        coverage_html = f'<p class="muted">Couldn\'t draw the data coverage table: {e(str(ex))}</p>'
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
        if (f.get("stake") or {}).get("other_issuer"):
            continue   # the company's own stake in another company: saved (so it isn't fetched again), not listed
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
            .replace("__PANELS_CSS__", tape_view.CSS + big_picture.CSS + compare_view.CSS + ("" if public else controls.CSS) + heatmap_view.CSS + coverage_view.CSS + command_bar.CSS)
            .replace("__RUN_BTN__", "" if public else controls.BUTTON_HTML)    # the public page can't run anything
            .replace("__RUN_PANEL__", "" if public else controls.PANEL_HTML)
            .replace("__CMD_BTN__", command_bar.CMD_BTN)
            .replace("__CMD_HTML__", command_bar.CMD_HTML)
            .replace("__TAPE__", tape_html)
            .replace("__SPIDER_COLORS__", themes.SPIDERS_JSON)   # the live crawl's colours (dashboard/themes.py)
            .replace("__SPIDER_BAR__", themes.SPIDER_BAR)
            .replace("__BIG_PICTURE__", big_html)
            .replace("__COMPARE__", compare_html)
            .replace("__COVERAGE__", coverage_html)
            .replace("__SETTINGS_HEAD__", dashboard_settings.HEAD_JS)
            .replace("__SETTINGS_BTN__", dashboard_settings.BUTTON_HTML)
            .replace("__SETTINGS_CSS__", dashboard_settings.CSS)
            .replace("__SETTINGS_JS__", dashboard_settings.JS)
            .replace("__SETTINGS_PANEL__", dashboard_settings.PANEL_HTML)
            .replace("__FINDINGS__", findings_html)
            .replace("__FINDINGS_JS__", findings_view.JS.replace("__FDOCS__", json.dumps(fdocs).replace("</", "<\\/")) + tape_view.JS + compare_view.JS + command_bar.JS + ("" if public else controls.JS))
            .replace("__ROWS__", "".join(rows) or '<div class="empty">No filings yet.</div>'))
    if public:
        page = page.replace("Data from SEC EDGAR, FINRA and GDELT.", 'Data from <a href="https://www.sec.gov/search-filings/edgar-application-programming-interfaces">SEC EDGAR</a> and '
                            'news counts from <a href="https://www.gdeltproject.org/">The GDELT Project</a>.')
        # a last check: FINRA's data must never go online. Filings can name FINRA (it regulates brokers), so this
        # looks for the crawler's own FINRA parts: links to FINRA's files and the short volume/interest labels
        leaks = [m for m in PUBLIC_NEVER if m in page]
        if leaks:
            raise SystemExit(f"Stopped: the public page still has FINRA data ({', '.join(leaks)}), so it wasn't saved.")
        PUBLIC_PAGE.parent.mkdir(exist_ok=True)
        PUBLIC_PAGE.write_text(page, encoding="utf-8")
        return
    DASHBOARD.write_text(page, encoding="utf-8")


# the tab icon: the logo's sheet of microfiche film, one frame lit amber (an inline SVG, so no extra file)
FAVICON = "data:image/svg+xml," + ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%230f1923'/><rect x='4.5' y='7.5' width='23' height='17' rx='2.5' fill='none' stroke='%23e9eef3' stroke-width='2'/><rect x='7.5' y='10.5' width='5' height='5' rx='.6' fill='%23f0b45a'/><rect x='13.5' y='10.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='19.5' y='10.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='7.5' y='16.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='13.5' y='16.5' width='5' height='5' rx='.6' fill='%234a6178'/><rect x='19.5' y='16.5' width='5' height='5' rx='.6' fill='%234a6178'/></svg>")

def serve():
    """--serve: show the saved dashboard through the local server (server.py), which adds fresh FRED numbers.
    No SEC check unless --loop is given too."""
    import server   # only needed here
    saved = json.loads(DATA_FILE.read_text()) if DATA_FILE.exists() else None
    if not saved:
        raise SystemExit("Nothing saved yet: run python3 sec_crawler.py once first.")
    write_dashboard(saved["filings"], {t: saved["companies"][t] for t in TICKERS if t in saved["companies"]})
    # the page's Run buttons do the checking now; --loop just starts "Keep checking" switched on
    url = server.start(DASHBOARD, CHECK_EVERY_MINUTES, loop="--loop" in sys.argv)
    print(f"Dashboard: {url}  (only this computer can open it; Ctrl+C stops it)")
    print("Use the Run button at the top of the page to check, keep checking, or fill in news.")
    webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nStopped. The economy numbers were only in memory, so nothing about them was saved.")


def news_only():
    """--news: only fill in news from GDELT (no SEC requests), for up to an hour, then save. Ctrl+C saves too."""
    news = load_news()
    print("Filling in news from GDELT (one request every 10 seconds; it often asks to slow down)...")
    try:
        done, failed = news_source.refresh(news, TICKERS, budget_minutes=60,
                                           save=lambda: NEWS_FILE.write_text(json.dumps(news, indent=1)))
        print(f"News: {done} companies updated" + (f", {failed} couldn't be fetched" if failed else "") + ".")
    except KeyboardInterrupt:
        print("\nStopped; saving what was fetched.")
    NEWS_FILE.write_text(json.dumps(news, indent=1))
    have = sum(1 for t in TICKERS if news.get(t, {}).get("status") == "ok")
    print(f"{have} of {len(TICKERS)} companies have news now. Rebuild the page with python3 sec_crawler.py --serve.")


if __name__ == "__main__" and "--daily" in sys.argv:
    # the scheduled run (schedule.py): one check, no browser window; its output goes to logs/daily.log
    print(f"\n==== Daily check, {datetime.now():%Y-%m-%d %H:%M} ====")
    check(get_ciks(TICKERS))
    sys.exit()

if __name__ == "__main__" and "--rebuild" in sys.argv:
    # the page again from saved data, findings worked out fresh (no SEC requests); the Run panel's "Rebuild" button
    saved = json.loads(DATA_FILE.read_text())
    write_dashboard(saved["filings"], {t: saved["companies"][t] for t in TICKERS if t in saved["companies"]})
    print(f"Rebuilt {DASHBOARD.name} from saved data: {len(saved['filings'])} filings.")
    sys.exit()

def news_all():
    """--news-all: news rounds until every watched company has counts (up to 6 hours, pausing when GDELT refuses)."""
    news = load_news()
    save = lambda: NEWS_FILE.write_text(json.dumps(news, indent=1))
    print("Filling in news for every company. GDELT often refuses bursts, so this pauses and tries again.")
    try:
        left = news_source.fill_all(news, TICKERS, save=save)
    except KeyboardInterrupt:
        print("\nStopped; saving what was fetched.")
        left = len(news_source.missing(news, TICKERS))
    save()
    print(f"{len(TICKERS) - left} of {len(TICKERS)} companies have news now. Rebuilding the page...")
    saved = json.loads(DATA_FILE.read_text())
    write_dashboard(saved["filings"], {t: saved["companies"][t] for t in TICKERS if t in saved["companies"]})


if __name__ == "__main__" and "--news-all" in sys.argv:
    news_all()
    sys.exit()

if __name__ == "__main__" and "--news" in sys.argv:
    news_only()
    sys.exit()

if __name__ == "__main__" and "--public" in sys.argv:
    # a copy of the dashboard for a public website, from the saved data (no SEC requests)
    saved = json.loads(DATA_FILE.read_text())
    write_dashboard(saved["filings"], {t: saved["companies"][t] for t in TICKERS if t in saved["companies"]}, public=True)
    print(f"Wrote {PUBLIC_PAGE.relative_to(HERE)}: no FINRA data and no FRED numbers. See docs/public-site.md.")
    sys.exit()

if __name__ == "__main__" and "--serve" in sys.argv:
    serve()
    sys.exit()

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
