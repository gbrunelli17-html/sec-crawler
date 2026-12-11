"""
findings/rules.py: spots what stands out in the data the crawler already saved.

Each rule below reads saved filings and returns a list of "findings". A finding is a plain dict:
    ticker, sector, date     who and when
    rule, rule_text          which rule fired, described in words
    text                     one plain-English sentence saying what happened (never why, never what to do)
    numbers                  [[label, value as text], ...]: the actual figures
    link                     where to check it on SEC.gov
    strength, strength_why   low / medium / high, and the threshold that set it
    note                     a caveat about the data, if there is one
    chart                    the raw numbers behind it, so the dashboard can draw a graph

The rules never download anything: data goes in, findings come out. That's what lets
tests/test_findings.py check them with made-up data.

See the findings from your saved data:
    python3 -m findings
"""

import json
import re
import statistics
from datetime import date, timedelta
from pathlib import Path

# ---- thresholds (change these to make the rules stricter or looser) ----
CLUSTER_DAYS = 30                  # insider buys this close together count as one cluster
CLUSTER_BIG_TOTAL = 1_000_000      # a cluster worth this much (or with 3+ insiders) is "high"
SALE_MIN_OTHERS = 4                # need this many other saved sales before calling one "unusually large"
SALE_MEDIUM_X, SALE_HIGH_X = 10, 25          # sale size vs the median of the company's other sales
PLANNED_WINDOW = 14     # days after a Form 144's planned date that its Form 4 sale can still match
PLANNED_RECENT = 30     # only notices filed in the last month become findings
PLANNED_BIG = 10_000_000   # with too few saved sales to compare, only notices this big are findings
STAKE_RECENT = 120      # 13G / 13D filings from roughly the last four months become findings
STAKE_MOVE, STAKE_BIG_MOVE = 1.0, 2.0   # percentage points a 5%+ owner's stake must move (low / medium)
HOLDER_WIDE = 10        # the same owner doing the same thing at this many watched companies at once is a
                        # change on their side (a reorganization, an index rebalance), not about any one company
HOLDER_WIDE_DAYS = 30
                                             # (5x/10x flagged 41 sales: executives' big sales are routinely 5x the small ones)
SPLIT_MIN_MOVE = 5                 # revenue and profit must each move at least this many % to count
SPLIT_MEDIUM_GAP, SPLIT_HIGH_GAP = 20, 50    # percentage points between the revenue and profit moves
SECTOR_MIN_COMPANIES = 3           # a median of 2 companies says little, so smaller sectors are skipped
SECTOR_MEDIUM_GAP, SECTOR_HIGH_GAP = 20, 40  # percentage points away from the sector median
NEAR_8K_DAYS, NEAR_8K_CLOSE_DAYS = 30, 7     # insider trades this many days from a flagged 8-K
RF_MEDIUM_SHARE, RF_HIGH_SHARE = 10, 30      # % of the risk-factor section's sentences that are new vs the previous same-form filing
STAKE_RAISE = 50                             # a sale of at least this % of the person's direct holding ranks one level higher
INSIDER_RECENT = 180                         # insider findings only for trades in the last ~6 months; older trades are history to compare with
FIRST_BUY_MIN_PAST = 2                       # an insider needs this many earlier saved Form 4s (with no buys) for a "first buy"
RARE_SHARE = 30                              # a rule that flags more than this % of the companies it could check ranks one level lower
RF_MIN_NEW = 3                               # fewer new sentences than this is always low (a short section can hit 30% with 1)
# -------------------------------------------------------------------------

STRENGTH_RANK = {"high": 3, "medium": 2, "low": 1}
INSIDER_NOTE = ("Based on the Form 4s in the SEC's insider data sets for the last 12 quarters plus every Form 4 filed "
                "since; older trades aren't included, so not a complete trading history.")
LOWER = {"high": "medium", "medium": "low", "low": "low"}
HIGHER = {"low": "medium", "medium": "high", "high": "high"}
# chief executive / chief financial officer: their trades carry more weight than other insiders'
TOP_ROLE = re.compile(r"chief executive|chief financial|\bceo\b|\bcfo\b|principal executive|principal financial", re.I)


# ---------------- small helpers ----------------

def money(v):
    a = abs(v)
    s = f"${a / 1e9:.1f}B" if a >= 1e9 else f"${a / 1e6:.1f}M" if a >= 1e6 else f"${a:,.0f}"
    return "-" + s if v < 0 else s


def pct(v):
    return f"{'+' if v >= 0 else ''}{v:.1f}%"


def to_date(s):
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def make(rule, rule_text, ticker, sector_of, day, text, numbers, link, strength, strength_why, chart, note="", docs=()):
    """Every rule builds its findings through here, so they all have the same fields.
    docs: accession numbers of the filings behind the finding, so the crawler can go read them."""
    return {"rule": rule, "rule_text": rule_text, "ticker": ticker, "sector": sector_of.get(ticker, "Other"),
            "date": day.isoformat() if isinstance(day, date) else day, "text": text, "numbers": numbers,
            "link": link, "strength": strength, "strength_why": strength_why, "note": note, "chart": chart,
            "docs": list(dict.fromkeys(docs))}   # dict.fromkeys drops repeats but keeps the order


def explain(f, calc, evidence=None):
    """Add what the spider shows at the end of its reading: the calculation, step by step (calc), and which lines
    of the filing the finding rests on (evidence, by the names the document reader uses; None = every line it found)."""
    f["calc"] = calc
    if evidence:
        f["evidence"] = evidence
    return f


def insider_trades(filings, codes):
    """Every transaction line with one of these codes (P = open-market buy, S = sale) in the saved Form 4s."""
    out = []
    for f in filings:
        ins = f.get("insider")
        # skip unread Form 4s, and big holders (banks, Berkshire) reporting stakes in OTHER companies
        if f["form"] != "4" or not ins or ins.get("other_issuer"):
            continue
        for t in ins["txs"]:
            d = to_date(t["date"])
            if t["code"] in codes and d:
                out.append({"ticker": f["ticker"], "date": d, "owner": ins["owner"], "role": ins.get("role", ""),
                            "code": t["code"], "shares": t["shares"], "price": t["price"], "value": t["value"],
                            "link": f["link"], "accession": f["accession"], "plan": ins.get("plan_10b5_1"),
                            "owned_after": t.get("owned_after"), "direct": t.get("direct")})
    return out


