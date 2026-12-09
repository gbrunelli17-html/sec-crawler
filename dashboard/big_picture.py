"""
dashboard/big_picture.py: the "Big picture" tab, the page's summary.

Two halves:
  1. Where to look first: the companies where the most stands out, in an order that is spelled out on the page,
     and the newest high findings.
  2. Across the market: what the saved numbers add up to, sector by sector (revenue growth, how the watched
     companies place among all large companies, insider buying and selling, which kinds of finding are coming up).

Everything here is worked out from data the page already has (findings and their stats, saved filings).
It says what happened. It never says what to do or what will happen, and it never claims one thing caused another.
No FINRA or FRED numbers are used here, so this tab is the same on the public page.
"""
import html
import json
from datetime import date, timedelta

from findings import rules as fd

e = html.escape
TOP = 6          # companies in "Where to look first"
RECENT = 6       # newest high findings listed
STRENGTHS = ("high", "medium", "low")


def nice(d):
    """2026-11-20 -> Nov 20, 2026"""
    try:
        return date.fromisoformat(str(d)[:10]).strftime("%b %-d, %Y")
    except ValueError:
        return str(d)


def ranked_companies(found, convergence):
    """Companies with findings, most to look at first. The order, as the page says it:
    1) how many independent kinds of source lined up in their busiest 30 days, 2) high findings, 3) medium, 4) all."""
    per = {}
    for f in found:
        p = per.setdefault(f["ticker"], {"ticker": f["ticker"], "sector": f["sector"], "high": 0, "medium": 0, "low": 0, "items": []})
        p[f["strength"]] += 1
        p["items"].append(f)
    for p in per.values():
        c = convergence.get(p["ticker"]) or {}
        p["kinds"] = c.get("kinds", [])
        p["lined_up"] = c.get("independent", 0)
        p["span"] = (c.get("start"), c.get("end"))
        # the finding to show: strongest first, then newest
        p["lead"] = min(p["items"], key=lambda f: (STRENGTHS.index(f["strength"]), -date.fromisoformat(f["date"][:10]).toordinal()))
    return sorted(per.values(), key=lambda p: (-p["lined_up"], -p["high"], -p["medium"], -len(p["items"]), p["ticker"]))


def look_first(found, stats):
    ranked = ranked_companies(found, stats.get("convergence") or {})
    if not ranked:
        return '<p class="muted">No findings yet, so nothing stands out. Run a check to fill this in.</p>'
    cards = []
    for i, p in enumerate(ranked):   # all of them; the page shows the first TOP that fit the sector filter
        lead = p["lead"]
        if p["lined_up"] >= 2:
            start, end = p["span"]
            lined = (f'<p class="bp-lined"><b>{p["lined_up"]} kinds of source lined up</b> between {e(nice(start))} and {e(nice(end))}: '
                     f'{e(", ".join(p["kinds"]))}.</p>')
        else:
            lined = '<p class="bp-lined muted">Findings from one kind of source only.</p>'
        counts = "".join(f'<span class="bp-n bp-{s}" title="{s} findings">{p[s]} {s}</span>' for s in STRENGTHS if p[s])
        cards.append(f'''
      <article class="bp-co{" bp-lead" if i == 0 else ""}"{" hidden" if i >= TOP else ""} data-s="{e(p["sector"])}" data-t="{e(p["ticker"])}">
        <header><button class="bp-t" data-deep data-t="{e(p["ticker"])}" title="Open {e(p["ticker"])}'s company page">{e(p["ticker"])}</button>
          <span class="bp-sec">{e(p["sector"])}</span><span class="bp-counts">{counts}</span></header>
        {lined}
        <p class="bp-say">{e(lead["text"])}</p>
        <footer><span>{e(fd_rule(lead["rule"]))}, {e(nice(lead["date"]))}</span>
          <a href="{e(lead["link"])}" target="_blank" rel="noopener">Source on SEC.gov ↗</a></footer>
      </article>''')
    return (f'<div class="bp-cos" data-top="{TOP}">{"".join(cards)}</div>'
            '<p class="bp-more"></p><p class="bp-empty" hidden>No findings in this sector.</p>')


def fd_rule(rule):
    # the plain names live in view.py; imported here lazily so this file stays small
    from dashboard.view import RULE_TITLES
    return RULE_TITLES.get(rule, rule)


