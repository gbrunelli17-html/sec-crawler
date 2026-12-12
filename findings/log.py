"""
findings/log.py: an append-only log of findings, so you can see WHEN each one first turned up.

data/findings.json is rewritten on every check, so it only knows about today. This log (data/findings_log.jsonl,
git-ignored, never published) keeps one line per event, and old lines are never changed:

- the first time a finding is seen,
- and again if its strength changes (medium -> high is news; the same finding re-worded is not).

A finding is recognized by its rule, company and source link (the same idea as findings/alerts.py). Its sentence
and numbers are left out of that on purpose: a sector median moving a little re-words the sentence every day.

Every check also writes one "check" line with each rule's version. When a rule is changed (and its version number
below is raised), findings that appear because of that change are logged as "rule changed", so they aren't
mistaken for something the company did.

The file is "JSON lines": one JSON object per line. Appending a line never touches the lines before it.
"""

import hashlib
import json

# Raise a rule's number whenever you change what makes it fire. Rules not listed are version 1.
RULE_VERSIONS = {"large_sale": 3,       # 2: compared with earlier sales only; 3: only trades in the last INSIDER_RECENT days
                 "planned_sale": 2,     # 2: compared with sales from before the notice only
                 "insider_cluster": 2,  # 2: only clusters in the last INSIDER_RECENT days
                 "first_buy": 2,        # 2: only first buys in the last INSIDER_RECENT days
                 "convergence": 2}      # 2: profit_vs_cash counts as a Financials kind (it was left out by mistake)

ALREADY_THERE = "already there when logging started"
NEW = "new"
STRENGTH_CHANGED = "strength changed"
RULE_CHANGED = "rule changed (not company news)"


def version_of(rule, versions=None):
    return (RULE_VERSIONS if versions is None else versions).get(rule, 1)


def stable_id(f):
    """A short ID that stays the same for the same finding: rule + company + source link."""
    raw = f"{f['rule']}|{f['ticker']}|{f['link']}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def read_log(path):
    """Every row in the log, in order. A damaged line is skipped instead of stopping everything."""
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") in ("check", "finding"):
            rows.append(row)
    return rows


def update_log(found, path, today, versions=None):
    """Append this check's line, and a line for each finding that's new or changed strength.
    Returns {"logged": n, "kinds": {why: count}}."""
    rows = read_log(path)
    checks = [r for r in rows if r["type"] == "check"]
    previous_versions = checks[-1]["rule_versions"] if checks else None   # None: logging is just starting
    last_seen = {r["id"]: r for r in rows if r["type"] == "finding"}       # later rows win: the latest state
    rules_now = sorted({f["rule"] for f in found} | set(RULE_VERSIONS if versions is None else versions))
    current_versions = {rule: version_of(rule, versions) for rule in rules_now}

    new_rows = [{"type": "check", "date": today, "rule_versions": current_versions}]
    kinds = {}
    for f in found:
        fid = stable_id(f)
        before = last_seen.get(fid)
        if before and before["strength"] == f["strength"]:
            continue   # nothing new about this one
        version = current_versions[f["rule"]]
        if previous_versions is None:
            why = ALREADY_THERE
        elif previous_versions.get(f["rule"], 1) != version:
            why = RULE_CHANGED   # the rule itself changed since the last check
        elif before:
            why = STRENGTH_CHANGED
        else:
            why = NEW
        new_rows.append({"type": "finding", "id": fid, "first_seen": today, "why_logged": why,
                         "ticker": f["ticker"], "rule": f["rule"], "rule_version": version,
                         "strength": f["strength"], "sentence": f["text"], "numbers": f.get("numbers", []),
                         "date": f.get("date"), "link": f["link"]})
        last_seen[fid] = new_rows[-1]
        kinds[why] = kinds.get(why, 0) + 1

    with open(path, "a", encoding="utf-8") as out:   # "a" = append: earlier lines are never rewritten
        for row in new_rows:
            out.write(json.dumps(row) + "\n")
    return {"logged": len(new_rows) - 1, "kinds": kinds}