def match_planned_sales(filings):
    """For each read Form 144 (a planned sale), the saved Form 4 that most likely reports the actual sale:
    same company, sale lines in the window (notice day to PLANNED_WINDOW days after the planned date) whose shares add
    up to the planned amount, either all together or on one day (one Form 4 can report several planned sales). Names aren't compared: the notice is often filed in a trust's or a family's name.
    Returns {Form 144 accession: Form 4 filing, or None}."""
    out = {}
    form4s = [f for f in filings if f["form"] == "4" and f.get("insider") and not f["insider"].get("other_issuer")]
    for p in (f for f in filings if f["form"] == "144" and f.get("planned")):
        plan, out[p["accession"]] = p["planned"], None
        start = to_date(plan["notice_date"] or p["date"])
        end = to_date(plan["approx_date"] or p["date"])
        if not start or not end or not plan["shares"]:
            continue
        for f in form4s:
            if f["ticker"] != p["ticker"]:
                continue
            sales = [t for t in f["insider"]["txs"] if t["code"] == "S" and to_date(t["date"])
                     and start - timedelta(days=1) <= to_date(t["date"]) <= end + timedelta(days=PLANNED_WINDOW)]
            by_day = {}
            for t in sales:
                by_day[t["date"]] = by_day.get(t["date"], 0) + t["shares"]
            close = lambda n: abs(n - plan["shares"]) <= plan["shares"] * 0.005
            if sales and (close(sum(by_day.values())) or any(close(n) for n in by_day.values())):
                out[p["accession"]] = f
                break
    return out


def planned_sales(filings, sector_of, today=None):
    """A planned sale (Form 144) from the last PLANNED_RECENT days with no matching Form 4 saved yet, sized against
    the same company's saved insider sales. It says what was announced, not that the sale happened."""
    today = today or date.today()
    matched = match_planned_sales(filings)
    # the company's saved sales, one total per Form 4, to judge the size the same way large_sales does
    totals, sold_on = {}, {}
    for s in insider_trades(filings, {"S"}):
        if s["value"]:
            key = (s["ticker"], s["accession"])
            totals[key] = totals.get(key, 0) + s["value"]
            sold_on[key] = max(sold_on.get(key, s["date"]), s["date"])
    found, seen = [], set()
    for p in filings:
        plan = p.get("planned") if p["form"] == "144" else None
        if not plan or matched.get(p["accession"]) or not plan["value"]:
            continue
        same = (p["ticker"], plan["seller"], plan["shares"], plan["approx_date"])   # the same notice filed twice
        if same in seen:
            continue
        seen.add(same)
        filed = to_date(p["date"])
        if not filed or (today - filed).days > PLANNED_RECENT:
            continue
        ticker = p["ticker"]
        # only sales from before the notice: later ones weren't known when it was filed
        others = [v for key, v in totals.items() if key[0] == ticker and sold_on[key] < filed]
        who = plan["seller"].title() + (f" ({plan['relationship']})" if plan["relationship"] else "")
        when = f" around {plan['approx_date']}" if plan["approx_date"] else ""
        if len(others) >= SALE_MIN_OTHERS:
            med = statistics.median(others)
            times = plan["value"] / med if med else 0
            if times < SALE_MEDIUM_X:
                continue   # about the company's usual size: routine, not worth a finding
            level = "high" if times >= SALE_HIGH_X else "medium"
            why = f"{level}: {times:.0f}x the median of the company's saved insider sales ({SALE_HIGH_X}x+ = high, {SALE_MEDIUM_X}x+ = medium)"
            size = f", {times:.0f}x the median of the company's {len(others)} saved insider sales ({money(med)})"
        else:
            if plan["value"] < PLANNED_BIG:
                continue
            med, times, level = None, None, "low"
            why = f"low: over {money(PLANNED_BIG)}, but fewer than {SALE_MIN_OTHERS} saved insider sales to compare it with"
            size = ""
        if plan["plan_dates"] and level != "low":
            level = LOWER[level]
            why += f"; lowered to {level} because the notice says it is under a trading plan"
        calc = [f"Planned sale: {plan['shares']:,.0f} shares, about {money(plan['value'])} (the seller's own estimate on the Form 144)"]
        if med:
            calc += [f"Median of {ticker}'s {len(others)} saved insider sales: {money(med)}, from other filings (Form 4s, "
                     f"capped per company, so not a complete history)", f"{money(plan['value'])} ÷ {money(med)} = {times:.1f}x"]
        found.append(explain(make(
            "planned_sale", "a notice of a planned insider sale (Form 144) with no matching Form 4 saved yet",
            ticker, sector_of, filed,
            f"{who} filed notice to sell {plan['shares']:,.0f} {ticker} shares, about {money(plan['value'])}{when}{size}; "
            f"no saved Form 4 reports a sale of that size yet.",
            [["Planned shares", f"{plan['shares']:,.0f}"], ["Estimated value", money(plan["value"])],
             ["Planned date", plan["approx_date"] or "not given"],
             ["Median of saved sales", money(med) if med else "not enough sales"],
             ["Times the median", f"{times:.1f}x" if times is not None else "—"],
             ["Trading plan", ", ".join(plan["plan_dates"]) or "none listed"]],
            p["link"], level, why,
            # the same chart as a large sale: this notice against the company's other saved sales (none without a median)
            {"type": "sales", "this": plan["value"], "median": med, "label": "planned",
             "others": [{"date": a, "value": v, "owner": ""} for a, v in sorted(
                 ((f["date"], totals[(ticker, f["accession"])]) for f in filings
                  if (ticker, f["accession"]) in totals and sold_on[(ticker, f["accession"])] < filed))]}
            if med else {"type": "none"},
            "A Form 144 is filed before a sale and says what the seller expects; the sale may be smaller, later, or not "
            "happen. Saved Form 4s are capped per company, so a matching sale could be missing for that reason.",
            docs=[p["accession"]]), calc))
    return found


def share_class(text):
    """'COMMON STOCK, $0.001 par value per share' -> 'Common stock' (the par value is legal detail, not news)."""
    cls = re.sub(r",?\s*(\$[\d.]+\s*)?par value.*$", "", text or "shares", flags=re.I).strip()
    return cls.capitalize() if cls.isupper() else cls


