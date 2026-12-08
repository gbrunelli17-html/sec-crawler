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
    rank = lambda m: f'the highest of {m["of"]}' if m["pct"] >= 99.95 else f'ahead of {m["pct"]:.0f}% of {m["of"]}'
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


def render(found, stats, filings, sector_of, sector_order):
    """The whole Big picture section (a .blk is put around it by the page template)."""
    n = {s: sum(1 for f in found if f["strength"] == s) for s in STRENGTHS}
    cos = len({f["ticker"] for f in found})
    lined = sum(1 for c in (stats.get("convergence") or {}).values() if c.get("independent", 0) >= 2)
    newest = max((f["date"] for f in found), default="")
    summary = (f'{len(found)} findings at {cos} of {len(sector_of)} watched companies: {n["high"]} high, {n["medium"]} medium, {n["low"]} low. '
               f'At {lined} {"company" if lined == 1 else "companies"}, two or more independent kinds of source lined up in the same 30 days.'
               + (f' Newest finding: {nice(newest)}.' if newest else ""))
    return f'''
  <div class="sec-h" id="bigPicture"><h2>Big picture</h2><p>{e(summary)}</p></div>
  <div class="bp">
    <section class="bp-part bp-look" aria-labelledby="bpLook">
      <div class="bp-h"><h3 id="bpLook">Where to look first</h3>
        <p>Ordered by how many independent kinds of source lined up, then high findings, then medium. This is where the
          crawler found the most, not a judgement of the company or its shares.</p></div>
      {look_first(found, stats)}
    </section>
    <section class="bp-part" aria-labelledby="bpNew">
      <div class="bp-h"><h3 id="bpNew">Newest high findings</h3></div>
      {newest_high(found)}
    </section>
    <section class="bp-part bp-market" aria-labelledby="bpMarket">
      <div class="bp-h"><h3 id="bpMarket">Across the market</h3>
        <p>What the saved filings add up to across all {len(sector_of)} watched companies. Numbers as reported to the SEC;
          they describe the past quarter or year.</p></div>
      <div class="bp-grid">
        <div class="bp-panel"><h4>Revenue growth by sector</h4><p class="bp-sub">The middle company in each sector, latest quarter vs a year earlier.</p>
          {sector_growth(stats, sector_order)}</div>
        <div class="bp-panel"><h4>Next to every large company</h4><p class="bp-sub">From the SEC's frames: every company with over $1B in quarterly revenue.</p>
          {market_place(stats)}</div>
        <div class="bp-panel"><h4>Insider buying and selling</h4><p class="bp-sub">Open-market trades only, last 12 months.</p>
          {insiders(filings, sector_of)}</div>
        <div class="bp-panel"><h4>Kinds of finding coming up</h4><p class="bp-sub">Which rules found the most lately.</p>
          {kinds_coming_up(found)}</div>
      </div>
    </section>
    <p class="bp-foot">This tab puts together what the crawler found in public filings. It says what happened, not what will
      happen or what to do, and lining up in time doesn't mean one thing caused another.</p>
  </div>'''


CSS = r"""
  /* ---- Big picture ---- */
  .bp { display:grid; gap:34px; }
  .bp-h { display:flex; flex-wrap:wrap; align-items:baseline; gap:4px 18px; margin-bottom:14px; }
  .bp-h h3 { margin:0; font-size:18px; letter-spacing:-.01em; }
  .bp-h p { margin:0; color:var(--dim); font-size:13.5px; max-width:68ch; }
  .bp-cos { display:grid; grid-template-columns:repeat(auto-fill, minmax(300px, 1fr)); gap:12px; }
  .bp-co { display:flex; flex-direction:column; gap:8px; background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:14px 16px 12px; }
  /* the first one gets the lit corner, the same amber frame as the logo and the open tab */
  .bp-lead { position:relative; border-color:var(--line2); background:linear-gradient(180deg, var(--card2), var(--card) 70%); }
  .bp-lead::before { content:""; position:absolute; left:10px; top:10px; width:6px; height:5px; border-radius:1px; background:var(--amber);
                     box-shadow:0 0 7px color-mix(in srgb, var(--amber) 70%, transparent); }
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
  @media (max-width:760px) {
    .bp-feed li { grid-template-columns:1fr auto; } .bp-feed time { grid-column:1 / -1; }
    .bp-growth li { grid-template-columns:110px 1fr 56px; }
    .bp-grid { grid-template-columns:1fr; }
  }
  @media (max-width:1000px) { .bp-grid { grid-template-columns:1fr; } }
  .bp-empty { color:var(--faint); font-size:13px; }
"""
