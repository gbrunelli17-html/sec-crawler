"""
Print the findings from your saved data, without checking the SEC:  python3 -m findings
(run it from the main project folder, so it finds sec_crawler.py and the saved .json files)
"""

import json
from pathlib import Path

from findings.rules import build_findings, pct

# print the findings from your saved data, without checking the SEC
from sec_crawler import DATA_FILE, FLAGGED_8K, SECTOR_OF
saved = json.loads(Path(DATA_FILE).read_text())
from sec_crawler import outside_data
found, stats = build_findings(saved["filings"], SECTOR_OF, FLAGGED_8K, saved.get("companies"), *outside_data().values())
by_rule = {}
for f in found:
    by_rule.setdefault(f["rule"], {"high": 0, "medium": 0, "low": 0})[f["strength"]] += 1
print(f"{len(found)} findings\n")
for rule, n in by_rule.items():
    print(f"  {rule:24} high {n['high']:3}  medium {n['medium']:3}  low {n['low']:3}")
print("\nRevenue growth by sector (latest report vs a year earlier):")
# stats holds one entry per sector plus a few other kinds (accounting, news, market...): sector entries are the ones with "growth"
for sector, s in ((k, v) for k, v in stats.items() if isinstance(v, dict) and "growth" in v):
    spread = ", ".join(f"{t} {pct(p)}" for t, p in sorted(s["growth"].items(), key=lambda kv: -kv[1]))
    head = f"median {pct(s['median'])}" if s["median"] is not None else f"skipped: {s['skipped']}"
    print(f"  {sector:22} {head}\n      {spread}" + (f"\n      no figure: {', '.join(s['missing'])}" if s["missing"] else ""))
print()
for f in found:
    print(f"[{f['strength'].upper():6}] {f['date']} {f['ticker']:5} {f['text']}")
    print(f"         numbers: " + " · ".join(f"{a}: {b}" for a, b in f["numbers"]))
    print(f"         why {f['strength']}: {f['strength_why']}")
    if f["note"]:
        print(f"         note: {f['note']}")
    print(f"         {f['link']}\n")