def plain_name(name):
    """'STATE STREET CORPORATION' -> 'State Street Corporation'; names already in mixed case stay as filed."""
    if not name.isupper():
        return name
    # short all-caps words are usually abbreviations (LLC, FMR, LP); keep those, except little words like THE
    return " ".join(w if len(w.strip(",.")) <= 3 and w.strip(",.") not in ("THE", "AND", "OF") else w.capitalize()
                    for w in name.split())


def owner_key(name):
    """'The Vanguard Group, Inc.' and 'THE VANGUARD GROUP INC' are the same owner."""
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("inc", "").replace("llc", ""))


def stake_filings(filings):
    """Readable 13G / 13D filings about the watched company itself (not a bank's stakes in others), oldest first,
    each with its main owner: a filing often lists a parent and its funds, and the largest share speaks for it."""
    out = []
    for f in filings:
        st = f.get("stake") if f["form"] in ("13G", "13D") else None
        if not st or st.get("other_issuer") or st.get("unreadable") or not st.get("owners"):
            continue
        top = max(st["owners"], key=lambda p: p["pct"])
        day = to_date(st["event_date"]) or to_date(f["date"])
        out.append({"f": f, "st": st, "owner": top, "day": day, "key": (f["ticker"], owner_key(top["name"]))})
    return sorted(out, key=lambda r: (r["day"], r["f"]["date"]))


def ownership_events(filings, today=None):
    """What each recent 13G / 13D says, compared with the same owner's previous saved filing on that company:
    '13d' (any 13D), 'new' (first 13G: they crossed 5%), 'move' (stake up or down STAKE_MOVE+ points),
    'exit' (an update reporting under 5%). Owner-wide changes (HOLDER_WIDE+ companies at once) are set aside."""
    today = today or date.today()
    last, events = {}, []
    for r in stake_filings(filings):
        prev = last.get(r["key"])
        last[r["key"]] = r
        if (today - to_date(r["f"]["date"])).days > STAKE_RECENT:
            continue
        pct = r["owner"]["pct"]
        if r["f"]["form"] == "13D":
            events.append({**r, "kind": "13d", "prev": prev})
        elif not r["st"]["amend"]:
            events.append({**r, "kind": "new", "prev": prev})
        elif prev and abs(pct - prev["owner"]["pct"]) >= STAKE_MOVE:
            events.append({**r, "kind": "move", "prev": prev})
        elif pct < 5:
            events.append({**r, "kind": "exit", "prev": prev})
    # the same owner, the same kind of change, at many companies within a month: that's about the owner
    wide = set()
    for ev in events:
        same = {o["f"]["ticker"] for o in events if o["key"][1] == ev["key"][1] and o["kind"] == ev["kind"]
                and abs((o["day"] - ev["day"]).days) <= HOLDER_WIDE_DAYS}
        if len(same) >= HOLDER_WIDE:
            wide.add((ev["key"][1], ev["kind"]))
    kept = [ev for ev in events if (ev["key"][1], ev["kind"]) not in wide]
    return kept, sorted(wide)


def ownership_findings(filings, sector_of, today=None):
    """5%+ owners (Schedule 13G / 13D): a 13D, a new 5%+ owner, a stake that moved, or an owner going under 5%."""
    found = []
    events, _ = ownership_events(filings, today)
    for ev in events:
        f, st, o, prev = ev["f"], ev["st"], ev["owner"], ev["prev"]
        t, pct = f["ticker"], o["pct"]
        # "COMMON STOCK, $0.001 par value per share" -> "Common stock"; "STATE STREET CORPORATION" -> "State Street Corporation"
        cls, name = share_class(st["class"]), plain_name(o["name"])
        whose = name + ("'" if name.endswith("s") else "'s")
        as_of = f" as of {ev['day'].isoformat()}"
        before = prev["owner"]["pct"] if prev else None
        if ev["kind"] == "13d":
            rule, rule_text = "activist_stake", "a Schedule 13D: the longer form for 5%+ owners who don't certify they are passive"
            if pct < 5:
                level, why = "low", "low: a 13D update reporting under 5% (the owner is near or past the end of the 5%+ stake)"
            elif st["amend"]:
                level, why = "medium", "medium: an update to a 13D (an original 13D = high)"
            else:
                level, why = "high", "high: a first 13D (updates = medium)"
            text = (f"{name} filed a {'Schedule 13D update' if st['amend'] else 'Schedule 13D'} on {t}: "
                    f"{pct:g}% of the {cls}{as_of}. A 13D is the longer form for 5%+ owners who don't certify that "
                    f"they are passive investors.")
        else:
            rule, rule_text = "stake_change", "a 5%+ owner (Schedule 13G) newly over 5%, moving 1+ points, or going under 5%"
            if ev["kind"] == "new":
                level, why = "low", "low: a first 13G (the owner newly reports 5% or more)"
                text = f"{name} newly reports owning {pct:g}% of {t}'s {cls}{as_of} (a first Schedule 13G)."
            elif ev["kind"] == "move":
                move = pct - before
                level = "medium" if abs(move) >= STAKE_BIG_MOVE else "low"
                why = f"{level}: the stake moved {abs(move):.1f} points ({STAKE_BIG_MOVE:g}+ = medium, {STAKE_MOVE:g}+ = low)"
                text = (f"{whose} stake in {t} went from {before:g}% to {pct:g}% of the {cls}{as_of} "
                        f"({'up' if move > 0 else 'down'} {abs(move):.1f} points).")
            else:
                level, why = "low", "low: an update reporting under 5%"
                text = (f"{name} reports {pct:g}% of {t}'s {cls}{as_of}"
                        + (f", down from {before:g}%" if before is not None else "") + ", under the 5% line.")
        calc = [f"Share of the class in this filing: {pct:g}% ({o['shares']:,.0f} shares)" if o["shares"]
                else f"Share of the class in this filing: {pct:g}%"]
        if before is not None:
            calc.append(f"Previous saved filing by the same owner (another filing): {before:g}%; change = {pct - before:+.1f} points")
        found.append(explain(make(
            rule, rule_text, t, sector_of, f["date"], text,
            [["Owner", name], ["Share of the class", f"{pct:g}%"],
             ["Previous saved filing", f"{before:g}%" if before is not None else "none saved"],
             ["Shares", f"{o['shares']:,.0f}" if o["shares"] else "not given"],
             ["Form", f["form"] + (" (update)" if st["amend"] else "")], ["As of", ev["day"].isoformat()]],
            f["link"], level, why, {"type": "none"},
            "Only filings in the SEC's newer structured format (2025 on) are read, and up to 12 per company are saved, "
            "so an owner's earlier filings can be missing.", docs=[f["accession"]]), calc))
    return found


