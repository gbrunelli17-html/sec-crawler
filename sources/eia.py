"""
sources/eia.py: oil and natural gas prices and inventories from the U.S. Energy Information Administration's
API v2 (https://www.eia.gov/opendata/documentation.php). Needs a free key: EIA_API_KEY in .env.

Checked in EIA's docs (Dec 2026):
  - the key must be in the URL ("api_key=..."), never in a header. So every error message is scrubbed of the
    key (scrub()) before it's printed or saved: requests puts the full URL in its error text.
  - JSON answers have response.data rows with "period" and the value as a string; at most 5,000 rows.
  - the docs' legacy route /v2/seriesid/<APIv1 series id> takes the old series ids used below.
  - no request-rate numbers are published; the terms say EIA may block heavy use. This makes 5 requests a check.
  - terms: EIA data is public domain; credit "U.S. Energy Information Administration" as the source.
Series ids: WCESTUS1 confirmed from EIA's weekly stocks page link; RNGWHHD and NW2_EPG0_SWO_R48_BCF from EIA's
history-page links; RWTC and RBRTE follow the same naming. The first real run confirms each: a series EIA doesn't
know shows as "series not found", never as a number.
"""

import os
import re

import requests

URL = "https://api.eia.gov/v2/seriesid/{}"
SERIES = {   # our name -> (APIv1 series id, what it is, commodity)
    "wti": ("PET.RWTC.D", "WTI crude oil spot price, Cushing OK", "crude oil"),
    "brent": ("PET.RBRTE.D", "Brent crude oil spot price, Europe", "crude oil"),
    "henry_hub": ("NG.RNGWHHD.D", "Henry Hub natural gas spot price", "natural gas"),
    "crude_stocks": ("PET.WCESTUS1.W", "U.S. commercial crude oil stocks (excl. lease stock), weekly", "crude oil"),
    "gas_storage": ("NG.NW2_EPG0_SWO_R48_BCF.W", "Working gas in underground storage, Lower 48, weekly", "natural gas"),
}
KEEP = 400   # newest points kept per series (over a year of daily prices)


def scrub(text, key):
    """Take the key out of any text (an error message can contain the full URL)."""
    text = str(text)
    if key:
        text = text.replace(key, "***")
    return re.sub(r"api_key=[^&\s]+", "api_key=***", text)


def parse(payload):
    """One answer -> (units, [[period, number], ...] newest first). Rows without a number are left out."""
    rows = (payload.get("response") or {}).get("data") or []
    points, units = [], ""
    for r in rows:
        try:
            points.append([str(r["period"]), float(r["value"])])
        except (KeyError, TypeError, ValueError):
            continue
        units = units or next((str(v) for k, v in r.items() if k.endswith("units") and v), "")
    points.sort(key=lambda p: p[0], reverse=True)
    return units, points[:KEEP]


def refresh(store, key=None, get=None, say=print):
    """Every series into store["series"]; store["status"] says how it went (for the dashboard).
    No key: nothing is fetched, the status says "key missing". One series failing doesn't stop the others."""
    key = key if key is not None else os.environ.get("EIA_API_KEY", "").strip()
    if not key:
        store["status"] = {"status": "key missing", "detail": "Add EIA_API_KEY to .env (free from eia.gov/opendata)"}
        return 0
    get = get or (lambda url, params: requests.get(url, params=params, timeout=30))
    series, got, problems = store.setdefault("series", {}), 0, []
    for name, (sid, what, commodity) in SERIES.items():
        try:
            r = get(URL.format(sid), {"api_key": key, "length": KEEP, "sort[0][column]": "period", "sort[0][direction]": "desc"})
            if r.status_code == 404 or (r.status_code == 200 and not (r.json().get("response") or {}).get("data")):
                problems.append(f"{name}: series not found ({sid})")
                continue
            r.raise_for_status()
            units, points = parse(r.json())
            if not points:
                problems.append(f"{name}: no numbers in EIA's answer")
                continue
            series[name] = {"id": sid, "what": what, "commodity": commodity, "units": units, "points": points}
            got += 1
        except Exception as e:
            problems.append(f"{name}: {scrub(e, key)[:150]}")
    for p in problems:
        say(f"  EIA {p}")
    store["status"] = {"status": "ok" if got and not problems else "partly" if got else "failed",
                       "detail": "; ".join(problems)[:400] or f"{got} series"}
    return got