def newest_high(found):
    high = sorted((f for f in found if f["strength"] == "high"), key=lambda f: f["date"], reverse=True)[:RECENT]
    if not high:
        return '<p class="muted">No high findings right now.</p>'
    rows = "".join(f'''
        <li data-s="{e(f["sector"])}" data-t="{e(f["ticker"])}"><time>{e(nice(f["date"]))}</time>
          <button class="bp-tk" data-deep data-t="{e(f["ticker"])}">{e(f["ticker"])}</button>
          <span>{e(f["text"])}</span><a href="{e(f["link"])}" target="_blank" rel="noopener" aria-label="Source on SEC.gov">↗</a></li>''' for f in high)
    return f'<ol class="bp-feed">{rows}</ol>'


def sector_growth(stats, sector_order):
    """Each sector's middle (median) revenue growth vs a year earlier, as bars either side of zero."""
    rows = [(s, stats[s]) for s in sector_order if isinstance(stats.get(s), dict) and "growth" in stats[s]]
    have = [(s, st) for s, st in rows if st.get("median") is not None]
    if not have:
        return '<p class="muted">No sector has enough revenue figures for a median yet.</p>'
    span = max(abs(st["median"]) for _, st in have) or 1
    bars = []
    for s, st in sorted(have, key=lambda r: -r[1]["median"]):
        m = st["median"]
        w = max(1.5, abs(m) / span * 50)   # half the track each side of zero
        side = "up" if m >= 0 else "down"
        lead = max(st["growth"].items(), key=lambda kv: kv[1])
        bars.append(f'<li data-s="{e(s)}" title="{e(s)}: middle company {fd.pct(m)}; fastest {e(lead[0])} {fd.pct(lead[1])}; {len(st["growth"])} companies with a figure">'
                    f'<span class="bp-gl">{e(s)}</span><span class="bp-track"><i class="bp-{side}" style="--w:{w:.1f}%"></i></span>'
                    f'<b>{fd.pct(m)}</b></li>')
    skipped = [f"{s} ({st['skipped']})" for s, st in rows if st.get("median") is None and st.get("skipped")]
    note = f'<p class="bp-note">No median for {e("; ".join(skipped))}.</p>' if skipped else ""
    return f'<ul class="bp-growth">{"".join(bars)}</ul>{note}'


def market_place(stats):
    """How the watched companies place among every large company in the SEC's frames (latest quarter each)."""
    market, medians = stats.get("market") or {}, stats.get("market_medians") or {}
    if not market:
        return '<p class="muted">The SEC frames (every large company\'s revenue) aren\'t saved yet.</p>'
    lines = []
    for key, name in (("growth", "grew revenue faster than"), ("op_margin", "had a higher operating margin than"),
                      ("net_margin", "had a higher net margin than")):
        placed = [(t, p["measures"][key], p["period"]) for t, p in market.items() if p["measures"].get(key)]
        if not placed:
            continue
        above = [x for x in placed if (med := medians.get(f"{x[2]}|{key}")) is not None and x[1]["value"] > med]
        latest = max(x[2] for x in placed)
        med = medians.get(f"{latest}|{key}")
        lines.append(f'<li><b class="bp-big">{len(above)}<small> of {len(placed)}</small></b>'
                     f'<span>watched companies {name} the middle large company'
                     + (f' ({fd.pct(med) if key == "growth" else f"{med:.1f}%"} in {e(latest)})' if med is not None else "") + "</span></li>")
    top = sorted(((t, p["measures"]["growth"]) for t, p in market.items() if p["measures"].get("growth")), key=lambda x: -x[1]["pct"])[:3]
    # "ahead of 100%" would only be true for the very top one, so round down: 99.6 says "more than 99%"
    rank = lambda m: (f'the highest of {m["of"]}' if m["pct"] >= 99.95 else
                      f'ahead of more than 99% of {m["of"]}' if m["pct"] >= 99 else f'ahead of {int(m["pct"])}% of {m["of"]}')
    tops = ", ".join(f'{e(t)} ({fd.pct(m["value"])} in {e(market[t]["period"])}, {rank(m)})' for t, m in top)
    missing = len(stats.get("market_missing") or {})
    who = "company isn't" if missing == 1 else "companies aren't"
    return (f'<ul class="bp-place">{"".join(lines)}</ul>'
            + (f'<p class="bp-note">Fastest revenue growth among them: {tops}.</p>' if tops else "")
            + (f'<p class="bp-note">{missing} watched {who} placed: the frames have no comparable quarterly revenue '
               f'for {"it" if missing == 1 else "them"} (the Coverage tab says why).</p>' if missing else ""))