def latest_reports(filings):
    """The newest 10-Q or 10-K with numbers, for each ticker."""
    out = {}
    for f in sorted(filings, key=lambda f: f["date"], reverse=True):
        if f["form"] in ("10-Q", "10-K") and f.get("numbers") and f["ticker"] not in out:
            out[f["ticker"]] = f
    return out


def period_words(n):
    start, end = to_date(n.get("now_start")), to_date(n["now_end"])
    span = "quarter" if start and (end - start).days < 200 else "year"
    return f"{span} ended {end.isoformat()}"


def move_words(n):
    """'rose 12.0%' when both numbers are positive. With a loss on either side a % reads wrong
    (a smaller loss is "+50%"), so say where it went instead."""
    if n["before"] > 0 and n["now"] > 0:
        return f"{'rose' if n['pct'] >= 0 else 'fell'} {abs(n['pct']):.1f}%"
    return f"went from {money(n['before'])} to {money(n['now'])}"


# ---------------- rule 1: insider cluster ----------------

def recent_enough(day, today):
    """Is a trade from `day` recent enough to be a finding (not just history)?"""
    return (today - day).days <= INSIDER_RECENT


def insider_clusters(filings, sector_of, today=None):
    """2+ different insiders making open-market buys (code P) within CLUSTER_DAYS of each other.
    Several people choosing to buy with their own money around the same time is uncommon."""
    found, today = [], today or date.today()
    buys = insider_trades(filings, {"P"})
    for ticker in sorted({b["ticker"] for b in buys}):
        mine = sorted((b for b in buys if b["ticker"] == ticker), key=lambda b: b["date"])
        i = 0
        while i < len(mine):
            window = [b for b in mine[i:] if (b["date"] - mine[i]["date"]).days <= CLUSTER_DAYS]
            owners = sorted({b["owner"] for b in window})
            if len(owners) < 2:
                i += 1
                continue
            total = sum(b["value"] for b in window)
            first, last = window[0]["date"], window[-1]["date"]
            if not recent_enough(last, today):
                i += len(window)   # an old cluster is history, not news
                continue
            tops = sorted({b["owner"] for b in window if TOP_ROLE.search(b["role"] or "")})
            high = len(owners) >= 3 or total >= CLUSTER_BIG_TOTAL or bool(tops)
            found.append(make(
                "insider_cluster", f"2+ different insiders made open-market buys within {CLUSTER_DAYS} days",
                ticker, sector_of, last,
                f"{len(owners)} different {ticker} insiders bought shares on the open market between "
                f"{first.isoformat()} and {last.isoformat()}, {money(total)} in total.",
                [["Insiders", ", ".join(owners)], ["Buy lines", str(len(window))], ["Total value", money(total)],
                 ["Days from first to last buy", str((last - first).days)]],
                window[-1]["link"],
                "high" if high else "medium",
                (f"high: 3+ insiders, {money(CLUSTER_BIG_TOTAL)}+ in total, or a CEO/CFO among them"
                 + (f" ({', '.join(tops)})" if tops else "")) if high
                else f"medium: 2 insiders, under {money(CLUSTER_BIG_TOTAL)} in total",
                {"type": "trades", "points": [{"date": b["date"].isoformat(), "owner": b["owner"], "kind": "buy",
                                               "value": b["value"]} for b in window]},
                INSIDER_NOTE, docs=[b["accession"] for b in reversed(window)]))
            i += len(window)   # these buys are reported now; don't count them in a second cluster
    return found


# ---------------- rule 2: unusually large sale ----------------

