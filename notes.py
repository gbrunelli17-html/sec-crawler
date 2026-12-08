"""
notes.py: exports Markdown notes (any notes app can open them) after each check.

Where they go: the notes/ folder here, or NOTES_FOLDER in .env (your own path stays out of the code).
Set NOTES_FOLDER=off to turn them off.
"""

import json
import os
from datetime import date, timedelta
from pathlib import Path

from dashboard import view as findings_view
from findings import log as findings_log
from sec_crawler import (FINDINGS_FILE, FINDINGS_LOG_FILE, HERE, ITEMS_8K, SECTOR_OF, insider_totals, money, nice_date, period_text,
                         timeline_svg)

NOTES_FOLDER = os.environ.get("NOTES_FOLDER", "").strip() or "notes"
NOTES_DAYS = 120   # only make filing notes for filings from the last ~4 months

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


def week_from_log(rows, monday, watched):
    """What the findings log first recorded this week (Monday on): Markdown lines for the weekly note.
    New findings by strength, which companies had the most, and strength changes (old -> new)."""
    week = [r for r in rows if r.get("type") == "finding" and r.get("first_seen", "") >= monday and r.get("ticker") in watched]
    if not any(r.get("type") == "check" and r.get("date", "") >= monday for r in rows):
        return ["*No checks logged this week yet.*", ""]
    new = [r for r in week if r.get("why_logged") == findings_log.NEW]
    changed = [r for r in week if r.get("why_logged") == findings_log.STRENGTH_CHANGED]
    by_rule_change = sum(1 for r in week if r.get("why_logged") == findings_log.RULE_CHANGED)
    n = {s: sum(1 for r in new if r["strength"] == s) for s in ("high", "medium", "low")}
    out = [f"**First seen this week: {len(new)}**, noticed by this week's checks whatever their date ({n['high']} high, {n['medium']} medium, {n['low']} low)"
           + (f"; {by_rule_change} more only because a rule was changed (not company news)." if by_rule_change else "."), ""]
    per = {}
    for r in new:
        per[r["ticker"]] = per.get(r["ticker"], 0) + 1
    if per:
        top = sorted(per.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        out += ["Companies with the most new findings: " + ", ".join(f"[[{t}]] ({k})" for t, k in top) + ".", ""]
    if changed:
        # each change next to the strength that finding had on its previous line in the log (the log is in order)
        last, lines = {}, []
        for r in rows:
            if r.get("type") != "finding":
                continue
            if r in changed and r["id"] in last:
                lines.append(f"- [[{r['ticker']}]] {findings_view.RULE_TITLES.get(r['rule'], r['rule'])}: "
                             f"{last[r['id']]} → {r['strength']} ({r['first_seen']})")
            last[r["id"]] = r["strength"]
        out += ["Changed strength:"] + lines[:10] + ([f"- …and {len(lines) - 10} more"] if len(lines) > 10 else []) + [""]
    return out


def write_digest(folder, found, today, log_rows=()):
    """Digests/Week of <Monday>.md: this week's findings, strongest first. Like company notes, the crawler
    only rewrites between its markers, so notes written below them survive every update."""
    monday = date.today() - timedelta(days=date.today().weekday())
    week = [x for x in found if x["date"] >= monday.isoformat()]
    counts = {s: sum(1 for x in week if x["strength"] == s) for s in ("high", "medium", "low")}
    out = [START, f"*Updated {today} by the SEC crawler. Findings dated {monday.isoformat()} or later, strongest first."
           " Facts from filings, not advice.*", "",
           f"**{len(week)} finding{'s' if len(week) != 1 else ''} dated this week**: {counts['high']} high, {counts['medium']} medium, {counts['low']} low.", ""]
    by_rule = {}
    for x in week:
        by_rule[x["rule"]] = by_rule.get(x["rule"], 0) + 1
    out += week_from_log(list(log_rows), monday.isoformat(), set(SECTOR_OF))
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
    if write_digest(folder, found, today, findings_log.read_log(FINDINGS_LOG_FILE)):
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
