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
from dashboard import tape as tape_view, heatmap as heatmap_view, coverage as coverage_view
from sources import sec_text   # reads the words in filings: press releases, risk factors, red flags
from sources.sec_documents import (DOC_DAYS, DOC_VERSION, F4_RETRY, NUMBER_CHECK_V, OWNER_DOC_V, READ_DAYS,   # reads the actual filing documents
                                   find_hits, html_lines, read_document, read_form4_document,
                                   read_form144_document, read_schedule13_document)
from sources import xbrl_series   # quarter-by-quarter history from the XBRL numbers
from sources import news as news_source   # news volume from GDELT
from sources import shorts as short_source   # off-exchange short volume from FINRA
from sources import short_interest as short_interest_source   # FINRA short interest, twice a month
from sources import headlines as headline_store   # one store for every headline, duplicates merged
from sources import gdelt_topics   # world, economy, oil and gas headlines (GDELT)
from sources import eia   # oil and natural gas prices and stocks (EIA, needs EIA_API_KEY)
from sources import finnhub_news   # company headlines (Finnhub, needs FINNHUB_API_KEY; personal use only)
from sources import fed_rss   # Federal Reserve press releases and speeches (RSS)
from sources import prices as price_source   # daily closes (Finnhub quote, needs FINNHUB_API_KEY), for the paper predictions
from sources import tiingo_prices   # past daily prices (Tiingo, needs TIINGO_API_KEY; personal use only)
import predictions   # paper predictions: logged before the result is known, scored later (private only)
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
                "short_volume", "short_interest", "id=\"econ\"", "finnhub", "Finnhub", "paper-predictions", "Paper predictions", "tiingo", "Tiingo")   # must not appear in the public page
DATA = HERE / "data"                    # everything the crawler saves and rebuilds itself (git-ignored)
DATA.mkdir(exist_ok=True)
DATA_FILE = DATA / "filings.json"       # every saved filing and company record
FINDINGS_FILE = DATA / "findings.json"
FINDINGS_LOG_FILE = DATA / "findings_log.jsonl"   # append-only: when each finding was first seen (findings/log.py)
SHORTS_FILE = DATA / "shorts.json"      # FINRA off-exchange short volume, watched tickers only
SHORT_INTEREST_FILE = DATA / "short_interest.json"   # FINRA short interest, watched tickers only (personal use)
ENERGY_FILE = DATA / "energy.json"   # EIA oil and gas prices and inventories (public domain)
HEADLINES_FILE = DATA / "headlines.json"   # headlines from news sources (titles and links only)
PRICES_FILE = DATA / "prices.json"   # daily prices (Finnhub each day, Tiingo for the past), watched companies only (personal use)
PREDICTIONS_LOG_FILE = DATA / "predictions_log.jsonl"   # append-only paper predictions (predictions.py), private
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
            # when the SEC accepted it (e.g. "2026-12-10T17:02:11.000Z"): when it became public, to the second.
            # The event study and paper trading use it so nothing is "traded" before the filing was out (timing.py)
            "accepted": col("acceptanceDateTime", i),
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


def refresh_headlines():
    """Every headline source in turn, each in its own try, into data/headlines.json. A source that fails or has
    no key is noted (the dashboard shows it) and skipped; the others still run."""
    store = load_cache(HEADLINES_FILE)
    sources = [("Fed RSS", fed_rss.fetch), ("GDELT topics", gdelt_topics.fetch),
               ("Finnhub", lambda: finnhub_news.fetch(list(SECTOR_OF)))]
    for name, fetch in sources:
        try:
            got = fetch()
            added, merged = headline_store.add(store, got)
            headline_store.note_source(store, name, "ok", f"{added} new, {merged} merged into saved stories")
            print(f"Headlines ({name}): {added} new" + (f", {merged} copies of saved stories" if merged else "") + ".")
        except KeyError as e:   # no key in .env: skipped, and the dashboard says so
            headline_store.note_source(store, name, "key missing", str(e).strip("'\""))
            print(f"Headlines ({name}): skipped, key missing.")
        except (news_source.Refused, finnhub_news.Refused) as e:   # "too many requests": not broken, just busy
            headline_store.note_source(store, name, "refused for now", str(e))
            print(f"Headlines ({name}): refused for now ({e}); trying again next check.")
        except Exception as e:
            headline_store.note_source(store, name, "failed", str(e))
            print(f"Couldn't get headlines from {name}: {str(e)[:150]}")
    headline_store.prune(store)
    HEADLINES_FILE.write_text(json.dumps(store))
    return store


def load_news():
    return load_cache(NEWS_FILE)


def outside_data(public=False):
    """The saved outside sources, for the findings and the dashboard.
    public=True leaves out FINRA (short volume and short interest): its terms allow personal use only."""
    # FRED isn't here on purpose: its numbers are never saved (fetched fresh by --serve instead)
    history = load_cache(INSIDER_HISTORY_FILE)   # SEC data, public
    funds = load_cache(HOLDINGS_13F_FILE)        # SEC data, public
    return {"news": load_news(), "shorts": load_cache(SHORTS_FILE), "frames": load_cache(FRAMES_FILE),
            "short_interest": load_cache(SHORT_INTEREST_FILE), "insider_history": history, "holdings_13f": funds,
            "headlines": load_cache(HEADLINES_FILE), "private": True} if not public else \
        {"news": load_news(), "frames": load_cache(FRAMES_FILE), "insider_history": history, "holdings_13f": funds,
         "headlines": load_cache(HEADLINES_FILE), "private": False}   # private False: no Finnhub headlines in the news finder


