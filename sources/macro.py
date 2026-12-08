"""
sources/macro.py: a few economy numbers from FRED (Federal Reserve Bank of St. Louis), shown as context.

API: https://api.stlouisfed.org/fred/series/observations?series_id=...&api_key=...&file_type=json
(file_type=json is needed; the default is XML). Each observation is {"date": "YYYY-MM-DD", "value": "4.33"},
the value a string, "." when missing.

Needs a free key (fredaccount.stlouisfed.org) in .env as FRED_API_KEY. Without one this does nothing
and the dashboard says so. These numbers are never used to explain a company's findings: no "because".

NEVER SAVED: the owner's rule is that FRED values are fetched when the dashboard is viewed and kept in memory
only. Nothing here writes a file, and nothing that calls fetch() may write its result to one (no JSON cache,
nothing in findings.json, dashboard.html or the notes). See docs/plan-next-stages.md, stage H.
"""

import os
from datetime import date, datetime, timedelta

import requests

URL = "https://api.stlouisfed.org/fred/series/observations"
NOTICE = "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis."
TERMS = "https://fred.stlouisfed.org/docs/api/terms_of_use.html"
# (series id, name, unit, sectors it's shown next to)
SERIES = [
    ("DFF", "Fed funds rate", "%", ["Banks", "Finance"]),
    ("DGS10", "10-year Treasury yield", "%", ["Banks", "Finance"]),
    ("CPIAUCSL", "Consumer prices (CPI)", "index", ["Consumer"]),
    ("UNRATE", "Unemployment rate", "%", ["Consumer"]),
    ("DCOILWTICO", "Oil (WTI)", "$/barrel", ["Energy"]),
]


def observations(payload):
    """[(date, float)] from a FRED response, skipping missing values (".")."""
    out = []
    for o in payload.get("observations", []):
        try:
            out.append((o["date"], float(o["value"])))
        except (KeyError, ValueError):
            continue
    return out


def summary(points):
    """Latest value and its change vs a year earlier.
    Monthly series (CPI, unemployment): only the same month a year before counts. If FRED has no value for
    that month (October 2025 is missing from CPI), there's no year-ago value rather than a different month.
    Daily series: the observation closest to 365 days before, within 330-400 days."""
    if not points:
        return None
    d, v = points[-1]
    gap = lambda p: (date.fromisoformat(d) - date.fromisoformat(p[0])).days
    monthly = len(points) > 1 and gap(points[-2]) >= 28
    if monthly:
        then = next((p for p in points if p[0] == f"{int(d[:4]) - 1}{d[4:]}"), None)
    else:
        near = [p for p in points if 330 <= gap(p) <= 400]
        then = min(near, key=lambda p: abs(gap(p) - 365)) if near else None
    return {"date": d, "value": v, "year_ago": then[1] if then else None, "year_ago_date": then[0] if then else None}


def fetch(say=print):
    """Fetch every series fresh and return {"status", "fetched", "series"}, in memory only. Never raises.
    status: "no key" (nothing asked), "ok" (at least one series came back) or "failed"."""
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        return {"status": "no key", "series": {}}
    out = {"series": {}}
    got = 0
    # 15 months back: enough that a monthly series still has the same month a year before its latest one
    # (CPI comes out about 6 weeks after the month ends)
    start = (date.today() - timedelta(days=460)).isoformat()
    for sid, name, unit, sectors in SERIES:
        try:
            # FRED's terms: series owned by someone else may be copyrighted ("Copyright" in the notes) and need
            # the owner's permission beyond personal use. Checked each time; none of these five were on 2026-12-07.
            info = requests.get("https://api.stlouisfed.org/fred/series",
                                params={"series_id": sid, "api_key": key, "file_type": "json"}, timeout=30)
            info.raise_for_status()
            notes = ((info.json().get("seriess") or [{}])[0].get("notes") or "")
            if "copyright" in notes.lower():
                say(f"  FRED {sid} skipped: its notes say it's copyrighted")
                continue
            r = requests.get(URL, params={"series_id": sid, "api_key": key, "file_type": "json",
                                          "observation_start": start}, timeout=30)
            r.raise_for_status()
            pts = observations(r.json())
            out["series"][sid] = {"name": name, "unit": unit, "sectors": sectors,
                                  "points": pts[-400:], "summary": summary(pts)}
            got += 1
        except Exception as e:   # the key never goes in the printed message
            say(f"  FRED {sid} not fetched: {type(e).__name__}")
    out["status"] = "ok" if got else "failed"
    out["fetched"] = datetime.now().isoformat(timespec="seconds")
    return out