def large_sales(filings, sector_of, today=None):
    """A sale far bigger than the median of the same company's EARLIER saved sales. Only earlier ones: comparing with
    sales that came later would use what wasn't known on the day (and an old sale would keep being re-judged).
    Pre-planned 10b5-1 sales are set up months ahead, so they rank one level lower."""
    found, today = [], today or date.today()
    # one sale per Form 4: a single sale is often split into many lines at slightly different prices
    events = {}
    for s in insider_trades(filings, {"S"}):
        e = events.setdefault(s["accession"], {**s, "value": 0.0, "shares": 0.0, "direct_sold": 0.0, "after": None, "stake_ok": True})
        e["value"] += s["value"]
        e["shares"] += s["shares"]
        e["date"] = max(e["date"], s["date"])
        if s["direct"] == "D":   # share of stake: direct holdings only; the last direct line says what's left
            e["direct_sold"] += s["shares"]
            if s["owned_after"] is None:
                e["stake_ok"] = False
            e["after"] = s["owned_after"]
    events = [e for e in events.values() if e["value"] > 0]   # no price reported = nothing to compare
    for ticker in sorted({e["ticker"] for e in events}):
        mine = [e for e in events if e["ticker"] == ticker]
        for e in mine:
            if not recent_enough(e["date"], today):
                continue   # an old sale is only history for the ones after it
            others = [o["value"] for o in mine if o is not e and o["date"] < e["date"]]   # earlier sales only
            if len(others) < SALE_MIN_OTHERS:
                continue
            med = statistics.median(others)
            times = e["value"] / med if med else 0
            if times < SALE_MEDIUM_X:
                continue
            level = "high" if times >= SALE_HIGH_X else "medium"
            why = f"{level}: {times:.0f}x the median of the company's earlier saved sales ({SALE_HIGH_X if level == 'high' else SALE_MEDIUM_X}x+ = {level})"
            plan = {True: "the Form 4 marks it as a pre-planned 10b5-1 trade",
                    False: "the Form 4 does not mark it as a pre-planned 10b5-1 trade",
                    None: "the Form 4 doesn't say whether it was a pre-planned 10b5-1 trade"}[e["plan"]]
            stake = (e["direct_sold"] / (e["direct_sold"] + e["after"]) * 100
                     if e["stake_ok"] and e["after"] is not None and e["direct_sold"] > 0 else None)
            if stake is not None and stake >= STAKE_RAISE and level != "high":
                level = HIGHER[level]
                why += f"; raised to {level} because it was {stake:.0f}% of their direct holding ({STAKE_RAISE}%+ raises)"
            if TOP_ROLE.search(e["role"] or "") and level != "high":
                level = HIGHER[level]
                why += f"; raised to {level} because the seller is the {e['role']}"
            if e["plan"] is True:
                level = LOWER[level]
                why += f"; lowered to {level} because it was a pre-planned 10b5-1 trade"
            place = 1 + sum(1 for o in others if o > e["value"])   # 1 = bigger than every earlier saved sale
            bigger_than = sum(1 for o in others if o < e["value"]) / len(others) * 100   # its percentile among them
            who = e["owner"] + (f" ({e['role']})" if e["role"] else "")
            calc = [f"This sale: {money(e['value'])} ({e['shares']:,.0f} shares), adding up every sale line on this Form 4",
                    f"Median of the {len(others)} earlier saved sales by {ticker} insiders: {money(med)}. Those come from other "
                    f"Form 4s, and the saved Form 4s are capped per company, so this is not a complete history",
                    f"{money(e['value'])} ÷ {money(med)} = {times:.1f}x"]
            if stake is not None:
                calc.append(f"Share of direct holding: {e['direct_sold']:,.0f} sold ÷ ({e['direct_sold']:,.0f} sold + "
                            f"{e['after']:,.0f} still held) = {stake:.1f}%")
            found.append(explain(make(
                "large_sale", f"an insider sale at least {SALE_MEDIUM_X}x the median of the company's other saved sales",
                ticker, sector_of, e["date"],
                f"{who} sold {money(e['value'])} of {ticker} stock, {times:.0f}x the median of the company's "
                f"{len(others)} earlier saved insider sales ({money(med)})"
                + (f", and {stake:.0f}% of their direct holding" if stake is not None else "") + f"; {plan}.",
                [["Sale value", money(e["value"])], ["Shares", f"{e['shares']:,.0f}"],
                 ["Median of earlier sales", money(med)], ["Times the median", f"{times:.1f}x"],
                 ["Earlier sales compared", str(len(others))],
                 ["Percentile among earlier sales", f"bigger than {bigger_than:.0f}% of them"],
                 ["Rank with the earlier sales", f"{place} of {len(others) + 1}"],
                 ["Share of direct holding sold", f"{stake:.1f}%" if stake is not None else "not reported"],
                 ["10b5-1 plan", {True: "yes", False: "no", None: "not stated"}[e["plan"]]]],
                e["link"], level, why,
                {"type": "sales", "this": e["value"], "median": med,
                 "others": sorted(({"date": o["date"].isoformat(), "value": o["value"], "owner": o["owner"]}
                                   for o in mine if o is not e and o["date"] < e["date"]), key=lambda o: o["date"])},
                INSIDER_NOTE, docs=[e["accession"]]), calc))
    return found


def first_buys(filings, sector_of, today=None):
    """An insider's first open-market buy in the saved history, when the same person has at least
    FIRST_BUY_MIN_PAST earlier saved Form 4s with no buy (grants, sales, tax withholding...).
    Worded as "first in the saved history": the saved Form 4s are capped, so it may not be their first ever."""
    found = []
    forms = sorted((f for f in filings if f["form"] == "4" and f.get("insider") and not f["insider"].get("other_issuer")),
                   key=lambda f: f["date"])
    by_person = {}
    for f in forms:
        by_person.setdefault((f["ticker"], f["insider"]["owner"]), []).append(f)
    for (ticker, owner), fs in by_person.items():
        first = next((i for i, f in enumerate(fs) if any(t["code"] == "P" for t in f["insider"]["txs"])), None)
        if first is None or first < FIRST_BUY_MIN_PAST:
            continue
        f = fs[first]
        if not recent_enough(to_date(f["date"]), today or date.today()):
            continue   # an old first buy is history, not news
        buys = [t for t in f["insider"]["txs"] if t["code"] == "P"]
        value, shares = sum(t["value"] for t in buys), sum(t["shares"] for t in buys)
        role = f["insider"].get("role", "")
        top = bool(TOP_ROLE.search(role or ""))
        level = "high" if top and value >= CLUSTER_BIG_TOTAL else "medium" if top or value >= CLUSTER_BIG_TOTAL else "low"
        found.append(make(
            "first_buy", f"an insider's first open-market buy after {FIRST_BUY_MIN_PAST}+ earlier saved Form 4s without one",
            ticker, sector_of, to_date(f["date"]),
            f"{owner}" + (f" ({role})" if role else "") + f" bought {money(value)} of {ticker} stock on the open market, "
            f"the first buy among this person's {first + 1} saved Form 4s.",
            [["Buy value", money(value)], ["Shares", f"{shares:,.0f}"], ["Earlier saved Form 4s without a buy", str(first)],
             ["Role", role or "not stated"]],
            f["link"], level,
            f"{level}: " + ("a CEO/CFO and " if top else "") + f"{money(value)} "
            f"(CEO/CFO and {money(CLUSTER_BIG_TOTAL)}+ = high, either one = medium, else low)",
            {"type": "trades", "points": [{"date": t["date"], "owner": owner, "kind": "buy", "value": t["value"]} for t in buys]},
            INSIDER_NOTE + " So \"first\" means first in the saved history, not necessarily first ever.", docs=[f["accession"]]))
    return found


# ---------------- rule 3: revenue and profit moving opposite ways ----------------

