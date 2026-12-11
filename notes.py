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
from sec_crawler import (FINDINGS_FILE, FINDINGS_LOG_FILE, FORM_NAMES, HEADLINES_FILE, HERE, HOLDINGS_13F_FILE, INSIDER_HISTORY_FILE, ITEMS_8K, SECTOR_OF, insider_totals, money, nice_date, period_text,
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


def company_section(ticker, c, mine, filing_names, today, top=(), acct=None, detail=""):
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
    if detail:   # the detailed sections (company_detail): every finding, quarters, insiders, owners, funds, filings
        out += ["", "## In depth", detail]
    out.append(END)
    return "\n".join(out)


# ---------------- the detailed part of a company note ----------------
# Everything here comes from public sources (SEC filings and data sets, GDELT, the Fed), because the notes are
# marked sensitivity: public. Left out on purpose: FINRA short data (personal use only), Tiingo/Finnhub prices and
# headlines (personal/internal use only), FRED numbers (never saved) and the paper predictions (never in notes).
PRIVATE_RULES = {"short_volume", "short_interest"}   # findings built on FINRA data
def is_private(x):
    """A finding built on FINRA data: the short-data rules, and a "lined up" finding that counts short selling as one
    of its sources (the public copy works convergence out without FINRA, so it never has these)."""
    # an 8-K "with no news" judged on the private page also searched Finnhub's headlines (personal use only)
    if x["rule"] == "8k_no_coverage" and any("Finnhub" in str(v) for _, v in x.get("numbers", [])):
        return True
    return x["rule"] in PRIVATE_RULES or (x["rule"] == "convergence" and any(str(a).lower().startswith("short") for a, _ in x.get("numbers", [])))


KIND_ORDER = ["Insider trades", "Ownership", "Financials", "Filing text", "News", "Several sources lined up"]


def _kind(rule):
    from dashboard.workspace import KIND, KIND_NAMES   # one list of which rule reads which kind of source
    return KIND_NAMES.get(KIND.get(rule, "F"), "Financials")


def _table(head, rows):
    return ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"] + ["| " + " | ".join(r) + " |" for r in rows]


def company_detail(ticker, c, mine, found, sector, funds=None, market=None, medians=None, headlines=(), insider_filings=None):
    """The detailed sections of a company note, as Markdown. mine: this company's saved filings; found: findings
    (any company's; only this one's are used); insider_filings: the saved Form 4s plus the SEC insider data sets'
    (sources/insider_history.with_history), defaulting to mine. Every section says so when its data is missing."""
    from dashboard import view
    from findings import accounting as fa, rules as fd
    out = []

    # 1. every finding, grouped by the kind of source it reads, strongest then newest inside each group
    theirs = [x for x in found if x["ticker"] == ticker]
    private = [x for x in theirs if is_private(x)]
    theirs = [x for x in theirs if not is_private(x)]
    rank = {"high": 0, "medium": 1, "low": 2}
    out += ["", f"### All findings ({len(theirs)})", ""]
    if not theirs:
        out.append("No findings for this company right now.")
    for kind in KIND_ORDER:
        group = [x for x in theirs if _kind(x["rule"]) == kind]
        group.sort(key=lambda x: x["date"], reverse=True)          # newest first...
        group.sort(key=lambda x: rank[x["strength"]])              # ...then strongest first (the sort keeps that order)
        if not group:
            continue
        out += [f"**{kind}**", ""]
        for x in group:
            nums = "; ".join(f"{a}: {b}" for a, b in x["numbers"][:6])
            why = x.get("strength_why", "").split(": ", 1)[-1]
            out.append(f"- **{x['strength'].capitalize()}** · {x['date']} · {view.RULE_TITLES.get(x['rule'], x['rule'])}: {x['text']}"
                       + (f" ({nums})" if nums else "") + f" [source]({x['link']})")
            if why:
                out.append(f"  - Why {x['strength']}: {why}")
        out.append("")
    if private:
        out.append(f"*{len(private)} finding{'s' if len(private) != 1 else ''} from FINRA short data "
                   f"{'are' if len(private) != 1 else 'is'} on the dashboard only (FINRA's data is for personal use).*")

    # 2. quarterly history: the same numbers and math as the dashboard's Numbers tab
    ser = (c.get("history") or {}).get("series") or {}
    out += ["", "### Quarterly history", ""]
    rev = ser.get("Revenue", [])[-8:]
    if not rev:
        out.append("No quarterly history saved yet." if not c.get("history") else
                   "Not reported: this company doesn't tag revenue in a usable way.")
    else:
        margin = {e_: v for e_, v, _ in fa.margin_series(ser.get("Revenue", []), ser.get("Operating income", []))}
        capex = {e_: v for e_, v, _ in ser.get("Capital spending", [])}
        fcf = {} if sector in fa.NO_CASH_CHECK else {e_: v - capex[e_] for e_, v, _ in ser.get("Operating cash flow", []) if e_ in capex}
        shares_by = {e_: v for e_, v, _ in ser.get("Diluted shares", [])}
        rows = [[nice_date(e_), money(v), f"{margin[e_]:.1f}%" if e_ in margin else "–", money(fcf[e_]) if e_ in fcf else "–",
                 f"{shares_by[e_] / 1e6:,.1f}M" if e_ in shares_by else "–"] for e_, v, _ in reversed(rev)]
        out += _table(["Quarter ended", "Revenue", "Operating margin", "Free cash flow", "Diluted shares"], rows)
        out.append("")
        out.append("*From the company's XBRL filings. Free cash flow = operating cash flow minus capital spending"
                   + ("; not shown for banks, whose operating cash flow includes trading and lending" if sector in fa.NO_CASH_CHECK else "")
                   + ". A dash: not reported for that quarter.*")

    # 3. insider trades, last 12 months, one row per Form 4 and kind
    since = (date.today() - timedelta(days=365)).isoformat()
    ev = [r for r in view.insider_events(insider_filings if insider_filings is not None else mine, ticker, n=60) if r["date"] >= since]
    out += ["", "### Insider trades (last 12 months)", ""]
    if not ev:
        out.append("No open-market buys or sales in the saved Form 4s for the last 12 months.")
    else:
        plan = {True: "yes", False: "no", None: "–"}
        out += _table(["Date", "Insider", "Type", "Shares", "Value", "Share of holding", "10b5-1 plan", "Filing"],
                      [[r["date"], f"{r['owner']} ({r['role']})" if r["role"] else r["owner"], r["kind"], f"{r['shares']:,.0f}",
                        fd.money(r["value"]), f"{r['stake']:.0f}%" if r["stake"] is not None else "–", plan[r["plan"]],
                        f"[Form 4]({r['link']})"] for r in ev])
        out += ["", "*The SEC insider data sets' last 12 quarters plus every saved Form 4 since; not a complete history. "
                "Share of holding: for a sale, the part of the direct holding sold.*"]

    # 4. 5%+ owners: each owner's latest 13G / 13D and the one before
    stakes = [r for r in fd.stake_filings(mine) if r["f"]["ticker"] == ticker]
    out += ["", "### 5%+ owners", ""]
    if not stakes:
        out.append("No 13G or 13D filings in the SEC's newer format saved for this company.")
    else:
        latest = {}
        for r in stakes:
            prev = latest.get(r["key"])
            latest[r["key"]] = {**r, "before": prev["owner"]["pct"] if prev else None}
        items = sorted(latest.values(), key=lambda r: -r["owner"]["pct"])[:8]
        out += _table(["Owner", "Share", "Before", "As of", "Filing"],
                      [[fd.plain_name(r["owner"]["name"]), f"{r['owner']['pct']:g}%", f"{r['before']:g}%" if r["before"] is not None else "–",
                        nice_date(r["day"].isoformat()), f"[{r['f']['form']}]({r['f']['link']})"] for r in items])

    # 5. big funds (13F)
    out += ["", "### Big funds (13F)", ""]
    if not funds:
        out.append("No 13F holdings for this company: no Schedule 13G/13D about it gave its CUSIP (the code funds list it under).")
    else:
        then = (f", against {funds['filers_before']:,} funds and {view.shares(funds['shares_before'])} shares on {nice_date(funds['before'])}"
                if funds["filers_before"] else "")
        out += [f"{funds['filers']:,} funds reported {view.shares(funds['shares'])} shares on {nice_date(funds['period'])}{then}.", ""]
        out += _table(["Fund", "Shares", "Quarter before"],
                      [[fd.plain_name(x["name"]), view.shares(x["shares"]),
                        view.shares(x["shares_before"]) if x.get("shares_before") is not None else "not listed"] for x in funds["top"][:10]])
        out += ["", "*SEC Form 13F data sets, as filed: shares only, original quarterly reports; one fund can file under several names.*"]

    # 6. where it sits among all large companies (SEC frames)
    out += ["", "### Among all large companies", ""]
    m = (market or {}).get(ticker)
    if not m or not m.get("measures"):
        out.append("Not placed: the SEC's frames data has no comparable quarterly revenue for it.")
    else:
        rows = []
        for key, meas in m["measures"].items():
            med = (medians or {}).get(f"{m['period']}|{key}")
            rows.append([view.SHORT_MEASURES.get(key, key), f"{meas['value']:.1f}%", f"{med:.1f}%" if med is not None else "–",
                         f"higher than {view.share_words(meas['pct'])} of {meas['of']:,}"])
        out += [f"{m['period']}, from the SEC's frames (every company that reported that quarter):", ""]
        out += _table(["Measure", ticker, "Median of all", "Place"], rows)

    # 7. recent filings
    recent = sorted((f for f in mine if f["ticker"] == ticker), key=lambda f: f["date"], reverse=True)[:12]
    out += ["", "### Recent filings", ""]
    out += [f"- {nice_date(f['date'][:10])} · {f['form']} ({FORM_NAMES.get(f['form'], 'filing').lower()}) · [on SEC.gov]({f['link']})"
            for f in recent] or ["No filings saved yet."]

    # 8. headlines from public sources (titles and links only)
    if headlines:
        out += ["", "### Headlines (public sources)", ""]
        out += [f"- {nice_date(h['d']) if h.get('d') else ''} · [{h['title']}]({h['link']}) · {h.get('source', '')}" for h in headlines[:10]]
    return "\n".join(out)


def _load(path):
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except Exception as e:
        print(f"  couldn't read {path.name} for the notes: {e}")
        return {}


def _public_headlines(store, companies):
    """Headlines naming each company, from public sources only (no Finnhub), newest first: titles and links."""
    from dashboard.headlines_view import tidy
    out = {}
    for h in (store.get("items") or {}).values():
        if h.get("feed") == "finnhub" or "finnhub" in h.get("link", "").lower():
            continue
        for t in h.get("tickers") or []:
            if t in companies:
                out.setdefault(t, []).append({"d": str(h.get("published", ""))[:10], "title": tidy(h.get("title", "")),
                                              "source": h.get("source", ""), "link": h.get("link", "")})
    return {t: sorted(v, key=lambda x: x["d"], reverse=True) for t, v in out.items()}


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
        stats = saved.get("sector_stats", {})
    except Exception as e:
        print(f"  couldn't read findings for the notes: {e}")
        found, acct, stats = [], {}, {}
    found_all, found = found, [x for x in found if not is_private(x)]   # FINRA-based findings stay on the dashboard
    funds13f = _load(HOLDINGS_13F_FILE).get("companies", {})
    heads = _public_headlines(_load(HEADLINES_FILE), companies)
    from sources import insider_history
    ins_all = insider_history.with_history(filings, _load(INSIDER_HISTORY_FILE))   # SEC data, public
    found = [x for x in found if x["ticker"] in companies]
    if write_digest(folder, found, today, findings_log.read_log(FINDINGS_LOG_FILE)):
        written += 1

    # company notes: refresh the crawler's section and properties, keep everything else
    for t, c in companies.items():
        mine = [f for f in filings if f["ticker"] == t]
        path = folder / "Companies" / f"{t}.md"
        theirs = [x for x in found if x["ticker"] == t]
        theirs = [x for x in theirs if x["rule"] == "convergence"] + [x for x in theirs if x["rule"] != "convergence"][:5]
        try:   # one company's detail failing mustn't stop the other notes
            detail = company_detail(t, c, mine, found_all, SECTOR_OF.get(t, "Other"), funds=funds13f.get(t),
                                    market=stats.get("market"), medians=stats.get("market_medians"), headlines=heads.get(t, []),
                                    insider_filings=[f for f in ins_all if f["ticker"] == t])
        except Exception as e:
            print(f"  couldn't write the detailed part of {t}'s note: {e}")
            detail = ""
        section = company_section(t, c, mine, filing_names, today, theirs, acct.get(t), detail)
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
