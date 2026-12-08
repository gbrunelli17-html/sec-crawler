"""
sources/macro.py: a few economy numbers from FRED (Federal Reserve Bank of St. Louis), shown as context.

API: https://api.stlouisfed.org/fred/series/observations?series_id=...&api_key=...&file_type=json
(file_type=json is needed; the default is XML). Each observation is {"date": "YYYY-MM-DD", "value": "4.33"},
the value a string, "." when missing.

Needs a free key (fredaccount.stlouisfed.org) in .env as FRED_API_KEY. Without one this does nothing
and the dashboard says so. These numbers are never used to explain a company's findings: no "because".
"""

import os
from datetime import date, datetime, timedelta

import requests

URL = "https://api.stlouisfed.org/fred/series/observations"
REFRESH_HOURS = 24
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
    """Latest value and its change vs about a year earlier (the closest observation 330-400 days before)."""
    if not points:
        return None
    d, v = points[-1]
    then = next((p for p in reversed(points) if 330 <= (date.fromisoformat(d) - date.fromisoformat(p[0])).days <= 400), None)
    return {"date": d, "value": v, "year_ago": then[1] if then else None, "year_ago_date": then[0] if then else None}


def refresh(cache, say=print):
    """Fetch every series once a day. cache is changed in place. Never raises."""
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        cache["status"] = "no key"
        return 0
    last = cache.get("fetched")
    if last and datetime.now() - datetime.fromisoformat(last) < timedelta(hours=REFRESH_HOURS):
        return 0
    got = 0
    start = (date.today() - timedelta(days=430)).isoformat()
    for sid, name, unit, sectors in SERIES:
        try:
            r = requests.get(URL, params={"series_id": sid, "api_key": key, "file_type": "json",
                                          "observation_start": start}, timeout=30)
            r.raise_for_status()
            pts = observations(r.json())
            cache.setdefault("series", {})[sid] = {"name": name, "unit": unit, "sectors": sectors,
                                                   "points": pts[-400:], "summary": summary(pts)}
            got += 1
        except Exception as e:   # the key never goes in the printed message
            say(f"  FRED {sid} not fetched: {type(e).__name__}")
    cache["status"] = "ok" if got else "failed"
    if got:
        cache["fetched"] = datetime.now().isoformat()
    return got