def insiders(filings, sector_of):
    """Open-market insider buys and sales in the saved Form 4s, last 12 months."""
    since = date.today() - timedelta(days=365)
    buys, sold = {}, {}
    seen = set()
    for t in fd.insider_trades([f for f in filings if f["ticker"] in sector_of], {"P", "S"}):
        if t["date"] < since:
            continue
        if t["code"] == "P" and t["accession"] not in seen:
            seen.add(t["accession"])
            buys[t["ticker"]] = buys.get(t["ticker"], 0) + 1
        elif t["code"] == "S":
            sold[t["ticker"]] = sold.get(t["ticker"], 0) + t["value"]
    if not buys and not sold:
        return '<p class="muted">No open-market insider trades in the saved Form 4s for the last 12 months.</p>'
    total_sold, n_buys = sum(sold.values()), sum(buys.values())
    top = sorted(sold.items(), key=lambda kv: -kv[1])[:3]
    share = sum(v for _, v in top) / total_sold * 100 if total_sold else 0
    buy_cos = sorted(buys.items(), key=lambda kv: -kv[1])
    return f'''
      <ul class="bp-place">
        <li><b class="bp-big bp-buy">{n_buys}</b><span>Form 4s with open-market buys, at {len(buys)} {"company" if len(buys) == 1 else "companies"}
          {("(most: " + ", ".join(f"{e(t)} {n}" for t, n in buy_cos[:3]) + ")") if buy_cos else ""}</span></li>
        <li><b class="bp-big bp-sell">{fd.money(total_sold)}</b><span>of open-market insider sales, at {len(sold)} companies</span></li>
      </ul>
      {f'<p class="bp-note">{share:.0f}% of the sales by value were at three companies: {", ".join(f"{e(t)} {fd.money(v)}" for t, v in top)}.</p>' if top else ""}
      <p class="bp-note">{e(fd.INSIDER_NOTE)} Saved Form 4s here are fewer before that, so this is not a complete history.</p>'''


def kinds_coming_up(found, today=None):
    """Which kinds of finding are dated in the last 30 days, next to the 30 days before."""
    today = today or date.today()
    now, before = {}, {}
    for f in found:
        try:
            age = (today - date.fromisoformat(f["date"][:10])).days
        except ValueError:
            continue
        if 0 <= age < 30:
            now[f["rule"]] = now.get(f["rule"], 0) + 1
        elif 30 <= age < 60:
            before[f["rule"]] = before.get(f["rule"], 0) + 1
    rules = sorted(set(now) | set(before), key=lambda r: (-now.get(r, 0), -before.get(r, 0)))[:8]
    if not rules:
        return '<p class="muted">No findings dated in the last 60 days.</p>'
    hi = max(max(now.get(r, 0), before.get(r, 0)) for r in rules) or 1
    rows = "".join(
        f'<tr><th scope="row">{e(fd_rule(r))}</th>'
        f'<td><span class="bp-mini"><i style="--w:{now.get(r, 0) / hi * 100:.0f}%"></i></span>{now.get(r, 0)}</td>'
        f'<td class="bp-dim"><span class="bp-mini bp-was"><i style="--w:{before.get(r, 0) / hi * 100:.0f}%"></i></span>{before.get(r, 0)}</td></tr>'
        for r in rules)
    return (f'<table class="bp-kinds"><thead><tr><th>Kind of finding</th><th>Last 30 days</th><th>30 days before</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>'
            '<p class="bp-note">Counted by each finding\'s own date. A count can grow as later checks read older filings.</p>')