def revenue_profit_split(filings, sector_of):
    """In the latest report, revenue went one way and net or operating income went the other."""
    found = []
    for ticker, f in latest_reports(filings).items():
        nums = {n["label"]: n for n in f["numbers"]}
        rev = nums.get("Revenue")
        if not rev or "pct" not in rev or abs(rev["pct"]) < SPLIT_MIN_MOVE:
            continue
        split = []
        for label in ("Net income", "Operating income"):
            n = nums.get(label)
            # only compare numbers for the exact same period as the revenue
            if not n or "pct" not in n or n["now_end"] != rev["now_end"]:
                continue
            if abs(n["pct"]) >= SPLIT_MIN_MOVE and (rev["pct"] > 0) != (n["pct"] > 0):
                split.append(n)
        if not split:
            continue
        gap = max(abs(rev["pct"] - n["pct"]) for n in split)
        level = "high" if gap >= SPLIT_HIGH_GAP else "medium" if gap >= SPLIT_MEDIUM_GAP else "low"
        parts = " and ".join(f"{n['label'].lower()} {move_words(n)}" for n in split)
        shown = [n for n in (rev, nums.get("Net income"), nums.get("Operating income"))
                 if n and "pct" in n and n["now_end"] == rev["now_end"]]
        calc = [f"{n['label']}: {money(n['before'])} a year earlier → {money(n['now'])} now = {pct(n['pct'])}" for n in shown]
        calc.append(f"Largest gap between revenue's move and a profit line's move: {gap:.0f} points")
        if any(n.get("before_link") and n["before_link"] != f.get("folder") for n in shown):
            calc.append(f"Some year-earlier figures come from an earlier {f['form']}, not this one (it didn't repeat them)")
        found.append(explain(make(
            "revenue_profit_split", f"revenue and net or operating income moved in opposite directions, each by {SPLIT_MIN_MOVE}%+",
            ticker, sector_of, f["date"],
            f"In its {f['form']} for the {period_words(rev)}, {ticker}'s revenue {move_words(rev)} from a year "
            f"earlier while {parts}.",
            [[n["label"], f"{money(n['before'])} → {money(n['now'])} ({pct(n['pct'])})"] for n in shown],
            f["link"], level,
            f"{level}: {gap:.0f} points between the moves ({SPLIT_HIGH_GAP}+ = high, {SPLIT_MEDIUM_GAP}+ = medium, less = low)",
            {"type": "bars", "items": [{"label": n["label"], "pct": n["pct"], "before": n["before"], "now": n["now"]}
                                       for n in shown]}, docs=[f["accession"]]), calc, [n["label"] for n in shown]))
    return found


# ---------------- rule 4: revenue growth far from the sector ----------------

def sector_outliers(filings, sector_of, stats=None):
    """Revenue growth (latest report, vs a year earlier) far from the median of its sector.
    If you pass a dict as stats, it's filled with every sector's numbers, for charts."""
    found = []
    stats = {} if stats is None else stats
    growth = {}
    for t, f in latest_reports(filings).items():
        rev = next((n for n in f["numbers"] if n["label"] == "Revenue" and "pct" in n), None)
        if rev:
            growth[t] = (rev["pct"], f, rev)
    for sector in sorted(set(sector_of.values())):
        everyone = [t for t, s in sector_of.items() if s == sector]
        members = {t: growth[t] for t in everyone if t in growth}
        missing = [t for t in everyone if t not in growth]
        if len(members) < SECTOR_MIN_COMPANIES:
            stats[sector] = {"median": None, "growth": {t: g[0] for t, g in members.items()}, "missing": missing,
                             "skipped": f"only {len(members)} of {len(everyone)} companies have a revenue growth "
                                        f"figure; needs {SECTOR_MIN_COMPANIES}"}
            continue
        med = statistics.median(g[0] for g in members.values())
        stats[sector] = {"median": med, "growth": {t: g[0] for t, g in members.items()}, "missing": missing, "skipped": ""}
        for t, (p, f, rev) in members.items():
            gap = p - med
            if abs(gap) < SECTOR_MEDIUM_GAP:
                continue
            level = "high" if abs(gap) >= SECTOR_HIGH_GAP else "medium"
            calc = [f"Revenue: {money(rev['before'])} a year earlier → {money(rev['now'])} now = {pct(p)}",
                    f"{sector} median: the middle of {len(members)} companies' revenue growth, each from its own latest "
                    f"report (other filings) = {pct(med)}",
                    f"Difference: {pct(p)} − ({pct(med)}) = {gap:+.0f} points"]
            found.append(explain(make(
                "sector_outlier", f"revenue growth {SECTOR_MEDIUM_GAP}+ points from the sector median",
                t, sector_of, f["date"],
                f"{t}'s revenue was {'up' if p >= 0 else 'down'} {abs(p):.1f}% from a year earlier in its latest report, "
                f"{abs(gap):.0f} points {'above' if gap > 0 else 'below'} the {sector} median of {pct(med)}.",
                [["Revenue growth", pct(p)], ["Sector median", pct(med)], ["Difference", f"{gap:+.0f} points"],
                 ["Revenue", f"{money(rev['before'])} → {money(rev['now'])}"],
                 ["Companies in the median", str(len(members))]],
                f["link"], level,
                f"{level}: {abs(gap):.0f} points from the median ({SECTOR_HIGH_GAP}+ = high, {SECTOR_MEDIUM_GAP}+ = medium)",
                {"type": "strip", "median": med, "this": t,
                 "points": [{"ticker": x, "pct": g[0]} for x, g in sorted(members.items(), key=lambda kv: kv[1][0])]},
                f"Each company's latest report can cover a different period ({period_words(rev)} here)."
                + (f" No revenue growth figure for: {', '.join(missing)}." if missing else ""), docs=[f["accession"]]), calc, ["Revenue"]))
    return found


# ---------------- rule 5: flagged 8-K near insider trading ----------------

def insider_trades_near_8k(filings, sector_of, flagged_items):
    """An 8-K with an item marked "worth a closer look" (flagged_items: code -> name) filed
    within NEAR_8K_DAYS of insider buys or sales at the same company. Timing only, nothing more."""
    found = []
    trades = insider_trades(filings, {"P", "S"})
    for f in filings:
        if f["form"] != "8-K":
            continue
        hit = [c.strip() for c in (f.get("items") or "").split(",") if c.strip() in flagged_items]
        day = to_date(f["date"])
        if not hit or not day:
            continue
        near = [t for t in trades if t["ticker"] == f["ticker"] and abs((t["date"] - day).days) <= NEAR_8K_DAYS]
        if not near:
            continue
        closest = min(near, key=lambda t: abs((t["date"] - day).days))
        gap = (closest["date"] - day).days
        when = "on the same day" if gap == 0 else f"{abs(gap)} days {'before' if gap < 0 else 'after'} it"
        # count Form 4s, not transaction lines: one sale is often split into many lines
        buys = {t["accession"] for t in near if t["code"] == "P"}
        sales = {t["accession"] for t in near if t["code"] == "S"}
        bval = sum(t["value"] for t in near if t["code"] == "P")
        sval = sum(t["value"] for t in near if t["code"] == "S")
        did = " and ".join(x for x in [f"{len(buys)} Form 4{'s' if len(buys) != 1 else ''} with open-market buys ({money(bval)})" if buys else "",
                                       f"{len(sales)} Form 4{'s' if len(sales) != 1 else ''} with sales ({money(sval)})" if sales else ""] if x)
        names = "; ".join(flagged_items[c] for c in hit)
        level = "medium" if abs(gap) <= NEAR_8K_CLOSE_DAYS else "low"
        found.append(make(
            "8k_near_insider_trades", f"an 8-K with a flagged item and insider trades within {NEAR_8K_DAYS} days",
            f["ticker"], sector_of, day,
            f"{f['ticker']} filed an 8-K on {day.isoformat()} ({names}), and insiders reported {did} within "
            f"{NEAR_8K_DAYS} days of it, the closest {when}.",
            [["8-K items", ", ".join(f"{c} {flagged_items[c]}" for c in hit)],
             ["Form 4s with buys", f"{len(buys)} ({money(bval)})"], ["Form 4s with sales", f"{len(sales)} ({money(sval)})"],
             ["Closest trade", f"{closest['date'].isoformat()} ({gap:+d} days)"]],
            f["link"], level,
            f"{level}: closest trade {abs(gap)} days from the 8-K ({NEAR_8K_CLOSE_DAYS} days or less = medium, otherwise low)",
            {"type": "timeline", "event": day.isoformat(), "event_label": names,
             "points": [{"date": t["date"].isoformat(), "kind": "buy" if t["code"] == "P" else "sale",
                         "value": t["value"], "owner": t["owner"]} for t in sorted(near, key=lambda t: t["date"])]},
            INSIDER_NOTE, docs=[f["accession"]] + [t["accession"] for t in sorted(near, key=lambda t: abs((t["date"] - day).days))]))
    return found


