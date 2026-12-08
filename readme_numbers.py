"""
readme_numbers.py: updates the numbers at the top of the README's "What it found" section from your saved data.

    python3 readme_numbers.py

It only changes the text between <!-- numbers:start --> and <!-- numbers:end --> in README.md. It uses no
internet: it reads data/filings.json and data/findings.json as the last check saved them.

Only counts go in (how many filings, findings, companies). On purpose, no values from FINRA (its terms don't allow
passing them on) or FRED (never saved at all). The example tables below the numbers are picked by hand, for the
same reason: an automatic pick could choose a short-interest finding and publish FINRA's numbers.
"""

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
README = ROOT / "README.md"
FILINGS = ROOT / "data" / "filings.json"
FINDINGS = ROOT / "data" / "findings.json"
START, END = "<!-- numbers:start -->", "<!-- numbers:end -->"


def nice_day(d):
    return f"{d:%B} {d.day}, {d.year}"   # December 7, 2026 (written out, so it works on Windows too)


def form4_rows(filings):
    """(trade rows checked, rows that matched the SEC's shares and price) across the saved Form 4 documents."""
    checked = matched = 0
    for f in filings:
        read = f.get("doc_read") if f["form"] == "4" else None
        if not read:
            continue
        rows = [h for h in read["hits"] if h.get("checkable")]
        checked += len(rows) + len(read.get("missing", []))   # a row that wasn't found counts as not matched
        matched += sum(1 for h in rows if h.get("verified"))
    return checked, matched


def numbers_block(filings, found, day):
    """The Markdown between the markers. Every number is counted from the saved data."""
    forms = {}
    for f in filings:
        forms[f["form"]] = forms.get(f["form"], 0) + 1
    strength = {s: sum(1 for f in found if f["strength"] == s) for s in ("high", "medium", "low")}
    lined_up = len({f["ticker"] for f in found if f["rule"] == "convergence"})
    docs = sum(1 for f in filings if f.get("doc_read"))
    checked, matched = form4_rows(filings)
    if checked and matched == checked:
        rows = f"**{checked:,} trade rows, and every one matched** the shares and price in the SEC's data."
    elif checked:
        rows = (f"**{checked:,} trade rows; {matched:,} matched** the shares and price in the SEC's data, and the "
                f"other {checked - matched:,} are marked \"double-check it\" on the dashboard.")
    else:
        rows = "no trade rows yet."
    return "\n".join([
        f"From the checks up to **{nice_day(day)}**, with {len(filings):,} saved filings from "
        f"{len({f['ticker'] for f in filings})} companies (including {forms.get('144', 0):,} Form 144s and",
        f"{forms.get('13G', 0) + forms.get('13D', 0):,} Schedule 13G / 13D filings):",
        "",
        f"- **{len(found)} findings** stood out: {strength['high']} high, {strength['medium']} medium and "
        f"{strength['low']} low strength.",
        f"- In **{lined_up} companies**, several independent kinds of source had findings around the same time.",
        f"- The crawler has read the actual documents for {docs:,} saved filings. In the Form 4s, it checked",
        f"  {rows}",
    ])


def replace_block(text, block):
    """README text with the part between the markers replaced. Raises if the markers aren't there exactly once."""
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if len(pattern.findall(text)) != 1:
        raise ValueError(f"README.md needs {START} and {END} exactly once")
    return pattern.sub(lambda m: f"{START}\n{block}\n{END}", text)


def main():
    if not FILINGS.exists() or not FINDINGS.exists():
        sys.exit("No saved data yet: run python3 sec_crawler.py first.")
    filings = json.loads(FILINGS.read_text())["filings"]
    found = json.loads(FINDINGS.read_text())["findings"]
    day = date.fromtimestamp(FINDINGS.stat().st_mtime)   # when the last check saved its findings
    block = numbers_block(filings, found, day)
    old = README.read_text()
    new = replace_block(old, block)
    if new == old:
        print("README numbers are already up to date.")
    else:
        README.write_text(new)
        print("Updated the README numbers:\n\n" + block)


if __name__ == "__main__":
    main()