def page_data(found, stats, sector_of):
    """What the browser needs for the parts that depend on you (new since you last looked, your pinned companies):
    every finding's key and sentence, and a line per watched company. The same numbers as the rest of the page."""
    ranked = {p["ticker"]: p for p in ranked_companies(found, stats.get("convergence") or {})}
    finds = [{"k": f'{f["ticker"]}|{f["rule"]}|{f["date"][:10]}', "t": f["ticker"], "s": f["sector"], "str": f["strength"],
              "rule": fd_rule(f["rule"]), "date": nice(f["date"]), "text": f["text"], "link": f["link"]}
             for f in sorted(found, key=lambda f: (STRENGTHS.index(f["strength"]), f["date"][:10]), reverse=False)]
    cos = {}
    for t, s in sector_of.items():
        p = ranked.get(t)
        cos[t] = {"s": s, "high": p["high"] if p else 0, "medium": p["medium"] if p else 0, "low": p["low"] if p else 0,
                  "lined": p["lined_up"] if p else 0, "lead": p["lead"]["text"] if p else "",
                  "leadDate": nice(p["lead"]["date"]) if p else ""}
    # "</" can't appear inside a <script> block, so it's written as "<\/" (JSON reads it back the same)
    return json.dumps({"findings": finds, "companies": cos}).replace("</", "<\\/")


DAYS = 7   # how many check days "Recent checks" shows


def recent_checks(log_rows, sector_of, days=DAYS):
    """What each of the last few days' checks turned up, from the findings log (findings/log.py).
    Counts only what the log recorded that day: findings seen for the first time, and ones that changed strength.
    Ones logged because a rule was changed are counted apart, so they aren't mistaken for company news."""
    from findings import log as flog
    check_days = sorted({r["date"] for r in log_rows if r.get("type") == "check"}, reverse=True)[:days]
    if not check_days:
        return '<p class="muted">No checks logged yet. Each check adds a line here.</p>'
    checks_on = {d: sum(1 for r in log_rows if r.get("type") == "check" and r["date"] == d) for d in check_days}
    rows = ""
    for d in check_days:
        evs = [r for r in log_rows if r.get("type") == "finding" and r.get("first_seen") == d and r.get("ticker") in sector_of]
        new = [r for r in evs if r.get("why_logged") == flog.NEW]
        stronger = [r for r in evs if r.get("why_logged") == flog.STRENGTH_CHANGED]
        by_rule = sum(1 for r in evs if r.get("why_logged") == flog.RULE_CHANGED)
        n = {s: sum(1 for r in new if r["strength"] == s) for s in STRENGTHS}
        high = list(dict.fromkeys(r["ticker"] for r in new + stronger if r["strength"] == "high"))
        counts = (" ".join(f'<span class="bp-str {s}">{n[s]} {s}</span>' for s in STRENGTHS if n[s])
                  or '<span class="muted">none</span>')
        extra = []
        if stronger:
            extra.append(f"{len(stronger)} changed strength")
        if by_rule:
            extra.append(f"{by_rule} from a rule change")
        tks = "".join(f'<button class="bp-tk" data-deep data-t="{e(t)}">{e(t)}</button>' for t in high[:8])
        more = f'<span class="muted">+{len(high) - 8}</span>' if len(high) > 8 else ""
        rows += (f'<tr><th scope="row">{e(nice(d))}<small>{checks_on[d]} check{"s" if checks_on[d] != 1 else ""}</small></th>'
                 f'<td>{len(new)}</td><td>{counts}</td><td>{e(", ".join(extra)) or "—"}</td><td>{tks}{more}</td></tr>')
    return f'''<table class="bp-recent"><thead><tr><th scope="col">Day</th><th scope="col">New findings</th>
      <th scope="col">By strength</th><th scope="col">Also logged</th><th scope="col">High ones at</th></tr></thead>
      <tbody>{rows}</tbody></table>'''