def refresh_predictions(found, tickers):
    """Closing prices (Finnhub), then today's paper predictions, logged before the result is known.
    Private and paper only: never in the notes or the public copy. No key or no findings: nothing is called."""
    prices = load_cache(PRICES_FILE)
    try:
        got = price_source.refresh(prices, [price_source.BENCHMARK] + tickers)   # SPY, the benchmark, first: everything is measured against it
        print(f"Closing prices (Finnhub): {got} saved ({prices['status']['detail']}).")
    except KeyError:
        print("Closing prices: skipped, FINNHUB_API_KEY isn't in .env (paper predictions need them).")
    except Exception as e:   # one broken source never stops the check
        print(f"Couldn't get closing prices: {str(e)[:150]}")
        prices.setdefault("status", {})["status"] = "failed"
    try:   # past prices: Tiingo fills the year before and any gaps; never overwrites a saved day
        got = tiingo_prices.refresh(prices, [price_source.BENCHMARK] + tickers)
        st = prices["tiingo_status"]
        print(f"Past prices (Tiingo): {st['status']}, {st['detail']}.")
    except KeyError:
        print("Past prices: skipped, TIINGO_API_KEY isn't in .env.")
    except Exception as e:
        print(f"Couldn't get past prices: {tiingo_prices.scrub(e, os.environ.get('TIINGO_API_KEY', ''))[:150]}")
    PRICES_FILE.write_text(json.dumps(prices))
    if found is None:
        return
    try:
        made = predictions.make(prices, found, tickers, PREDICTIONS_LOG_FILE)
        print(f"Paper predictions: {made} logged" + ("" if made else " (none due: no new close, or the market has opened)") + ".")
    except Exception as e:
        print(f"Couldn't make paper predictions: {str(e)[:150]}")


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
            for f in filings:   # filings saved before acceptance times were kept get theirs now (no extra request)
                if f.get("accepted") and f["accession"] in known and not known[f["accession"]].get("accepted"):
                    known[f["accession"]]["accepted"] = f["accepted"]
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
    energy = load_cache(ENERGY_FILE)
    try:   # EIA: skipped (and shown as "key missing") without EIA_API_KEY in .env
        got = eia.refresh(energy)
        ENERGY_FILE.write_text(json.dumps(energy))
        print(f"Oil and gas (EIA): {energy['status']['status']}" + (f", {got} series" if got else f" ({energy['status']['detail']})") + ".")
    except Exception as e:
        print(f"Couldn't get EIA oil and gas data: {eia.scrub(e, os.environ.get('EIA_API_KEY', ''))[:150]}")
    refresh_headlines()   # first, so GDELT's four topic searches come before the company searches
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
                                                       short_interest=short_interest, insider_history=history,
                                                       holdings_13f=holdings, headlines=load_cache(HEADLINES_FILE), private=True)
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
        found = None
    refresh_predictions(found, list(ciks))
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


# the tab icon: the logo's sheet of microfiche film, one frame lit amber (an inline SVG, so no extra file)
FAVICON = "data:image/svg+xml," + ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%230f1923'/><path d='M6 25.5h20M6 29h14' stroke='%2330455a' stroke-width='1.6' stroke-linecap='round'/><path d='M16 0v9' stroke='%23d7f542' stroke-width='1.1'/><g fill='none' stroke='%23d7f542' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'><path d='M14 12.5 9.5 8.5 7 10.5M13.3 15 8 13.5 5 16M13.3 17.5 8 19.5 5.5 23M14 19.5 10.5 23.5 10 27'/><path d='M18 12.5 22.5 8.5 25 10.5M18.7 15 24 13.5 27 16M18.7 17.5 24 19.5 26.5 23M18 19.5 21.5 23.5 22 27'/></g><circle cx='16' cy='11.3' r='2.5' fill='%23d7f542'/><ellipse cx='16' cy='17.6' rx='3.9' ry='4.8' fill='%23d7f542'/><path d='M16 15.6l1.3 2-1.3 2-1.3-2z' fill='%23ff5fa2'/></svg>")   # the spider on its thread over two filing rows, in the live crawl's lime and pink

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


# The page-making half (formatting and the dashboard) lives in page.py; these names are handed back out here so
# everything that used sec_crawler.write_dashboard, sec_crawler.summary and the rest keeps working. This import comes
# last because page.py borrows settings from this file, so they must exist first.
from page import (add_text_scan_parts, amendment_note, detail_html, insider_totals, money, nice_date,  # noqa: E402
                  period_text, quote_hit, refresh_tag, stage_item, summary, timeline_svg, tone, write_dashboard)


if __name__ == "__main__" and "--daily" in sys.argv:
    # the scheduled run (schedule.py): one check, no browser window; its output goes to logs/daily.log
    print(f"\n==== Daily check, {datetime.now():%Y-%m-%d %H:%M} ====")
    check(get_ciks(TICKERS))   # filings, then prices and news, then the findings (each source catches its own failure)
    try:   # then the simulated paper strategy (fake money, no orders), its weekly summary and a notification
        import paper.__main__ as paper_run
        paper_run.daily()
        saved = json.loads(DATA_FILE.read_text())   # the page again, so the Paper page shows today's marks
        write_dashboard(saved["filings"], {t: saved["companies"][t] for t in TICKERS if t in saved["companies"]})
    except Exception as e:
        print(f"The paper step didn't finish: {str(e)[:150]}")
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