def risk_factor_changes(filings, sector_of):
    """The latest 10-Q/10-K added or removed risk-factor paragraphs compared with the previous one
    of the same form. The crawler did the comparing (sources/sec_text.py); this turns it into findings."""
    found, latest = [], {}
    for f in sorted(filings, key=lambda f: f["date"], reverse=True):   # newest scanned report per company
        if f.get("text_scan") and f["ticker"] not in latest:
            latest[f["ticker"]] = f
    for f in latest.values():
        rf = (f.get("text_scan") or {}).get("rf") or {}
        if rf.get("status") != "ok" or not (rf.get("n_added") or rf.get("n_removed")):
            continue
        added, removed, kept = rf["n_added"], rf["n_removed"], rf["kept"]
        share = added / max(1, added + kept) * 100   # share of the new section's sentences that are new
        level = ("high" if share >= RF_HIGH_SHARE else "medium" if share >= RF_MEDIUM_SHARE else "low") if added >= RF_MIN_NEW else "low"
        first = rf["added"][0] if rf["added"] else None
        found.append(make(
            "risk_factor_changes", "risk-factor sentences added or removed since the previous filing of the same form",
            f["ticker"], sector_of, to_date(f["date"]),
            f"{share:.0f}% of the sentences in the risk-factors section of {f['ticker']}'s {f['form']} filed {f['date']} are new "
            f"({added} new, {removed} dropped) compared with its {f['form']} filed {rf['against_date']}.",
            [["New sentences", f"{added} ({share:.0f}% of the section)"], ["Dropped sentences", str(removed)],
             ["Carried over", str(kept)], ["Compared with", f"{f['form']} filed {rf['against_date']}"]],
            f["link"], level,
            f"{level}: {share:.0f}% new ({RF_HIGH_SHARE}%+ = high, {RF_MEDIUM_SHARE}%+ = medium, and under {RF_MIN_NEW} new sentences is always low)",
            {"type": "rfdiff", "added": [{"text": x["text"][:300], "page": x["page"]} for x in rf["added"][:3]],
             "removed": [{"text": x["text"][:300], "page": x["page"]} for x in rf["removed"][:2]],
             "n_added": added, "n_removed": removed, "kept": kept},
            "Compared sentence by sentence with numbers ignored; sentences at least 85% alike count as the same. "
            "A yearly 10-K often rewrites much of this section, so a high share says the wording changed, not that the business did."
            + (f" First new passage is on page {first['page']}." if first else ""),
            docs=[f["accession"]]))
    return found


def red_flag_findings(filings, sector_of):
    """A company states a red flag about itself (going-concern doubt, material weakness, restatement,
    covenant problem) in its latest report or a recent press release. Strength is set per phrase in sec_text.RED_FLAGS."""
    found = []
    for f in filings:
        for where, flags in (("text_scan", (f.get("text_scan") or {}).get("flags")), ("press", (f.get("press") or {}).get("flags"))):
            by_kind = {}
            for x in flags or []:
                by_kind.setdefault(x["kind"], []).append(x)
            for kind, xs in by_kind.items():
                x = xs[0]
                doc = f"{f['form']}" if where == "text_scan" else f"8-K press release"
                found.append(make(
                    "red_flag", "a red-flag phrase the company states about itself (negated or maybe-wording skipped)",
                    f["ticker"], sector_of, to_date(f["date"]),
                    f"{f['ticker']}'s {doc} filed {f['date']} says: \"{x['quote'][:220]}\"",
                    [["Phrase", x["phrase"]], ["Page", str(x["page"])], ["Times in this document", f"{len(xs)}" + (" (capped at 3)" if len(xs) >= 3 else "")]],
                    (f.get("press") or {}).get("url") or f["link"] if where == "press" else f["link"], x["strength"],
                    f"{x['strength']}: {x['label'].lower()} is a {x['strength']}-strength phrase (going concern and material weakness = high, restatement and covenant = medium)",
                    {"type": "quote", "label": x["label"], "quotes": [{"text": y["quote"], "page": y["page"]} for y in xs]},
                    "Found by matching phrases; a person should read the quote in context.", docs=[f["accession"]]))
    return found


# ---------------- all together ----------------

def rank(found):
    """Strongest first, then newest first."""
    return sorted(found, key=lambda f: (STRENGTH_RANK[f["strength"]], f["date"]), reverse=True)