def render(found, stats, filings, sector_of, sector_order, log_rows=None, energy_html="", headlines_html="", paper_html=""):
    """The whole Big picture section (a .blk is put around it by the page template).
    energy_html, headlines_html: the oil-and-gas and headline panels (dashboard/headlines_view.py), made by page.py."""
    n = {s: sum(1 for f in found if f["strength"] == s) for s in STRENGTHS}
    cos = len({f["ticker"] for f in found})
    lined = sum(1 for c in (stats.get("convergence") or {}).values() if c.get("independent", 0) >= 2)
    newest = max((f["date"] for f in found), default="")
    summary = (f'{len(found)} findings at {cos} of {len(sector_of)} watched companies: {n["high"]} high, {n["medium"]} medium, {n["low"]} low. '
               f'At {lined} {"company" if lined == 1 else "companies"}, two or more independent kinds of source lined up in the same 30 days.'
               + (f' Newest finding: {nice(newest)}.' if newest else ""))
    recent_html = "" if log_rows is None else f'''<section class="bp-part bp-p-recent" aria-labelledby="bpRecent">
      <div class="bp-h"><h3 id="bpRecent">Recent checks</h3><p>What each day's checks turned up for the first time, from the
        findings log. Findings that only appeared because a rule was changed are counted apart.</p></div>
      {recent_checks(log_rows, sector_of)}
    </section>'''
    return f'''
  <div class="sec-h" id="bigPicture"><h2>Big picture</h2><p>{e(summary)}</p></div>
  <script type="application/json" class="bp-data">{page_data(found, stats, sector_of)}</script>
  <div class="bp">
    <section class="bp-part bp-p-since bp-since" hidden aria-label="New since you last looked"></section>
    <section class="bp-part bp-look" aria-labelledby="bpLook">
      <div class="bp-h"><h3 id="bpLook">Where to look first</h3>
        <p>Ordered by how many independent kinds of source lined up, then high findings, then medium. This is where the
          crawler found the most, not a judgement of the company or its shares.</p></div>
      {look_first(found, stats)}
    </section>
    <section class="bp-part bp-p-pinned" aria-labelledby="bpPins">
      <div class="bp-h"><h3 id="bpPins">My pinned companies</h3><p>Star a company (☆) on the Companies tab to keep it here. Saved in this browser.</p></div>
      <div class="bp-pins"></div>
    </section>
    {recent_html}
    <section class="bp-part bp-p-newest" aria-labelledby="bpNew">
      <div class="bp-h"><h3 id="bpNew">Newest high findings</h3></div>
      {newest_high(found)}
    </section>
    <section class="bp-part bp-p-energy" aria-labelledby="bpEnergy">
      <div class="bp-h"><h3 id="bpEnergy">Oil and gas</h3><p>Prices and U.S. stocks from the EIA, as reported. Shown for
        context next to the Energy companies; nothing here says why a number moved.</p></div>
      {energy_html}
    </section>
    <section class="bp-part bp-p-headlines" aria-labelledby="bpHeads">
      <div class="bp-h"><h3 id="bpHeads">Headlines</h3><p>The newest stories the crawler saw: the Fed, oil and gas, the
        economy and the world.
        A headline next to a finding doesn't mean one caused the other.</p></div>
      {headlines_html}
    </section>
    {paper_html and f'''<section class="bp-part bp-p-paper" aria-labelledby="bpPaper">
      <div class="bp-h"><h3 id="bpPaper">Paper predictions</h3><p>Up, down or no clear signal for each company over the next
        1 and 5 trading days, from written rules, logged before the result is known and scored against two plain
        baselines. A research record on this page only.</p></div>
      {paper_html}
    </section>'''}
    <section class="bp-part bp-market" aria-labelledby="bpMarket">
      <div class="bp-h"><h3 id="bpMarket">Across the market</h3>
        <p>What the saved filings add up to across all {len(sector_of)} watched companies. Numbers as reported to the SEC;
          they describe the past quarter or year.</p></div>
      <div class="bp-grid">
        <div class="bp-panel bp-p-growth"><h4>Revenue growth by sector</h4><p class="bp-sub">The middle company in each sector, latest quarter vs a year earlier.</p>
          {sector_growth(stats, sector_order)}</div>
        <div class="bp-panel bp-p-place"><h4>Next to every large company</h4><p class="bp-sub">From the SEC's frames: every company with over $1B in quarterly revenue.</p>
          {market_place(stats)}</div>
        <div class="bp-panel bp-p-insiders"><h4>Insider buying and selling</h4><p class="bp-sub">Open-market trades only, last 12 months.</p>
          {insiders(filings, sector_of)}</div>
        <div class="bp-panel bp-p-kinds"><h4>Kinds of finding coming up</h4><p class="bp-sub">Which rules found the most lately.</p>
          {kinds_coming_up(found)}</div>
      </div>
    </section>
    <p class="bp-foot">This tab puts together what the crawler found in public filings. It says what happened, not what will
      happen or what to do, and lining up in time doesn't mean one thing caused another.</p>
  </div>'''


CSS = r"""
  /* ---- Big picture ---- */
  .bp { display:grid; gap:34px; }
  .bp [hidden] { display:none !important; }   /* cards and rows set their own display, which would beat [hidden] */
  .bp-h { display:flex; flex-wrap:wrap; align-items:baseline; gap:4px 18px; margin-bottom:14px; }
  .bp-h h3 { margin:0; font-size:18px; letter-spacing:-.01em; }
  .bp-h p { margin:0; color:var(--dim); font-size:13.5px; max-width:68ch; }
  .bp-cos { display:grid; grid-template-columns:repeat(auto-fill, minmax(300px, 1fr)); gap:12px; }
  .bp-co { display:flex; flex-direction:column; gap:8px; background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:14px 16px 12px; }
  /* the first one gets the lit corner, the same amber frame as the logo and the open tab */
  .bp-lead { position:relative; border-color:var(--line2); background:linear-gradient(180deg, var(--card2), var(--card) 70%); }
  .bp-lead::before { content:""; position:absolute; left:10px; top:10px; width:6px; height:5px; border-radius:1px; background:var(--lit);
                     box-shadow:0 0 7px color-mix(in srgb, var(--lit) 70%, transparent); }
  .bp-co header { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
  .bp-t { background:none; border:0; padding:0 0 0 12px; color:var(--text); font:800 22px/1 var(--sans); letter-spacing:-.02em; cursor:pointer; }
  .bp-t:hover { text-decoration:underline; text-underline-offset:4px; text-decoration-thickness:2px; }
  .bp-sec { color:var(--faint); font-size:12.5px; }
  .bp-counts { margin-left:auto; display:flex; gap:4px; }
  .bp-n { font:600 11.5px/18px var(--sans); padding:0 7px; border-radius:999px; background:var(--line); color:var(--dim); font-variant-numeric:tabular-nums; }
  .bp-n.bp-high { background:color-mix(in srgb, var(--amber) 22%, transparent); color:var(--amber); }
  .bp-lined { margin:0; font-size:13px; color:var(--dim); }
  .bp-lined b { color:var(--text); font-weight:600; }
  .bp-say { margin:0; font-size:14.5px; line-height:1.45; }
  .bp-co footer { margin-top:auto; display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; padding-top:8px;
                  border-top:1px solid var(--line); color:var(--faint); font-size:12.5px; }
  .bp-co footer a, .bp-feed a { color:var(--dim); }
  .bp-more { color:var(--faint); font-size:13px; margin:10px 0 0; }
  .bp-feed { list-style:none; margin:0; padding:0; border:1px solid var(--line); border-radius:var(--r); overflow:hidden; }
  .bp-feed li { display:grid; grid-template-columns:96px 64px 1fr auto; gap:12px; align-items:baseline; padding:10px 14px; border-top:1px solid var(--line); font-size:14px; }
  .bp-feed li:first-child { border-top:0; }
  .bp-feed time { color:var(--faint); font-size:12.5px; font-variant-numeric:tabular-nums; }
  .bp-tk { background:none; border:0; padding:0; color:var(--text); font:700 14px var(--sans); cursor:pointer; text-align:left; }
  .bp-tk:hover { text-decoration:underline; }
  .bp-grid { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:12px; }
  .bp-panel { background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:16px 18px; }
  .bp-panel h4 { margin:0; font-size:15px; }
  .bp-sub { margin:3px 0 14px; color:var(--faint); font-size:12.5px; }
  .bp-growth { list-style:none; margin:0; padding:0; display:grid; gap:6px; }
  .bp-growth li { display:grid; grid-template-columns:140px 1fr 62px; gap:10px; align-items:center; font-size:13px; }
  .bp-gl { color:var(--dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .bp-growth b { text-align:right; font-variant-numeric:tabular-nums; font-weight:600; }
  /* zero in the middle: up bars grow right in teal, down bars grow left in orange */
  .bp-track { position:relative; height:12px; background:linear-gradient(90deg, transparent calc(50% - .5px), var(--line2) calc(50% - .5px), var(--line2) calc(50% + .5px), transparent calc(50% + .5px)); }
  .bp-track i { position:absolute; top:1px; bottom:1px; width:var(--w); border-radius:3px; }
  .bp-track .bp-up { left:50%; background:var(--accent); }
  .bp-track .bp-down { right:50%; background:var(--red); }
  .bp-place { list-style:none; margin:0; padding:0; display:grid; gap:12px; }
  .bp-place li { display:grid; grid-template-columns:96px 1fr; gap:12px; align-items:baseline; font-size:13.5px; color:var(--dim); }
  .bp-big { font:700 26px/1 var(--sans); color:var(--text); letter-spacing:-.02em; font-variant-numeric:tabular-nums; }
  .bp-big small { font-size:13px; font-weight:600; color:var(--faint); letter-spacing:0; }
  .bp-big.bp-buy { color:var(--accent); } .bp-big.bp-sell { color:var(--red); }
  .bp-note { margin:12px 0 0; color:var(--faint); font-size:12.5px; line-height:1.5; }
  .bp-kinds { width:100%; border-collapse:collapse; font-size:13px; }
  .bp-kinds th { text-align:left; font-weight:600; color:var(--faint); font-size:12px; padding:0 8px 6px 0; }
  .bp-kinds tbody th { color:var(--dim); font-weight:500; font-size:13px; padding:5px 8px 5px 0; }
  .bp-kinds td { padding:5px 8px 5px 0; font-variant-numeric:tabular-nums; white-space:nowrap; }
  .bp-mini { display:inline-block; vertical-align:middle; width:64px; height:8px; margin-right:7px; background:var(--line); border-radius:2px; overflow:hidden; }
  .bp-mini i { display:block; height:100%; width:var(--w); background:var(--amber); }
  .bp-mini.bp-was i { background:var(--faint); }
  .bp-dim { color:var(--faint); }
  .bp-foot { margin:0; padding:14px 16px; border:1px dashed var(--line2); border-radius:var(--r-sm); color:var(--faint); font-size:12.5px; max-width:none; }
  /* new since you last looked: a lit strip, the one place on the tab that asks for attention */
  .bp-recent { width:100%; border-collapse:collapse; font-size:13.5px; }
  .bp-recent th, .bp-recent td { text-align:left; padding:7px 10px 7px 0; border-bottom:1px solid var(--line); vertical-align:baseline; }
  .bp-recent thead th { color:var(--faint); font-size:12px; font-weight:600; }
  .bp-recent tbody th { font-weight:600; white-space:nowrap; } .bp-recent tbody th small { display:block; color:var(--faint); font-weight:400; font-size:11.5px; }
  .bp-recent td:nth-child(2) { font-variant-numeric:tabular-nums; font-weight:700; }
  .bp-recent .bp-str { margin-right:8px; font-size:12px; font-weight:600; color:var(--dim); } .bp-recent .bp-str.high { color:var(--amber); }
  .bp-recent .bp-tk { margin:0 4px 2px 0; }
  @media (max-width:760px) { .bp-recent thead th:nth-child(4), .bp-recent td:nth-child(4) { display:none; } }
  .bp-since { position:relative; border:1px solid color-mix(in srgb, var(--lit) 45%, var(--line)); border-radius:var(--r);
              background:linear-gradient(90deg, color-mix(in srgb, var(--lit) 9%, var(--card)), var(--card) 60%); padding:14px 16px; }
  .bp-since-h { display:flex; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:8px; }
  .bp-since-h h3 { margin:0; font-size:16px; }
  .bp-since-h span { color:var(--dim); font-size:13px; }
  .bp-since-h button { margin-left:auto; background:var(--text); color:var(--bg); border:0; border-radius:7px; padding:6px 12px;
                       font:700 12.5px var(--sans); cursor:pointer; }
  .bp-since ul { list-style:none; margin:0; padding:0; display:grid; gap:4px; }
  .bp-since li { display:grid; grid-template-columns:64px 72px 1fr; gap:10px; align-items:baseline; font-size:13.5px; }
  .bp-since .bp-str { font-size:11.5px; font-weight:600; color:var(--faint); }
  .bp-since .bp-str.high { color:var(--amber); }
  .bp-since .bp-rest { color:var(--faint); font-size:12.5px; margin-top:6px; }
  .bp-since-none { margin:0; color:var(--faint); font-size:13px; }
  .bp-since.quiet { border-color:var(--line); background:transparent; padding:10px 16px; }
  .bp-pins { display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:8px; }
  .bp-pin { background:var(--card); border:1px solid var(--line); border-radius:var(--r-sm); padding:10px 12px; display:grid; gap:5px; }
  .bp-pin header { display:flex; align-items:center; gap:8px; }
  .bp-pin p { margin:0; font-size:13px; color:var(--dim); line-height:1.4; display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }
  .bp-pin small { color:var(--faint); font-size:12px; }
  .bp-pins-none { color:var(--faint); font-size:13px; margin:0; }
  @media (max-width:760px) {
    .bp-since li { grid-template-columns:56px 1fr; } .bp-since li span:last-child { grid-column:1 / -1; }
    .bp-feed li { grid-template-columns:1fr auto; } .bp-feed time { grid-column:1 / -1; }
    .bp-growth li { grid-template-columns:110px 1fr 56px; }
    .bp-grid { grid-template-columns:1fr; }
  }
  @media (max-width:1000px) { .bp-grid { grid-template-columns:1fr; } }
  .bp-empty { color:var(--faint); font-size:13px; }
"""