def build_findings(filings, sector_of, flagged_items, companies=None, news=None, shorts=None, frames=None,
                   short_interest=None, insider_history=None, holdings_13f=None, headlines=None, private=False):
    """Run every rule on the watched companies. Returns (ranked findings, stats).
    companies (saved company records, with their quarterly "history") adds the accounting checks;
    stats["accounting"] then says, per company and check, whether it flagged, passed, or couldn't run.
    A rule that breaks is printed and skipped, so the others still run."""
    filings = [f for f in filings if f["ticker"] in sector_of]   # ignore companies you stopped watching
    # the insider rules also see older Form 4s from the SEC's data sets, as history to compare with (copies only)
    from sources.insider_history import with_history
    insiders = with_history(filings, {"filings": {a: r for a, r in (insider_history or {}).get("filings", {}).items()
                                                  if r["ticker"] in sector_of}})
    stats, found = {}, []
    rules = [("insider cluster", lambda: insider_clusters(insiders, sector_of)),
             ("large sale", lambda: large_sales(insiders, sector_of)),
             ("planned sale", lambda: planned_sales(insiders, sector_of)),
             ("5%+ owners", lambda: ownership_findings(filings, sector_of)),
             ("revenue vs profit", lambda: revenue_profit_split(filings, sector_of)),
             ("sector outlier", lambda: sector_outliers(filings, sector_of, stats)),
             ("8-K near insider trades", lambda: insider_trades_near_8k(insiders, sector_of, flagged_items)),
             ("risk-factor changes", lambda: risk_factor_changes(filings, sector_of)),
             ("red flags", lambda: red_flag_findings(filings, sector_of))]
    if companies:
        from findings import accounting as findings_accounting   # imported here because it imports from this file
        coverage = stats.setdefault("accounting", {})
        rules.append(("accounting checks", lambda: findings_accounting.accounting_findings(companies, sector_of, coverage)))
    rules.insert(2, ("first buy", lambda: first_buys(insiders, sector_of)))
    if shorts:
        from sources import shorts as short_source
        rules.append(("short volume", lambda: short_source.short_findings(shorts, sector_of, make)))
        stats["shorts"] = {t: short_source.series(shorts, t)[-21:] for t in sector_of}
    if short_interest:
        from sources import short_interest as si_source
        rules.append(("short interest", lambda: si_source.findings(short_interest, sector_of, make)))
        stats["short_interest"] = {t: si_source.series(short_interest, t) for t in sector_of}
    if frames and companies:
        from sources import frames as frames_source
        ciks = {t: c["cik"] for t, c in companies.items() if t in sector_of and c.get("cik")}
        rules.append(("all large companies", lambda: frames_source.market_findings(frames, ciks, sector_of, make)))
        stats["market"], pools = frames_source.placement(frames, ciks)
        stats["market_missing"] = {t: frames_source.why_not_placed(frames, c) for t, c in ciks.items() if t not in stats["market"]}
        # the middle of all large companies on each measure, for the charts' reference lines
        stats["market_medians"] = {k: statistics.median(v) for k, v in pools.items() if v}
    if holdings_13f:
        from sources import holdings_13f as holdings_source
        rules.append(("big funds", lambda: holdings_source.findings(holdings_13f, sector_of, make)))
    if news:
        from sources import news as news_source
        rules.append(("news spike", lambda: news_source.news_findings(news, sector_of, make)))
        # every company's recent-vs-normal numbers, for the overview chart (also the ones that didn't flag)
        stats["news"] = {tk: {**sp, "status": "ok"} if (sp := news_source.spike(n["daily"])) else {"status": "not enough days yet"}
                         for tk, n in news.items() if tk in sector_of and n.get("daily") is not None} | \
                        {tk: {"status": n.get("status", "not fetched")} for tk, n in news.items() if tk in sector_of and n.get("daily") is None}
    if news is not None:   # the news finder (Stage 3): 8-Ks with no story, spikes with no 8-K
        from findings import news_flags
        rules.append(("8-K without news", lambda: news_flags.eight_k_without_coverage(
            filings, news, headlines, sector_of, make, private=private, flagged_items=flagged_items)))
        rules.append(("news without 8-K", lambda: news_flags.spike_without_8k(filings, news, sector_of, make)))
    for name, rule in rules:
        try:
            found += rule()
        except Exception as e:
            print(f"Findings rule '{name}' failed and was skipped: {e}")
    stats["rarity"] = mark_common_rules(found, len(sector_of), stats.get("accounting", {}))
    try:   # runs last, on everything above; the rarity marking doesn't apply to it
        from findings import convergence as findings_convergence
        extra, stats["convergence"] = findings_convergence.convergence(found, sector_of, date.today())
        found += extra
    except Exception as e:
        print(f"Findings rule 'convergence' failed and was skipped: {e}")
    add_public_at(found, insiders)
    return rank(found), stats


def add_public_at(found, filings):
    """Give each finding `public_at`: when the newest filing behind it was public (timing.py). A finding's `date`
    stays the event's date; public_at is what the event study and paper trading may act on. A finding with no
    filing behind it (news, short volume, ...) is public at the end of its own date."""
    import timing
    by_acc = {f["accession"]: f for f in filings}
    for x in found:
        docs = [by_acc[a] for a in x.get("docs") or [] if a in by_acc]
        when = timing.public_at(docs) if docs else None
        if when is None and x.get("date"):
            when = timing.end_of_day(str(x["date"]))
        x["public_at"] = when.isoformat() if when else None


ACCOUNTING_RULES = {"receivables_vs_revenue": "Receivables vs revenue", "inventory_vs_revenue": "Inventory vs revenue",
                    "share_count": "Share count", "debt_vs_cash": "Debt vs cash", "margins": "Margins",
                    "impairment": "Impairment", "profit_vs_cash": "Profit vs cash"}


def mark_common_rules(found, n_companies, coverage):
    """A rule that fires for more than RARE_SHARE % of the companies it could check isn't telling those
    companies apart, so its findings rank one level lower (and strength_why says so).
    For accounting checks the count is the companies that report the numbers, not all of them."""
    share = {}
    for rule in {f["rule"] for f in found}:
        tickers = {f["ticker"] for f in found if f["rule"] == rule}
        col = ACCOUNTING_RULES.get(rule)
        base = (sum(1 for row in coverage.values() if row.get(col, "").startswith(("flag", "checked"))) if col else n_companies) or 1
        share[rule] = {"companies": len(tickers), "out_of": base, "pct": round(len(tickers) / base * 100, 1)}
    for f in found:
        r = share[f["rule"]]
        if r["pct"] > RARE_SHARE and f["strength"] != "low":
            f["strength"] = LOWER[f["strength"]]
            f["strength_why"] += (f"; lowered to {f['strength']} because this rule flags {r['companies']} of {r['out_of']} "
                                  f"companies ({r['pct']:.0f}%, over {RARE_SHARE}% is common)")
    return share