JS = r"""
  // ---- Big picture: the parts that depend on you (new since you last looked, your pinned companies) ----
  const BP = (() => { try { return JSON.parse(document.querySelector(".bp-data").textContent); } catch (e) { return null; } })();
  const escHtml = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  // what you've seen: the findings' keys when you last pressed "Mark as seen" (kept in this browser only)
  const SEEN_KEY = "crawler.seen";
  function drawSince() {
    const box = document.querySelector(".bp-since"); if (!box || !BP) return;
    let seen = null;
    try { seen = JSON.parse(localStorage.getItem(SEEN_KEY) || "null"); } catch (e) {}
    if (!seen) {   // first visit: everything counts as seen, so the strip starts empty instead of listing all of them
      seen = { at: new Date().toISOString(), keys: BP.findings.map(f => f.k) };
      try { localStorage.setItem(SEEN_KEY, JSON.stringify(seen)); } catch (e) {}
    }
    const known = new Set(seen.keys), fresh = BP.findings.filter(f => !known.has(f.k));
    window.bpNewCount = fresh.length;
    const when = new Date(seen.at).toLocaleDateString([], { month: "short", day: "numeric" });
    box.hidden = false;
    box.classList.toggle("quiet", !fresh.length);   // only lit when there is something new
    if (!fresh.length) {
      box.innerHTML = `<p class="bp-since-none">Nothing new since you last looked (${escHtml(when)}).</p>`;
    } else {
      const rows = fresh.slice(0, 8).map(f => `<li data-s="${escHtml(f.s)}" data-t="${escHtml(f.t)}"><span class="bp-str ${f.str}">${f.str}</span>
        <button class="bp-tk" data-deep data-t="${escHtml(f.t)}">${escHtml(f.t)}</button><span>${escHtml(f.text)}</span></li>`).join("");
      box.innerHTML = `<div class="bp-since-h"><h3>${fresh.length} new since you last looked</h3><span>Marked seen ${escHtml(when)}</span>
        <button type="button" class="bp-seen">Mark as seen</button></div><ul>${rows}</ul>`
        + (fresh.length > 8 ? `<p class="bp-rest">and ${fresh.length - 8} more on the Findings tab.</p>` : "");
      box.querySelector(".bp-seen").onclick = () => {
        try { localStorage.setItem(SEEN_KEY, JSON.stringify({ at: new Date().toISOString(), keys: BP.findings.map(f => f.k) })); } catch (e) {}
        drawSince(); tabCounts();
      };
    }
  }
  function drawPinnedBP() {
    const box = document.querySelector(".bp-pins"); if (!box || !BP) return;
    const pins = [...PINS].filter(t => BP.companies[t]);
    if (!pins.length) { box.innerHTML = '<p class="bp-pins-none">No pinned companies yet.</p>'; return; }
    box.innerHTML = pins.map(t => {
      const c = BP.companies[t];
      const counts = ["high", "medium", "low"].filter(s => c[s]).map(s => `<span class="bp-n bp-${s}">${c[s]} ${s}</span>`).join("");
      return `<article class="bp-pin"><header><button class="bp-tk" data-deep data-t="${escHtml(t)}">${escHtml(t)}</button>
        <span class="bp-sec">${escHtml(c.s)}</span><span class="bp-counts">${counts}</span></header>`
        + (c.lead ? `<p>${escHtml(c.lead)}</p><small>${escHtml(c.leadDate)}${c.lined >= 2 ? ` · ${c.lined} kinds of source lined up` : ""}</small>`
                  : '<p>No findings for this company right now.</p>') + "</article>";
    }).join("");
  }
  const _drawPinsBP = drawPins;
  drawPins = function () { _drawPinsBP(); drawPinnedBP(); };
  drawSince(); drawPinnedBP();
"""
