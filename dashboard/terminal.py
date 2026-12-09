"""
The "Pixel terminal" layout (Settings > Layout), next to Tabs and One long page.

It isn't a second copy of the Workspace: it's the Workspace (dashboard/workspace.py) laid out as a trading terminal,
four panes on one screen:
  left    the watchlist (ticker, sector, how many findings, the strongest one as a dot; sortable; the page's
          sector filter applies)
  centre  the chart and the company's panels
  right   the company's findings, each with its numbers and source link
  bottom  a dock with the insider tape and the run log

The side panes and the dock can be dragged wider or narrower and folded away; the sizes are saved with the other
settings (in this browser only). Nothing here reads new data: the dock *moves* the tape and the run log in while the
terminal is showing and puts them back when it isn't, so each still has one home and one copy.

Every CSS rule below starts with html[data-layout=terminal] (or html:not([data-layout=terminal]) to hide the dock in
the other layouts), so Tabs and One long page can't change. tests/test_terminal.py checks that.
The JavaScript runs inside the settings script (it uses S, saveSettings and $$ from dashboard/settings.py).
"""


import base64
import json
from datetime import date, timedelta
from pathlib import Path

VENDOR = Path(__file__).parent / "vendor"
# the finding strengths the rules already set (findings/rules.py), named like loot: nothing new is scored
RARITY = {"low": "Common", "medium": "Rare", "high": "Legendary"}
# the sources the coverage meter counts for each company (all public: SEC filings and GDELT news counts)
COVERAGE = (("Quarterly numbers", None), ("Quarterly and yearly reports", ("10-Q", "10-K")), ("Event reports", ("8-K",)),
            ("Insider trades", ("4",)), ("Planned sales", ("144",)), ("5%+ owners", ("13G", "13D")), ("News counts", None))


def font_css():
    """Silkscreen, the pixel font for the terminal's labels: (c) 2001 The Silkscreen Project Authors, SIL Open Font
    License 1.1 (dashboard/vendor/Silkscreen-OFL.txt). Inlined, so the page works offline and asks nobody for it."""
    try:
        b64 = base64.b64encode((VENDOR / "Silkscreen-Regular.ttf").read_bytes()).decode()
    except OSError as ex:   # the labels then use the normal font; nothing else changes
        print(f"Couldn't read the pixel font: {ex}")
        return ""
    return ("<style>/* Silkscreen (c) 2001 The Silkscreen Project Authors, SIL Open Font License 1.1: dashboard/vendor/Silkscreen-OFL.txt */\n"
            f"@font-face {{ font-family:'Silkscreen'; src:url(data:font/ttf;base64,{b64}) format('truetype'); font-display:swap; }}</style>\n")


def pick_drop(found, log_rows, rarity):
    """The "legendary drop": among the high findings first logged on the latest check day (findings/log.py), the one
    whose rule flags the fewest companies (the share mark_common_rules works out), then the newest. None if that day
    brought no new high finding. Uses only numbers the crawler already has."""
    from findings import log as flog
    checks = [r["date"] for r in log_rows or [] if r.get("type") == "check" and r.get("date")]
    if not checks:
        return None
    day = max(checks)
    fresh = {r.get("id") for r in log_rows if r.get("type") == "finding" and r.get("first_seen") == day
             and r.get("why_logged") in (flog.NEW, flog.STRENGTH_CHANGED)}
    cands = [f for f in found if f["strength"] == "high" and flog.stable_id(f) in fresh]
    if not cands:
        return None
    share = lambda f: (rarity or {}).get(f["rule"], {})
    cands.sort(key=lambda f: str(f["date"]), reverse=True)              # newest first...
    cands.sort(key=lambda f: share(f).get("pct", 100.0))                # ...then the rarest rule first (the sort keeps that order)
    f = cands[0]
    return {"t": f["ticker"], "rule": f["rule"], "link": f["link"], "d": str(f["date"])[:10], "day": day,
            "companies": share(f).get("companies"), "out_of": share(f).get("out_of"), "pct": share(f).get("pct")}


def last_check(log_rows):
    """What the last check added to the findings log (findings/log.py writes one "check" line, then a line per new or
    changed finding): counts by strength and the findings themselves, strongest first. Findings that only appear
    because a rule changed aren't company news, so they're left out. None if no check was ever logged."""
    from findings import log as flog
    from dashboard.workspace import KIND, TITLES
    rows = list(log_rows or [])
    starts = [i for i, r in enumerate(rows) if r.get("type") == "check"]
    if not starts:
        return None
    after = [r for r in rows[starts[-1] + 1:] if r.get("type") == "finding" and r.get("why_logged") in (flog.NEW, flog.STRENGTH_CHANGED)]
    order = ("high", "medium", "low")
    after.sort(key=lambda r: order.index(r.get("strength", "low")) if r.get("strength") in order else 3)
    return {"date": rows[starts[-1]].get("date"), "counts": {s: sum(1 for r in after if r.get("strength") == s) for s in order},
            "items": [{"t": r.get("ticker"), "rule": r.get("rule"), "title": TITLES.get(r.get("rule"), r.get("rule")), "k": KIND.get(r.get("rule"), "F"),
                       "s": r.get("strength"), "text": str(r.get("sentence", ""))[:220], "why": r.get("why_logged")} for r in after[:8]]}


# the live crawl's spider as a 15x11 pixel sprite, two frames so it walks (l = leg, b = body, e = eye)
SPIDER_FRAMES = (
    ["..l.........l..", "...l.......l...", "l...l.bbb.l...l", ".l...bbbbb...l.", "..l.bbbbbbb.l..", "lllbbebbbebblll",
     "..l.bbbbbbb.l..", ".l...bbbbb...l.", "l...l.bbb.l...l", "...l.......l...", "..l.........l.."],
    [".l...........l.", "..l.........l..", "...ll.bbb.ll...", "l....bbbbb....l", ".ll.bbbbbbb.ll.", "...bbebbbebb...",
     ".ll.bbbbbbb.ll.", "l....bbbbb....l", "...ll.bbb.ll...", "..l.........l..", ".l...........l."],
)

# how far along a check is, worked out from its own log lines (sec_crawler.check prints "[k/61] TICKER" while it reads
# each company, then one line per later step). An estimate, and the screen says so.
PROGRESS_JS = r"""
  function tmProgress(lines) {
    const text = (lines || []).join("\n");
    const later = [[/Check summary/, 1, "Done"], [/^Notes:/m, .97, "Writing notes"], [/^Findings:/m, .93, "Findings worked out"],
                   [/Findings log/, .9, "Logging findings"], [/Big funds/, .86, "Big funds (13F)"], [/All large companies/, .82, "All large companies"],
                   [/Short (volume|interest)/, .78, "Short data"], [/Checking news|^\s*news:/m, .7, "News counts"], [/^Headlines/m, .64, "Headlines"]];
    for (const [re, p, step] of later) if (re.test(text)) return { p, step };
    const m = [...text.matchAll(/\[(\d+)\/(\d+)\]\s*([A-Z][A-Z.\-]*)?/g)].pop();
    if (m) return { p: .05 + .55 * (+m[1] / +m[2]), step: `Reading filings: ${m[1]} of ${m[2]}${m[3] ? " · " + m[3] : ""}` };
    return { p: .03, step: "Starting" };
  }
"""


def _coverage(t, c, mine, news):
    forms = {f["form"] for f in mine}
    out = []
    for name, wanted in COVERAGE:
        if name == "Quarterly numbers":
            ok = bool((c.get("history") or {}).get("series"))
        elif name == "News counts":
            ok = isinstance((news or {}).get(t), dict) and news[t].get("status") == "ok"
        else:
            ok = bool(forms & set(wanted))
        out.append([name, ok])
    return out

MEASURES = ("Revenue", "Net income", "Operating margin", "Free cash flow")
MARKER_YEARS = 3   # markers kept per company: the chart's longest timeframe with data (fundamentals go back 12 quarters)


def _fundamentals(c, sector):
    """One company's quarterly numbers on one date axis: revenue, net income, operating margin (%), free cash flow
    (operating cash flow minus capital spending). A quarter missing a number gets None, never a guess. Banks get no
    free cash flow: their operating cash flow includes lending and trading (findings/accounting.py, NO_CASH_CHECK)."""
    from findings import accounting as fa
    ser = (c.get("history") or {}).get("series") or {}
    if not ser.get("Revenue") and not ser.get("Net income"):
        return None
    by = lambda name: {d: v for d, v, *_ in ser.get(name, [])}
    # quarters worked out from year-to-date totals (xbrl_series marks them: 4th quarters, and many cash flow quarters)
    flag = lambda *names: sorted({r[0] for n in names for r in ser.get(n, []) if len(r) > 2 and r[2]})
    worked = {"Revenue": flag("Revenue"), "Net income": flag("Net income"), "Operating margin": flag("Revenue", "Operating income"),
              "Free cash flow": flag("Operating cash flow", "Capital spending")}
    cols = {"Revenue": by("Revenue"), "Net income": by("Net income"),
            "Operating margin": {d: v for d, v, *_ in fa.margin_series(ser.get("Revenue", []), ser.get("Operating income", []))}}
    if sector not in fa.NO_CASH_CHECK:
        ocf, capex = by("Operating cash flow"), by("Capital spending")
        cols["Free cash flow"] = {d: ocf[d] - capex[d] for d in ocf if d in capex}
    days = sorted(set().union(*cols.values()))
    out = {"d": days, "w": {k: v for k, v in worked.items() if v}}
    for name, col in cols.items():
        out[name] = [round(col[d], 4) if d in col and col[d] is not None else None for d in days]
    return out


def _markers(t, filings, since):
    """What the chart marks on its time axis for one company, from saved filings only: open-market insider buys and
    sales (Form 4), planned sales (Form 144), and 13G/13D ownership filings with the owner's previous share."""
    from dashboard import view
    from findings import rules as fd
    out = []
    for r in view.insider_events(filings, t, n=10 ** 6):
        if r["date"] < since:
            continue
        plan = "; the Form 4 marks it as a pre-planned 10b5-1 trade" if r["plan"] else ""
        who = f"{r['owner']} ({r['role']})" if r["role"] else r["owner"]
        out.append({"d": r["date"], "k": "buy" if r["kind"] == "Buy" else "sale", "link": r["link"],
                    "label": f"Insider {r['kind'].lower()}: {who}, {r['shares']:,.0f} shares, {fd.money(r['value'])}{plan}"})
    for f in filings:
        if f["ticker"] != t or f["form"] != "144":
            continue
        pl = f.get("planned") or {}
        d = str(pl.get("approx_date") or f["date"])[:10]
        if d < since:
            continue
        if pl.get("shares"):
            who = f"{pl.get('seller', 'a holder')}" + (f" ({pl['relationship']})" if pl.get("relationship") else "")
            label = f"Form 144: {who} filed notice of a planned sale of {pl['shares']:,.0f} shares" + (f", about {fd.money(pl['value'])}" if pl.get("value") else "")
        else:
            label = "Form 144: notice of a planned sale (details not read)"
        out.append({"d": d, "k": "144", "link": f["link"], "label": label})
    last = {}
    for r in fd.stake_filings([f for f in filings if f["ticker"] == t]):
        prev = last.get(r["key"])
        last[r["key"]] = r
        d = r["day"].isoformat()
        if d < since:
            continue
        was = f", was {prev['owner']['pct']:g}% in its previous filing" if prev else ", its first filing saved"
        out.append({"d": d, "k": "own", "link": r["f"]["link"],
                    "label": f"{r['f']['form']}: {fd.plain_name(r['owner']['name'])} reports {r['owner']['pct']:g}%{was}"})
    return sorted(out, key=lambda m: m["d"])


def payload(companies, filings, sector_of, insider_filings=None, today=None, found=None, log_rows=None, rarity=None, news=None, public=False):
    """The chart pane's own data: fundamentals ("fx") and markers ("mk") per company. SEC filings only, so it is the
    same on the public copy; prices stay in the Workspace's block, private page only. insider_filings: the saved
    Form 4s plus the SEC insider data sets (sources/insider_history.with_history), for older trades.
    Also: each company's coverage meter ("cov"), the kinds the convergence rule counts ("kinds_of"), and the latest
    check's "drop" (log_rows is None on the public copy: the findings log is never published, so it has no drop)."""
    from findings.convergence import KINDS
    since = ((today or date.today()) - timedelta(days=366 * MARKER_YEARS)).isoformat()
    ins = insider_filings if insider_filings is not None else filings
    fx, mk = {}, {}
    for t, c in companies.items():
        f = _fundamentals(c, sector_of.get(t, "Other"))
        if f:
            fx[t] = f
        m = _markers(t, [x for x in ins if x["ticker"] == t and x["form"] == "4"] + [x for x in filings if x["ticker"] == t and x["form"] != "4"], since)
        if m:
            mk[t] = m
    cov = {t: _coverage(t, c, [x for x in filings if x["ticker"] == t], news) for t, c in companies.items()}
    kinds_of = [k for k in KINDS if not (public and k == "Short selling")]   # FINRA isn't on the public copy
    drop = pick_drop(found or [], log_rows, rarity) if log_rows is not None else None
    return {"fx": fx, "mk": mk, "measures": list(MEASURES), "cov": cov, "kinds_of": kinds_of, "rarity": RARITY, "drop": drop,
            "last_check": last_check(log_rows) if log_rows is not None else None}


CHART_HTML = """
  <div class="tm-chart" id="tmChart">
    <div class="tm-tools">
      <div class="ws-seg" id="tmView" role="group" aria-label="Chart"></div>
      <div class="ws-seg" id="tmRange" role="group" aria-label="Timeframe"><button type="button" data-r="1Y">1Y</button><button type="button" data-r="3Y">3Y</button><button type="button" data-r="All">All</button></div>
      <div class="ws-seg" id="tmMeasure" role="group" aria-label="Measure"></div>
      <div class="tm-over" id="tmOver" role="group" aria-label="Overlays"></div>
    </div>
    <div class="tm-read" id="tmRead" aria-live="off"></div>
    <div class="tm-plot" id="tmPlot"></div>
    <div class="tm-lane" id="tmLane"></div>
    <div class="tm-subs" id="tmSubs"></div>
    <p class="tm-legend" aria-hidden="true"><span class="tm-mk tm-k-buy">▲</span> insider buy <span class="tm-mk tm-k-sale">▼</span> insider sale
      <span class="tm-mk tm-k-f144">◆</span> Form 144 <span class="tm-mk tm-k-own">■</span> 13G / 13D <span class="tm-mk tm-k-fd">●</span> finding
      <span class="tm-mk tm-k-fd hi">●</span> high finding</p>
    <p class="ws-note" id="tmNote"></p>
    <p class="ws-sr" id="tmSum" aria-live="polite"></p>
  </div>"""


def render(public=False, data=None):
    """The chart pane (moved into the Workspace's centre by the script) and the bottom dock, placed just after the
    Workspace, with the chart's data. The public copy can't run checks, so its dock has no run log."""
    blob = json.dumps(data or {"fx": {}, "mk": {}, "measures": list(MEASURES)}, separators=(",", ":")).replace("</", "<\\/")
    log_tab = '' if public else '<button type="button" role="tab" data-dock="log" aria-selected="false" tabindex="-1">Run log</button>'
    log_pane = '' if public else (
        '<div class="tm-pane" id="tmLog" data-pane="log" role="tabpanel" hidden>'
        '<p class="tm-empty">The run log shows here while a check runs. Start one from Run (R); it needs the crawler\'s own server.</p></div>')
    return f'''
  <script type="application/json" id="tmData">{blob}</script>{CHART_HTML}
  <section class="tm-dock" id="tmDock" aria-label="Dock">
    <div class="tm-grip tm-grip-h" data-grip="h" role="separator" aria-orientation="horizontal" aria-label="Dock height: drag, or use the arrow keys" tabindex="0"></div>
    <div class="tm-dock-bar">
      <div class="tm-dock-tabs" role="tablist" aria-label="Dock">
        <button type="button" role="tab" data-dock="tape" aria-selected="true">Insider tape</button>{log_tab}
      </div>
      <button type="button" class="tm-x" id="tmDockX" aria-controls="tmDockBody" aria-expanded="true" title="Fold the dock (D)">Hide</button>
    </div>
    <div class="tm-dock-body" id="tmDockBody">
      <div class="tm-pane" id="tmTape" data-pane="tape" role="tabpanel"></div>{log_pane}
    </div>
  </section>'''


T = "html[data-layout=terminal]"
T_WS = T + "[data-tab=ws]"
NOT_T = "html:not([data-layout=terminal])"

CSS = (r"""
  /* ---- Pixel terminal layout (dashboard/terminal.py). Every rule starts with the layout, so nothing else moves ---- */
  NOT_T .tm-dock, NOT_T .tm-grip, NOT_T .tm-sort, NOT_T .ws-tm { display:none; }

  /* a terminal uses the whole window, whatever Page width says */
  T .wrap { max-width:none; }

  /* one section at a time, like the Tabs layout */
  T #blocks > .blk:not(.cur) { display:none; }
  T .fold { display:none; }
  T .panel-h { margin:10px 0 14px; padding-top:0; border-top:0; }
  T .panel-h h2 { font-size:19px; letter-spacing:-.01em; }
  T #blocks { min-height:60vh; }

  /* the Workspace tab fills the screen under the bar: header, the three panes, then the dock */
  T_WS .blk[data-blk=ws].cur { display:flex; flex-direction:column; height:calc(100vh - var(--tm-top, 170px)); min-height:520px; }
  T_WS .blk[data-blk=ws] .ws { flex:1 1 auto; min-height:0; display:flex; flex-direction:column; margin-top:6px; border-radius:0; }
  T_WS .blk[data-blk=ws] .ws .ws-grid { flex:1 1 auto; min-height:0; height:auto;
        grid-template-columns:var(--tm-l, 260px) 6px minmax(0, 1fr) 6px var(--tm-r, 340px); }
  T_WS .ws .ws-list { grid-column:1; max-height:none; position:static; height:100%; }
  T_WS .ws .ws-main { grid-column:3; overflow:auto; }
  T_WS .ws .ws-rail { grid-column:5; max-height:none; position:static; height:100%; border-left:0; }
  T_WS .ws .tm-grip-l { grid-column:2; } T_WS .ws .tm-grip-r { grid-column:4; }
  T_WS .ws.tm-l-off .ws-list, T_WS .ws.tm-r-off .ws-rail { display:none; }
  T_WS .ws.tm-l-off .ws-grid { --tm-l:0px; } T_WS .ws.tm-r-off .ws-grid { --tm-r:0px; }
  T_WS .ws .ws-chart { height:clamp(260px, 46vh, 520px); }

  /* the drag handles between panes, with a fold button in the middle */
  T .tm-grip { position:relative; background:var(--line); cursor:col-resize; touch-action:none; }
  T .tm-grip:hover, T .tm-grip:focus-visible, T .tm-grip.drag { background:var(--lit); outline:none; }
  T .tm-grip-h { height:6px; cursor:row-resize; }
  T .tm-fold { position:absolute; top:50%; left:50%; transform:translate(-50%, -50%); width:16px; height:34px; padding:0; border:1px solid var(--line2);
               background:var(--card); color:var(--dim); font:700 11px/1 var(--sans); cursor:pointer; z-index:2; }
  T .tm-fold:hover, T .tm-fold:focus-visible { color:var(--text); border-color:var(--text); }

  /* watchlist rows: strongest finding as a dot, ticker, sector, price change (private page), number of findings */
  T .ws-row { grid-template-columns:10px 50px minmax(0, 1fr) auto auto; gap:7px; padding:6px 10px; }
  T .ws-row .ws-last, T .ws-row .ws-n { display:none; }
  T .ws-row .ws-tm { display:inline; }
  T .ws-sec2 { color:var(--faint); font-size:11.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  T .ws-tot { min-width:18px; text-align:right; color:var(--dim); font-size:12px; }
  T .ws-dot { display:inline-block; width:8px; height:8px; border-radius:50%; border:1.5px solid var(--line2); align-self:center; }
  T .ws-dot.high { background:var(--amber, #f0b45a); border-color:var(--amber, #f0b45a); }
  T .ws-dot.medium { background:var(--dim); border-color:var(--dim); }
  T .ws-dot.low { border-color:var(--dim); }
  T .tm-sort { position:sticky; top:0; z-index:2; display:flex; gap:2px; padding:6px 8px; background:var(--card); border-bottom:1px solid var(--line); }
  T .tm-sort span { color:var(--faint); font-size:11.5px; margin-right:4px; align-self:center; }
  T .tm-sort button { background:none; border:1px solid transparent; color:var(--dim); font:600 11.5px var(--sans); padding:2px 7px; cursor:pointer; }
  T .tm-sort button[aria-pressed=true] { border-color:var(--line2); color:var(--text); background:var(--card2); }

  /* the dock */
  T .tm-dock { display:none; }
  T_WS .tm-dock { display:flex; flex-direction:column; flex:0 0 auto; height:var(--tm-h, 220px); border:1px solid var(--line); border-top:0; background:var(--card); }
  T_WS .tm-dock.off { height:auto; }
  T_WS .tm-dock.off .tm-dock-body, T_WS .tm-dock.off .tm-grip-h { display:none; }
  T .tm-dock-bar { display:flex; align-items:center; gap:8px; padding:0 8px; border-bottom:1px solid var(--line); }
  T .tm-dock-tabs { display:flex; gap:2px; }
  T .tm-dock-tabs button { background:none; border:0; border-bottom:2px solid transparent; color:var(--dim); padding:6px 10px; font:600 12.5px var(--sans); cursor:pointer; margin-bottom:-1px; }
  T .tm-dock-tabs button[aria-selected=true] { color:var(--text); border-bottom-color:var(--lit); }
  T .tm-x { margin-left:auto; background:none; border:1px solid var(--line2); color:var(--dim); padding:2px 9px; font:600 12px var(--sans); cursor:pointer; }
  T .tm-x:hover { color:var(--text); border-color:var(--text); }
  T .tm-dock-body { flex:1 1 auto; min-height:0; overflow:auto; }
  T .tm-pane { padding:6px 10px 10px; }
  T .tm-pane[hidden] { display:none; }
  T .tm-empty { color:var(--dim); font-size:13px; margin:8px 2px; }
  T #tmLog:has(.run-live:not([hidden])) .tm-empty { display:none; }
  T #tmLog .run-live { margin-top:0; }
  T #tmLog .run-log { max-height:none; }
  T #tmTape .fdisc { display:none; }

  @media (max-width:900px) {
    T_WS .blk[data-blk=ws] .ws .ws-grid { grid-template-columns:minmax(0, 1fr); grid-auto-rows:auto; }
    T_WS .ws .ws-list, T_WS .ws .ws-main, T_WS .ws .ws-rail { grid-column:1; height:auto; }
    T_WS .ws .ws-list { max-height:200px; }
    T .tm-grip-l, T .tm-grip-r { display:none; }
    T_WS .blk[data-blk=ws].cur { height:auto; }
  }
""".replace("NOT_T", NOT_T).replace("T_WS", T_WS).replace("T ", T + " "))

JS = r"""
  // ---- Pixel terminal layout (dashboard/terminal.py) ----
  (() => {
    const el = id => document.getElementById(id);
    const root = document.documentElement, dock = el("tmDock"), ws = document.querySelector(".blk[data-blk=ws] .ws");
    if (!dock || !ws) return;
    const wsBlk = ws.closest(".blk"), grid = ws.querySelector(".ws-grid"), list = el("wsList");
    const PANES = { l: 260, r: 340, h: 220, lOff: false, rOff: false };
    const P = () => Object.assign({}, PANES, S.termPanes || {});
    const savePanes = p => { S.termPanes = p; saveSettings(); };
    const on = () => root.dataset.layout === "terminal";
    const showing = () => on() && root.dataset.tab === "ws";

    // ---- sizes: the panes' widths and the dock's height live in CSS variables on the Workspace block ----
    function sizes() {
      const p = P();
      wsBlk.style.setProperty("--tm-l", p.l + "px"); wsBlk.style.setProperty("--tm-r", p.r + "px"); wsBlk.style.setProperty("--tm-h", p.h + "px");
      ws.classList.toggle("tm-l-off", !!p.lOff); ws.classList.toggle("tm-r-off", !!p.rOff);
      grips.forEach(g => { const side = g.dataset.grip, off = p[side + "Off"]; g.querySelector(".tm-fold").textContent = (side === "l") === !off ? "‹" : "›";
                           g.querySelector(".tm-fold").setAttribute("aria-label", (off ? "Show the " : "Hide the ") + (side === "l" ? "watchlist" : "findings")); });
      dock.classList.toggle("off", !S.termDock);
      el("tmDockX").textContent = S.termDock ? "Hide" : "Show";
      el("tmDockX").setAttribute("aria-expanded", S.termDock ? "true" : "false");
    }
    // how far down the page the Workspace starts, so it can fill the rest of the screen exactly
    function measure() {
      if (!showing()) return;
      const top = wsBlk.getBoundingClientRect().top + scrollY;
      root.style.setProperty("--tm-top", Math.max(80, Math.round(top + 8)) + "px");
    }

    // ---- the drag handles: one each side of the chart, one above the dock ----
    const grips = ["l", "r"].map(side => {
      const g = document.createElement("div");
      g.className = "tm-grip tm-grip-" + side; g.dataset.grip = side; g.tabIndex = 0;
      g.setAttribute("role", "separator"); g.setAttribute("aria-orientation", "vertical");
      g.setAttribute("aria-label", (side === "l" ? "Watchlist" : "Findings") + " width: drag, or use the arrow keys; Enter folds it");
      g.innerHTML = '<button type="button" class="tm-fold"></button>';
      return g;
    });
    list.after(grips[0]); ws.querySelector(".ws-rail").before(grips[1]);
    const LIMITS = { l: [170, 480], r: [240, 560], h: [90, 600] };
    const clamp = (k, v) => Math.max(LIMITS[k][0], Math.min(LIMITS[k][1], Math.round(v)));
    function fold(side) { const p = P(); p[side + "Off"] = !p[side + "Off"]; savePanes(p); sizes(); fire(); }
    function drag(g, k) {
      g.addEventListener("pointerdown", ev => {
        if (ev.target.closest(".tm-fold") || ev.button !== 0) return;
        ev.preventDefault(); g.setPointerCapture(ev.pointerId); g.classList.add("drag");
        const p = P(), x0 = ev.clientX, y0 = ev.clientY, start = p[k];
        const move = e => {
          const d = k === "h" ? y0 - e.clientY : k === "l" ? e.clientX - x0 : x0 - e.clientX;
          p[k] = clamp(k, start + d); if (k !== "h") p[k + "Off"] = false;
          S.termPanes = p; sizes();
        };
        const up = () => { g.classList.remove("drag"); g.removeEventListener("pointermove", move); savePanes(P()); fire(); };
        g.addEventListener("pointermove", move); g.addEventListener("pointerup", up, { once: true }); g.addEventListener("pointercancel", up, { once: true });
      });
      g.addEventListener("keydown", ev => {   // ← → (or ↑ ↓ for the dock) by 20 pixels; Enter folds the pane
        const grow = { l: ["ArrowRight", "ArrowLeft"], r: ["ArrowLeft", "ArrowRight"], h: ["ArrowUp", "ArrowDown"] }[k];
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); k === "h" ? toggleDock() : fold(k); return; }
        const i = grow.indexOf(ev.key); if (i < 0) return;
        ev.preventDefault(); const p = P(); p[k] = clamp(k, p[k] + (i === 0 ? 20 : -20)); savePanes(p); sizes(); fire();
      });
      g.addEventListener("dblclick", () => k === "h" ? toggleDock() : fold(k));
    }
    grips.forEach(g => { drag(g, g.dataset.grip); g.querySelector(".tm-fold").addEventListener("click", () => fold(g.dataset.grip)); });
    drag(dock.querySelector(".tm-grip-h"), "h");
    // the chart measures its box: tell it the box changed
    const fire = () => requestAnimationFrame(() => dispatchEvent(new Event("resize")));

    // ---- the watchlist: a sector and a dot on every row, and three ways to sort ----
    const sortBar = document.createElement("div");
    sortBar.className = "tm-sort"; sortBar.setAttribute("role", "group"); sortBar.setAttribute("aria-label", "Sort the watchlist");
    sortBar.innerHTML = '<span>Sort</span><button type="button" data-sort="rank" title="Strongest findings first">Strongest</button>'
                      + '<button type="button" data-sort="t">A–Z</button><button type="button" data-sort="n" title="Most findings first">Count</button>';
    list.prepend(sortBar);
    function sortRows() {
      const by = S.termSort || "rank", rows = [...list.querySelectorAll(".ws-row")];
      const key = { rank: r => [+r.dataset.i], t: r => [r.dataset.t], n: r => [-(+r.dataset.n || 0), +r.dataset.i] }[by] || (r => [+r.dataset.i]);
      rows.sort((a, b) => { const x = key(a), y = key(b); for (let i = 0; i < x.length; i++) { if (x[i] < y[i]) return -1; if (x[i] > y[i]) return 1; } return 0; });
      rows.forEach(r => list.appendChild(r));
      sortBar.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.sort === by ? "true" : "false"));
    }
    sortBar.addEventListener("click", ev => { const b = ev.target.closest("button"); if (!b) return; S.termSort = b.dataset.sort; saveSettings(); sortRows(); });
    function unsort() {   // back to the Workspace's own order when you leave the terminal
      [...list.querySelectorAll(".ws-row")].sort((a, b) => a.dataset.i - b.dataset.i).forEach(r => list.appendChild(r));
    }

    // ---- the dock: the insider tape and the run log, moved in while the terminal shows, put back after ----
    const tapeBlk = document.querySelector(".blk[data-blk=tape]");
    const tapeNodes = tapeBlk ? [...tapeBlk.children].filter(n => !n.classList.contains("sec-h")) : [];
    const runLive = el("runLive"), runPanel = el("runPanel"), runOff = el("runOff");
    let docked = false;
    function dockIn() {
      if (!docked) { tapeNodes.forEach(n => el("tmTape").appendChild(n)); docked = true; }
      if (runLive && el("tmLog") && runPanel && runPanel.hidden && runLive.parentNode !== el("tmLog")) el("tmLog").appendChild(runLive);
    }
    function dockOut() {
      if (docked) { tapeNodes.forEach(n => tapeBlk.appendChild(n)); docked = false; }
      if (runLive && runOff && runLive.parentNode !== runPanel) runOff.before(runLive);
    }
    function dockTab(k) {
      if (!dock.querySelector(`[data-dock="${k}"]`)) k = "tape";
      S.termDockTab = k;
      dock.querySelectorAll("[data-dock]").forEach(b => { const o = b.dataset.dock === k; b.setAttribute("aria-selected", o ? "true" : "false"); b.tabIndex = o ? 0 : -1; });
      dock.querySelectorAll("[data-pane]").forEach(p => p.hidden = p.dataset.pane !== k);
    }
    function toggleDock() { S.termDock = !S.termDock; saveSettings(); sizes(); fire(); }
    dock.querySelector(".tm-dock-tabs").addEventListener("click", ev => { const b = ev.target.closest("[data-dock]"); if (b) { dockTab(b.dataset.dock); saveSettings(); if (!S.termDock) toggleDock(); } });
    el("tmDockX").addEventListener("click", toggleDock);
    // the Run panel shows its own log while it's open; it comes back to the dock when the panel closes
    if (runPanel) new MutationObserver(() => {
      if (!showing() || !runLive) return;
      if (runPanel.hidden) dockIn(); else runOff.before(runLive);
    }).observe(runPanel, { attributes: true, attributeFilter: ["hidden"] });

    // ---- follow the layout and the open tab ----
    function sync() {
      if (showing()) { dockIn(); sortRows(); sizes(); measure(); fire(); }
      else { dockOut(); if (!on()) unsort(); }
    }
    new MutationObserver(sync).observe(root, { attributes: true, attributeFilter: ["data-layout", "data-tab"] });
    addEventListener("resize", () => { if (showing()) measure(); });
    dockTab(S.termDockTab); sizes(); sync();
  })();
"""

# the chart pane: price with quant overlays (private page) or quarterly numbers (both pages), one timeframe, and the
# filings marked in a lane under the chart. Reads #tmData (this file) and the Workspace's #wsData (window.wsD).
CHART_JS = r"""
  // ---- Pixel terminal: the chart pane (dashboard/terminal.py) ----
  (() => {
    const el = id => document.getElementById(id);
    const root = document.documentElement, box = el("tmChart"), dataEl = el("tmData");
    if (!box || !dataEl || !window.wsD) return;
    const T = JSON.parse(dataEl.textContent), D = window.wsD;
    document.querySelector(".ws .ws-tools").before(box);   // the centre pane, above the company's tabs
    if (typeof uPlot === "undefined") { el("tmPlot").innerHTML = '<p class="ws-none">The chart library didn\'t load.</p>'; return; }

    const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const cssVar = n => getComputedStyle(root).getPropertyValue(n).trim();
    const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const nice = d => { const [y, m, dd] = d.split("-"); return `${MONTHS[+m - 1]} ${+dd}, ${y}`; };
    const tsOf = d => Date.parse(d + "T00:00:00Z") / 1000;
    const dayOf = ts => new Date(ts * 1000).toISOString().slice(0, 10);
    const DAY = 86400, RANGE_DAYS = { "1Y": 366, "3Y": 1098 };
    const num = (v, d = 2) => v == null ? "–" : v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
    const big = v => {
      if (v == null) return "–";
      const a = Math.abs(v), s = v < 0 ? "−$" : "$";
      return s + (a >= 1e12 ? (a / 1e12).toFixed(1) + "T" : a >= 1e9 ? (a / 1e9).toFixed(1) + "B" : a >= 1e6 ? (a / 1e6).toFixed(1) + "M" : a >= 1e3 ? (a / 1e3).toFixed(0) + "K" : a.toFixed(0));
    };
    const pct = (v, d = 1) => v == null ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d) + "%";
    const showing = () => root.dataset.layout === "terminal" && root.dataset.tab === "ws";

    // ---- the quant overlays, worked out here from the saved closes (nothing is saved or fetched) ----
    const avg = (c, n) => c.map((_, i) => { if (i < n - 1) return null; let s = 0; for (let j = i - n + 1; j <= i; j++) { if (c[j] == null) return null; s += c[j]; } return s / n; });
    const rets = c => c.map((v, i) => i && v != null && c[i - 1] ? (v / c[i - 1] - 1) * 100 : null);
    const vol = (r, n = 20) => r.map((_, i) => {
      if (i < n) return null;
      const w = r.slice(i - n + 1, i + 1); if (w.some(x => x == null)) return null;
      const m = w.reduce((a, b) => a + b, 0) / n;
      return Math.sqrt(w.reduce((a, b) => a + (b - m) ** 2, 0) / (n - 1)) * Math.sqrt(252);
    });
    const drawdown = c => { let hi = -Infinity; return c.map(v => { if (v == null) return null; hi = Math.max(hi, v); return (v / hi - 1) * 100; }); };
    const OVER = [["ma50", "50-day avg"], ["ma200", "200-day avg"], ["ret", "Daily return"], ["vol", "Volatility"], ["dd", "Drawdown"]];
    const OVER_NOTE = {
      ma50: "50-day avg: the mean of the last 50 saved closes", ma200: "200-day avg: the mean of the last 200 saved closes",
      ret: "Daily return: the change from the previous saved close", vol: "Volatility: the standard deviation of the last 20 daily returns, times √252 (yearly terms)",
      dd: "Drawdown: how far the close is below the highest saved close before it" };

    // a split (marked on its first day) makes earlier prices look N times higher: for the chart, days before it are
    // divided by its factor, as in the Workspace; the saved prices never change
    function prices(t) {
      const p = D.px && D.px[t]; if (!p || p.d.length < 2) return null;
      const splits = Object.entries(p.split || {}).filter(([, f]) => f && f !== 1);
      const div = p.d.map(d => splits.reduce((m, [day, f]) => d < day ? m * f : m, 1));
      const c = p.c.map((v, i) => v == null ? null : v / div[i]), r = rets(c);
      return { d: p.d, x: p.d.map(tsOf), c, ma50: avg(c, 50), ma200: avg(c, 200), ret: r, vol: vol(r), dd: drawdown(c), splits };
    }

    let t = (el("wsTk").textContent || "").trim() || null, plots = [], dirty = true, tip = null, cur = null;
    const OVERS = () => Array.isArray(S.termOver) ? S.termOver : [];
    function views(t) {
      const v = [];
      if (D.px && prices(t)) v.push(["price", "Price"]);
      if (T.fx[t]) v.push(["fund", "Fundamentals"]);
      return v;
    }
    const measures = t => (T.measures || []).filter(m => T.fx[t] && (T.fx[t][m] || []).some(x => x != null));

    // ---- the buttons above the chart ----
    function tools() {
      const vs = views(t);
      if (!vs.some(([k]) => k === S.termView)) S.termView = vs.length ? vs[0][0] : null;
      el("tmView").innerHTML = vs.map(([k, n]) => `<button type="button" data-v="${k}" aria-pressed="${k === S.termView}">${n}</button>`).join("");
      el("tmView").hidden = vs.length < 2;
      const ms = measures(t);
      if (!ms.includes(S.termMeasure)) S.termMeasure = ms[0];
      el("tmMeasure").innerHTML = ms.map(m => `<button type="button" data-m="${esc(m)}" aria-pressed="${m === S.termMeasure}">${esc(m)}</button>`).join("");
      el("tmMeasure").hidden = S.termView !== "fund";
      el("tmOver").innerHTML = OVER.map(([k, n]) => `<button type="button" data-o="${k}" aria-pressed="${OVERS().includes(k)}">${n}</button>`).join("");
      el("tmOver").hidden = S.termView !== "price";
      el("tmRange").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.r === S.termRange));
    }
    el("tmView").addEventListener("click", ev => { const b = ev.target.closest("[data-v]"); if (b) { S.termView = b.dataset.v; saveSettings(); draw(); } });
    el("tmMeasure").addEventListener("click", ev => { const b = ev.target.closest("[data-m]"); if (b) { S.termMeasure = b.dataset.m; saveSettings(); draw(); } });
    el("tmOver").addEventListener("click", ev => {
      const b = ev.target.closest("[data-o]"); if (!b) return;
      const o = OVERS(); S.termOver = o.includes(b.dataset.o) ? o.filter(k => k !== b.dataset.o) : [...o, b.dataset.o]; saveSettings(); draw();
    });
    el("tmRange").addEventListener("click", ev => { const b = ev.target.closest("[data-r]"); if (b) { S.termRange = b.dataset.r; saveSettings(); tools(); setRange(); } });

    // ---- the timeframe: the last 1 or 3 years up to the newest point, or everything (prices and markers) ----
    let span = null;   // [first, last] of everything this chart can show
    function setRange() {
      if (!plots.length || !span) return;
      const days = RANGE_DAYS[S.termRange], max = span[1] + DAY * 3;
      const min = days ? max - days * DAY : span[0] - DAY * 3;
      plots[0].setScale("x", { min, max });
    }
    let syncing = false;
    const syncX = u => {   // the panes under the price share its timeframe and zoom
      lane(); summary();
      if (syncing) return; syncing = true;
      plots.forEach(p => p !== u && p.setScale("x", { min: u.scales.x.min, max: u.scales.x.max }));
      syncing = false;
    };

    // ---- the markers lane under the chart: insider trades, planned sales, ownership filings, findings ----
    const KIND = { buy: ["▲", "buy", 0, "insider buy"], sale: ["▼", "sale", 0, "insider sale"], "144": ["◆", "f144", 1, "Form 144"], own: ["■", "own", 1, "13G / 13D"] };
    let marks = [];
    function makeMarks() {
      const lane = el("tmLane"); if (!lane) return;
      const groups = {};
      (T.mk[t] || []).forEach(m => { const k = m.d + "|" + m.k; (groups[k] = groups[k] || { d: m.d, k: m.k, items: [] }).items.push({ text: m.label, link: m.link }); });
      (D.fd[t] || []).forEach(f => { const k = f.d + "|fd"; (groups[k] = groups[k] || { d: f.d, k: "fd", items: [] }).items.push({ text: `${f.s}: ${f.title}. ${f.text}`, link: f.link, hi: f.s === "high" }); });
      marks = Object.values(groups).map(g => {
        const [glyph, cls, row, name] = g.k === "fd" ? ["●", "fd", 2, "finding"] : KIND[g.k];
        const a = document.createElement("a");
        a.className = `tm-mk tm-k-${cls}` + (g.items.some(i => i.hi) ? " hi" : ""); a.tabIndex = -1;   // mouse only: the same things are in the findings and the dock
        a.href = g.items[0].link || "#"; a.target = "_blank"; a.rel = "noopener";
        a.dataset.ts = tsOf(g.d); a.style.top = (row * 15) + "px";
        a.textContent = glyph + (g.items.length > 1 ? g.items.length : "");
        a.setAttribute("aria-label", `${nice(g.d)}, ${name}: ${g.items.map(i => i.text).join("; ")}`);
        a.addEventListener("mouseenter", () => showTip(a, g, name)); a.addEventListener("mouseleave", hideTip);
        lane.appendChild(a);
        return a;
      });
    }
    function lane() {
      const u = plots[0], ln = el("tmLane"); if (!u || !ln) return;
      const dpr = devicePixelRatio, left = u.bbox.left / dpr, w = u.bbox.width / dpr, [a, b] = [u.scales.x.min, u.scales.x.max];
      ln.style.marginLeft = left + "px"; ln.style.width = w + "px";
      marks.forEach(m => { const ts = +m.dataset.ts, on = ts >= a && ts <= b; m.hidden = !on; if (on) m.style.left = (u.valToPos(ts, "x")) + "px"; });
    }
    function showTip(a, g, name) {
      hideTip();
      tip = document.createElement("div"); tip.className = "ws-tip tm-tip";
      tip.innerHTML = `<small>${nice(g.d)} · ${name}${g.items.length > 1 ? ` · ${g.items.length}` : ""}</small>` + g.items.slice(0, 6).map(i => `<div>${esc(i.text)}</div>`).join("")
        + (g.items.length > 6 ? `<small>and ${g.items.length - 6} more</small>` : "") + `<small>Click opens ${g.items.length > 1 ? "the first one" : "it"} on SEC.gov or its source.</small>`;
      box.appendChild(tip);
      const bb = box.getBoundingClientRect(), r = a.getBoundingClientRect();
      tip.style.left = Math.min(bb.width - 300, Math.max(0, r.left - bb.left - 20)) + "px";
      tip.style.top = (r.top - bb.top - 8) + "px"; tip.style.transform = "translateY(-100%)";
    }
    function hideTip() { if (tip) { tip.remove(); tip = null; } }

    // ---- the readout over the chart: the values under the crosshair (or the newest ones) ----
    function readout(u) {
      if (!cur) return;
      let i = u && u.cursor.idx != null ? u.cursor.idx : null;
      if (i == null) i = cur.x.length - 1;
      const d = dayOf(cur.x[i]);
      if (cur.kind === "price") {
        const p = cur.p, o = OVERS(), parts = [`<b>${num(p.c[i])}</b> close`];
        if (o.includes("ma50")) parts.push(`50-day <b>${num(p.ma50[i])}</b>`);
        if (o.includes("ma200")) parts.push(`200-day <b>${num(p.ma200[i])}</b>`);
        if (o.includes("ret")) parts.push(`return <b>${pct(p.ret[i], 2)}</b>`);
        if (o.includes("vol")) parts.push(`volatility <b>${p.vol[i] == null ? "–" : p.vol[i].toFixed(0) + "%"}</b>`);
        if (o.includes("dd")) parts.push(`drawdown <b>${pct(p.dd[i])}</b>`);
        el("tmRead").innerHTML = `${nice(d)} · ` + parts.join(" · ");
      } else {
        const v = cur.y[i];
        el("tmRead").innerHTML = `Quarter ended ${nice(d)} · ${esc(S.termMeasure)} <b>${S.termMeasure === "Operating margin" ? (v == null ? "–" : v.toFixed(1) + "%") : big(v)}</b>`
          + (cur.w.includes(d) ? " (worked out: the filing gives a year-to-date total, minus the quarters before it)" : "");
      }
    }

    // ---- the chart in words, for screen readers ----
    function summary() {
      const u = plots[0]; if (!u || !cur) { el("tmSum").textContent = ""; return; }
      const [a, b] = [u.scales.x.min, u.scales.x.max], idx = cur.x.map((x, i) => i).filter(i => cur.x[i] >= a && cur.x[i] <= b && cur.y[i] != null);
      const shown = marks.filter(m => !m.hidden).length;
      if (!idx.length) { el("tmSum").textContent = `${t}: nothing to show in this timeframe.`; return; }
      const f = idx[0], l = idx[idx.length - 1], fmt = cur.kind === "price" ? num : S.termMeasure === "Operating margin" ? (v => v.toFixed(1) + "%") : big;
      el("tmSum").textContent = `${t}, ${cur.kind === "price" ? "daily close" : S.termMeasure + " by quarter"}: ${fmt(cur.y[f])} on ${nice(dayOf(cur.x[f]))}, ${fmt(cur.y[l])} on ${nice(dayOf(cur.x[l]))}. ${shown} marker${shown === 1 ? "" : "s"} in this timeframe.`;
    }

    // ---- drawing ----
    const axisOpts = (side, fmt) => {
      const grid = cssVar("--line") || "#2a3a4a", axis = cssVar("--dim") || "#93a4b3", font = `11px ${cssVar("--mono") || "ui-monospace, Menlo, monospace"}`;
      return side == null ? { stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, font }
                          : { stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, side: 1, size: 66, font, values: (u, v) => v.map(fmt) };
    };
    const squares = (si, size = 6) => u => {   // square points, drawn over the line (uPlot's own points are round)
      const ctx = u.ctx, dpr = devicePixelRatio, s = size * dpr, ys = u.data[si];
      ctx.save(); ctx.fillStyle = u.series[si]._stroke || cssVar("--text");
      for (let i = 0; i < ys.length; i++) { if (ys[i] == null) continue;
        const x = u.valToPos(u.data[0][i], "x", true), y = u.valToPos(ys[i], "y", true);
        if (x >= u.bbox.left && x <= u.bbox.left + u.bbox.width) ctx.fillRect(Math.round(x - s / 2), Math.round(y - s / 2), s, s); }
      ctx.restore();
    };
    const zeroLine = u => {   // where 0 is, when a number goes negative
      const [lo, hi] = [u.scales.y.min, u.scales.y.max]; if (!(lo < 0 && hi > 0)) return;
      const ctx = u.ctx, y = Math.round(u.valToPos(0, "y", true)) + .5;
      ctx.save(); ctx.strokeStyle = cssVar("--dim") || "#93a4b3"; ctx.lineWidth = devicePixelRatio; ctx.setLineDash([4 * devicePixelRatio, 3 * devicePixelRatio]);
      ctx.beginPath(); ctx.moveTo(u.bbox.left, y); ctx.lineTo(u.bbox.left + u.bbox.width, y); ctx.stroke(); ctx.restore();
    };
    const returnBars = u => {   // daily returns as thin bars: up in the "up" colour, down in the "down" colour
      const ctx = u.ctx, dpr = devicePixelRatio, ys = u.data[1], [a, b] = [u.scales.x.min, u.scales.x.max];
      const vis = u.data[0].filter(x => x >= a && x <= b).length || 1, w = Math.max(dpr, Math.min(6 * dpr, u.bbox.width / vis * 0.7));
      const y0 = u.valToPos(0, "y", true), UP = cssVar("--up") || "#2bb3a3", DOWN = cssVar("--down") || "#f0703c";
      ctx.save(); ctx.beginPath(); ctx.rect(u.bbox.left, u.bbox.top, u.bbox.width, u.bbox.height); ctx.clip();
      for (let i = 0; i < ys.length; i++) { if (ys[i] == null) continue;
        const x = u.valToPos(u.data[0][i], "x", true), y = u.valToPos(ys[i], "y", true);
        ctx.fillStyle = ys[i] >= 0 ? UP : DOWN; ctx.fillRect(Math.round(x - w / 2), Math.min(y, y0), w, Math.max(dpr, Math.abs(y - y0))); }
      ctx.restore();
    };

    function draw() {
      if (!showing()) { dirty = true; return; }
      dirty = false;
      plots.forEach(p => p.destroy()); plots = []; marks = []; hideTip();
      el("tmPlot").innerHTML = ""; el("tmSubs").innerHTML = ""; el("tmLane").innerHTML = ""; cur = null;
      if (!t) return;
      tools();
      const vs = views(t), wsMk = (T.mk[t] || []).map(m => tsOf(m.d)).concat((D.fd[t] || []).map(f => tsOf(f.d)));
      if (!vs.length) {
        el("tmPlot").innerHTML = `<p class="ws-none">${D.px ? `No prices or quarterly numbers saved for ${esc(t)} yet.` : `No quarterly numbers saved for ${esc(t)}.`}</p>`;
        el("tmNote").textContent = ""; el("tmRead").innerHTML = ""; el("tmSum").textContent = ""; return;
      }
      const W = Math.max(300, el("tmPlot").clientWidth), H = Math.max(200, el("tmPlot").clientHeight || 340);
      const text = cssVar("--text") || "#e9eef3", dim = cssVar("--dim") || "#93a4b3", faint = cssVar("--faint") || "#6f8291";
      const sync = { key: "tm" + t, setSeries: false };
      let notes = [];
      if (S.termView === "price") {
        const p = prices(t), o = OVERS();
        cur = { kind: "price", x: p.x, y: p.c, p };
        const series = [{}, { label: "Close", stroke: text, width: 2, points: { show: false } }], data = [p.x, p.c];
        if (o.includes("ma50")) { series.push({ label: "50-day avg", stroke: dim, width: 1.5, dash: [6, 3], points: { show: false } }); data.push(p.ma50); }
        if (o.includes("ma200")) { series.push({ label: "200-day avg", stroke: faint, width: 1.5, dash: [2, 3], points: { show: false } }); data.push(p.ma200); }
        plots.push(new uPlot({ width: W, height: H, scales: { x: { time: true } }, series, legend: { show: false },
          axes: [axisOpts(), axisOpts(1, v => num(v))],
          cursor: { sync, drag: { x: true, y: false, setScale: true }, points: { show: false }, y: false },
          hooks: { setCursor: [readout], setScale: [syncX], draw: [lane] } }, data, el("tmPlot")));
        const SUB = { ret: ["Daily return", u => returnBars(u), v => v.toFixed(1) + "%"], vol: ["Volatility (yearly terms)", null, v => v.toFixed(0) + "%"],
                      dd: ["Drawdown from the high", null, v => v.toFixed(0) + "%"] };
        ["ret", "vol", "dd"].filter(k => o.includes(k)).forEach(k => {
          const [label, hook, fmt] = SUB[k], wrap = document.createElement("div");
          wrap.className = "tm-sub"; wrap.innerHTML = `<span class="tm-sub-h">${label}</span>`; el("tmSubs").appendChild(wrap);
          plots.push(new uPlot({ width: W, height: 86, scales: { x: { time: true } }, legend: { show: false },
            series: [{}, { label, stroke: k === "ret" ? "transparent" : k === "dd" ? cssVar("--down") || "#f0703c" : dim, width: 1.5, points: { show: false },
                           fill: k === "dd" ? "color-mix(in srgb, " + (cssVar("--down") || "#f0703c") + " 18%, transparent)" : undefined }],
            axes: [{ ...axisOpts(), show: false }, axisOpts(1, fmt)],
            cursor: { sync, drag: { x: true, y: false, setScale: true }, points: { show: false }, y: false },
            hooks: { draw: hook ? [hook, zeroLine] : [zeroLine], setScale: [syncX], setCursor: [() => {}] } }, [p.x, p[k]], wrap));
        });
        notes.push(`Daily closes as saved, from ${nice(p.d[0])}` + (p.splits.length ? `; days before a split are divided by its factor (${p.splits.map(([d, f]) => `${nice(d)}, ${+f}`).join("; ")}), so the line compares like with like` : ""));
        o.forEach(k => OVER_NOTE[k] && notes.push(OVER_NOTE[k]));
        span = [Math.min(p.x[0], ...wsMk), p.x[p.x.length - 1]];
      } else {
        const fx = T.fx[t], x = fx.d.map(tsOf), y = fx[S.termMeasure], isPct = S.termMeasure === "Operating margin";
        cur = { kind: "fund", x, y, w: (fx.w || {})[S.termMeasure] || [] };
        plots.push(new uPlot({ width: W, height: H, legend: { show: false },
          scales: { x: { time: true }, y: { range: (u, lo, hi) => { lo = Math.min(lo, 0); hi = Math.max(hi, 0); const pad = (hi - lo) * 0.1 || 1; return [lo < 0 ? lo - pad : 0, hi + pad]; } } },
          series: [{}, { label: S.termMeasure, stroke: text, width: 2, paths: uPlot.paths.stepped({ align: 1 }), points: { show: false }, spanGaps: false }],
          axes: [axisOpts(), axisOpts(1, isPct ? v => v.toFixed(0) + "%" : big)],
          cursor: { drag: { x: true, y: false, setScale: true }, points: { show: false }, y: false },
          hooks: { setCursor: [readout], setScale: [syncX], draw: [zeroLine, squares(1), lane] } }, [x, y], el("tmPlot")));
        notes.push("Quarterly numbers from the company's XBRL filings, each held until the next quarter; a gap is a quarter it didn't report"
          + (S.termMeasure === "Free cash flow" ? ". Free cash flow = operating cash flow minus capital spending" : "")
          + (S.termMeasure === "Operating margin" ? ". Operating margin = operating income ÷ revenue" : ""));
        const have = x.filter((_, i) => y[i] != null);   // this measure's own quarters: "All" doesn't stretch over years it has none
        span = [Math.min(have[0], ...wsMk), Math.max(have[have.length - 1], ...wsMk)];
      }
      makeMarks(); setRange(); lane(); readout(null); summary();
      plots[0].over.addEventListener("dblclick", () => setTimeout(setRange, 0));   // double-click: back to the timeframe
      plots.forEach(p => p.root.setAttribute("aria-hidden", "true"));   // #tmSum says it in words
      el("tmNote").textContent = notes.join(". ") + ". Markers come from saved filings; drag across the chart to zoom, double-click to go back.";
    }

    // ---- follow the company, the layout, the box's size and the theme ----
    addEventListener("ws:select", ev => { t = ev.detail; dirty = true; draw(); });
    new MutationObserver(() => { if (showing() && dirty) requestAnimationFrame(draw); }).observe(root, { attributes: true, attributeFilter: ["data-layout", "data-tab"] });
    let themeTimer = null;
    new MutationObserver(() => { clearTimeout(themeTimer); themeTimer = setTimeout(() => { dirty = true; draw(); }, 140); })
      .observe(root, { attributes: true, attributeFilter: ["style", "data-theme", "class"] });
    new ResizeObserver(() => {
      if (!plots.length) return;
      const W = Math.max(300, el("tmPlot").clientWidth);
      plots.forEach((p, i) => p.setSize({ width: W, height: i ? 86 : Math.max(200, el("tmPlot").clientHeight || 340) }));
      lane();
    }).observe(el("tmPlot"));
    draw();
  })();
"""

JS = JS + CHART_JS

CSS = CSS + (r"""
  /* the chart pane */
  NOT_T .tm-chart { display:none; }
  T_WS .ws .ws-tools, T_WS .ws #wsChart, T_WS .ws #wsNote { display:none; }
  T .tm-tools { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:4px; }
  T .tm-tools [hidden] { display:none; }
  T .tm-over { display:inline-flex; gap:3px; flex-wrap:wrap; }
  T .tm-over button { background:none; border:1px solid var(--line); color:var(--dim); padding:2px 8px; font:600 11.5px var(--sans); cursor:pointer; }
  T .tm-over button[aria-pressed=true] { color:var(--text); border-color:var(--text); background:var(--card2); }
  T .tm-read { min-height:18px; color:var(--dim); font:12px var(--mono, ui-monospace, Menlo, monospace); font-variant-numeric:tabular-nums; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  T .tm-read b { color:var(--text); font-weight:600; }
  T .tm-chart { position:relative; }
  T .tm-plot { position:relative; height:clamp(220px, 38vh, 460px); }
  T .tm-plot .u-over { cursor:crosshair; }
  T .tm-lane { position:relative; height:46px; border-top:1px dashed var(--line); border-bottom:1px dashed var(--line); }
  T .tm-mk { position:absolute; transform:translateX(-50%); font:700 11px/14px var(--mono, ui-monospace, Menlo, monospace); text-decoration:none; color:var(--dim); white-space:nowrap; }
  T .tm-mk[hidden] { display:none; }
  T .tm-mk:hover { color:var(--text); z-index:3; }
  T .tm-k-buy { color:var(--up); } T .tm-k-sale { color:var(--down); }
  T .tm-k-f144, T .tm-k-own { color:var(--dim); }
  T .tm-k-fd { color:var(--faint); } T .tm-k-fd.hi { color:var(--amber, #f0b45a); }
  T .tm-legend { margin:6px 0 0; color:var(--faint); font-size:11.5px; }
  T .tm-legend .tm-mk { position:static; transform:none; margin-left:8px; }
  T .tm-legend .tm-mk:first-child { margin-left:0; }
  T .tm-sub { position:relative; border-top:1px solid var(--line); }
  T .tm-sub-h { position:absolute; left:8px; top:3px; z-index:2; color:var(--faint); font-size:11px; pointer-events:none; }
  T .tm-tip { max-width:320px; }
""".replace("NOT_T", NOT_T).replace("T_WS", T_WS).replace("T ", T + " "))

# ---- the pixel layer: a pixel font for labels, stepped borders, rarity badges, block meters, pixel icons ----
# Numbers and tables keep the readable monospace. Every rule is scoped to the terminal layout, like the rest.
PIXEL_CSS = (r"""
  T { --pxf:'Silkscreen', var(--mono, ui-monospace, Menlo, monospace); --px:3px;
      --notch:polygon(0 var(--px), var(--px) var(--px), var(--px) 0, calc(100% - var(--px)) 0, calc(100% - var(--px)) var(--px), 100% var(--px),
                      100% calc(100% - var(--px)), calc(100% - var(--px)) calc(100% - var(--px)), calc(100% - var(--px)) 100%, var(--px) 100%,
                      var(--px) calc(100% - var(--px)), 0 calc(100% - var(--px))); }
  NOT_T .tm-meters, NOT_T .tm-badge, NOT_T .tm-ico, NOT_T .tm-why { display:none; }

  /* no rounded corners and no soft shadows anywhere in the terminal */
  T .ws, T .ws *, T .tm-dock, T .tm-dock *, T .jump, T .jump a, T .tm-chart * { border-radius:0 !important; }
  T .ws-tip, T .tm-tip { box-shadow:4px 4px 0 var(--sunk, #000) !important; border:2px solid var(--line2); }

  /* panes as game-menu boxes: a thick frame with stepped corners */
  T_WS .blk[data-blk=ws] .ws, T_WS .tm-dock { clip-path:var(--notch); box-shadow:inset 0 0 0 var(--px) var(--line2); padding:var(--px); border:0; }
  T_WS .tm-dock { margin-top:4px; }
  T .tm-grip { background:var(--line2); }

  /* labels, tabs and buttons in the pixel font (sizes in steps that suit an 8-pixel grid) */
  T .jump a, T .ws-tk, T .ws-rail-h, T .tm-sort, T .tm-sort button, T .ws-seg button, T .tm-over button, T .ws-tabs button,
  T .tm-dock-tabs button, T .tm-x, T .ws-own, T .tm-badge, T .tm-meter b, T .tm-drop, T .tm-sub-h, T .tm-legend {
    font-family:var(--pxf); font-weight:400; letter-spacing:.02em; }
  T .jump a, T .ws-seg button, T .tm-over button, T .ws-tabs button, T .tm-dock-tabs button, T .tm-x, T .ws-own, T .tm-sort button { font-size:12px; }
  T .ws-tk { font-size:24px; letter-spacing:0; }
  T .ws-rail-h { font-size:14px; }
  T .ws-seg { border:2px solid var(--line2); }
  T .ws-seg button { border-right:2px solid var(--line2); padding:3px 9px; }
  T .ws-seg button[aria-pressed=true], T .tm-over button[aria-pressed=true], T .tm-sort button[aria-pressed=true] { background:var(--text); color:var(--bg); }
  T .tm-over button { border:2px solid var(--line2); }
  T .ws-tabs button[aria-selected=true], T .tm-dock-tabs button[aria-selected=true] { border-bottom:3px solid var(--lit); }
  T .ws-own, T .tm-x { border:2px solid var(--line2); box-shadow:2px 2px 0 var(--sunk, #000); }
  T .ws-own:active, T .tm-x:active { transform:translate(2px, 2px); box-shadow:none; }

  /* the watchlist's sort buttons fit on one line in the pixel font */
  T .tm-sort { flex-wrap:nowrap; white-space:nowrap; }
  T .tm-sort span { display:none; }
  T .tm-sort button { font-size:10px; padding:2px 6px; }

  /* the watchlist's dots become pixels */
  T .ws-dot { width:8px; height:8px; border-width:2px; }
  T .ws-row[aria-current=true] { box-shadow:inset 4px 0 0 var(--lit); }

  /* findings as dialogue boxes, each with its rarity */
  T .ws-rail .ws-fd { margin:8px; padding:10px 12px; background:var(--card2); clip-path:var(--notch); box-shadow:inset 0 0 0 2px var(--line2); border:0; --px:2px; }
  T .ws-rail .ws-fd.lit { box-shadow:inset 0 0 0 2px var(--lit); background:color-mix(in srgb, var(--lit) 8%, var(--card2)); }
  T .ws-fd header .ws-s { display:none; }
  T .tm-ico { width:16px; height:16px; flex:none; align-self:center; color:var(--dim); }
  T .tm-badge { display:inline-block; font-size:10px; line-height:14px; padding:1px 6px; border:2px solid var(--line2); color:var(--dim); }
  T .tm-badge.rare { border-color:var(--text); color:var(--text); }
  T .tm-badge.legendary { background:var(--amber, #f0b45a); border-color:var(--amber, #f0b45a); color:#15110a; }
  T .tm-badge.tm-dropb { background:#15110a; border-color:var(--amber, #f0b45a); color:var(--amber, #f0b45a); display:inline-flex; gap:4px; align-items:center; }
  T .tm-badge.tm-dropb svg { width:10px; height:10px; }
  T .tm-why { margin:6px 0 2px; font-size:12px; color:var(--dim); }
  T .tm-why b { color:var(--text); font-weight:600; }

  /* block meters (like an HP bar): how many findings, how many kinds lined up, how much data is saved */
  T .tm-meters { display:flex; align-items:center; gap:16px; flex-wrap:wrap; }
  T .tm-meter { display:inline-flex; align-items:center; gap:6px; font-size:11.5px; color:var(--faint); font-variant-numeric:tabular-nums; }
  T .tm-meter b { font-size:10px; color:var(--dim); }
  T .tm-blocks { display:inline-flex; gap:2px; padding:2px; box-shadow:inset 0 0 0 2px var(--line2); }
  T .tm-blocks i { width:7px; height:10px; background:var(--line); }
  T .tm-blocks i.on { background:var(--text); }
  T .tm-blocks i.high { background:var(--amber, #f0b45a); } T .tm-blocks i.medium { background:var(--text); } T .tm-blocks i.low { background:var(--dim); }
  T .tm-drop { display:inline-flex; align-items:center; gap:6px; background:#15110a; color:var(--amber, #f0b45a); border:2px solid var(--amber, #f0b45a);
               padding:3px 9px; font-size:11px; cursor:pointer; box-shadow:3px 3px 0 var(--sunk, #000); }
  T .tm-drop svg { width:12px; height:12px; }
  T .tm-drop:active { transform:translate(3px, 3px); box-shadow:none; }
  /* the drop's star twinkles in two steps, only with Animations on and no reduced-motion request */
  T[data-motion=on] .tm-drop svg, T[data-motion=on] .tm-badge.tm-dropb svg { animation:tm-twinkle 1.2s steps(2, jump-none) infinite; }
  @keyframes tm-twinkle { from { opacity:1; } to { opacity:.35; } }
  @media (prefers-reduced-motion:reduce) { T .tm-drop svg, T .tm-badge.tm-dropb svg { animation:none !important; } }

  /* the dock's tape: tighter rows */
  T #tmTape .tape td, T #tmTape .tape th { padding-top:4px; padding-bottom:4px; }
  T #tmTape .tp-who small { display:none; }
""".replace("NOT_T", NOT_T).replace("T_WS", T_WS).replace("T[", T + "[").replace("T {", T + " {").replace("T ", T + " "))

PIXEL_JS = r"""
  // ---- Pixel terminal: rarity badges, the legendary drop, block meters, pixel icons (dashboard/terminal.py) ----
  (() => {
    const el = id => document.getElementById(id);
    const dataEl = el("tmData"); if (!dataEl || !window.wsD) return;
    const T = JSON.parse(dataEl.textContent), D = window.wsD, R = T.rarity || {};
    const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const nice = d => { const [y, m, dd] = d.split("-"); return `${MONTHS[+m - 1]} ${+dd}, ${y}`; };
    // 8x8 pixel icons, drawn here (no image files): one per kind of source, and a star for the drop
    const BITS = {
      I: ["..XXXX..", "..XXXX..", "..XXXX..", "...XX...", ".XXXXXX.", "XXXXXXXX", "XX.XX.XX", "XX.XX.XX"],   // insider trades: a person
      O: ["..XX....", ".XXX....", "XXXX....", "XXXXXXXX", "XXXXXXXX", "XXXXXXXX", ".XXXXXX.", "..XXXX.."],   // ownership: a slice of the pie
      F: ["......XX", "......XX", "...XX.XX", "...XX.XX", "XX.XX.XX", "XX.XX.XX", "XX.XX.XX", "XXXXXXXX"],   // financials: bars
      T: ["XXXXXX..", "X....XX.", "X.XX..X.", "X.....X.", "X.XXX.X.", "X.....X.", "X.XXX.X.", "XXXXXXX."],   // filing text: a page
      N: ["XXXXXXX.", "X.....XX", "X.XXX.XX", "X.XXX.XX", "X.....XX", "X.XXX.XX", "X.....XX", "XXXXXXXX"],   // news: a paper
      S: ["...XX...", "...XX...", "...XX...", "...XX...", "XXXXXXXX", ".XXXXXX.", "..XXXX..", "...XX..."],   // short data: down
      L: ["XX......", "XX......", "...XX...", "...XX...", "......XX", "......XX", "XXXXXXXX", "XXXXXXXX"],   // lined up: in a row
      star: ["...XX...", "...XX...", "XXXXXXXX", ".XXXXXX.", "..XXXX..", ".XXXXXX.", ".XX..XX.", "XX....XX"],
    };
    const icon = (k, cls = "tm-ico") => {
      const b = BITS[k]; if (!b) return "";
      let r = ""; b.forEach((row, y) => [...row].forEach((c, x) => { if (c === "X") r += `<rect x="${x}" y="${y}" width="1" height="1"/>`; }));
      return `<svg class="${cls}" viewBox="0 0 8 8" shape-rendering="crispEdges" fill="currentColor" aria-hidden="true">${r}</svg>`;
    };
    window.tmIcon = icon;   // the results screen (phase 4) uses the same icons
    const drop = T.drop, isDrop = (t, f) => drop && drop.t === t && drop.rule === f.rule && drop.link === f.link;
    const byT = Object.fromEntries(D.cos.map(c => [c.t, c]));

    // ---- the strip of meters in the company header ----
    const bar = document.querySelector(".ws .ws-bar"), meters = document.createElement("div");
    meters.className = "tm-meters"; meters.id = "tmMeters";
    bar.querySelector(".ws-spider").before(meters);
    const blocks = (cls, label, title, txt) => `<span class="tm-meter" title="${esc(title)}"><b>${label}</b><i class="tm-blocks" aria-hidden="true">${cls.map(c => `<i class="${c}"></i>`).join("")}</i><span>${txt}</span></span>`;
    function drawMeters(t) {
      const c = byT[t]; if (!c) { meters.innerHTML = ""; return; }
      const fs = (D.fd[t] || []).slice().sort((a, b) => ["high", "medium", "low"].indexOf(a.s) - ["high", "medium", "low"].indexOf(b.s));
      const MAX = 12, fcls = fs.slice(0, MAX).map(f => f.s).concat(Array(Math.max(0, Math.min(MAX, 6) - fs.length)).fill(""));
      const of = (T.kinds_of || []).length, lined = Math.min(c.lined || 0, of);
      const cov = T.cov[t] || [], have = cov.filter(x => x[1]).length;
      meters.innerHTML =
        blocks(fcls, "Findings", `${c.high} high (legendary), ${c.medium} medium (rare), ${c.low} low (common)`, `${fs.length}${fs.length > MAX ? "+" : ""}`)
        + blocks(Array.from({ length: of }, (_, i) => i < lined ? "on" : ""), "Lined up", `Independent kinds of source with findings close together (the convergence rule): ${lined} of ${of}`, `${lined}/${of}`)
        + blocks(cov.map(x => x[1] ? "on" : ""), "Data", `Saved for ${t}: ${cov.filter(x => x[1]).map(x => x[0]).join(", ") || "nothing yet"}` + (have < cov.length ? `. Missing: ${cov.filter(x => !x[1]).map(x => x[0]).join(", ")}` : ""), `${have}/${cov.length}`)
        + (drop && byT[drop.t] ? `<button type="button" class="tm-drop" title="The rarest high finding the latest check (${nice(drop.day)}) brought${drop.pct != null ? `: its rule flags ${drop.companies} of ${drop.out_of} companies (${drop.pct}%)` : ""}">${icon("star", "")}Legendary drop · ${esc(drop.t)}</button>` : "");
      meters.setAttribute("aria-label", `${fs.length} findings; ${lined} of ${of} kinds lined up; data from ${have} of ${cov.length} sources`);
    }
    meters.addEventListener("click", ev => {
      if (!ev.target.closest(".tm-drop")) return;
      const row = document.querySelector(`#wsList .ws-row[data-t="${CSS.escape(drop.t)}"]`);
      if (row) row.click();
      setTimeout(() => { const card = document.querySelector("#wsRail .ws-fd.tm-dropped"); if (card) { card.click(); card.scrollIntoView({ block: "nearest" }); } }, 50);
    });

    // ---- each finding card: its kind as an icon, its rarity, and why it got it (the rule's own reason) ----
    function decorate(t) {
      const fs = D.fd[t] || [];
      document.querySelectorAll("#wsRail .ws-fd").forEach(card => {
        const f = fs[+card.dataset.i]; if (!f || card.querySelector(".tm-badge")) return;
        const h = card.querySelector("header");
        h.insertAdjacentHTML("afterbegin", icon(f.k) + `<span class="tm-badge ${(R[f.s] || "").toLowerCase()}" title="Strength: ${f.s}">${esc(R[f.s] || f.s)}</span>`
          + (isDrop(t, f) ? `<span class="tm-badge tm-dropb" title="The rarest high finding the latest check brought">${icon("star", "")}Drop</span>` : ""));
        if (isDrop(t, f)) card.classList.add("tm-dropped");
        const why = (f.why || "").split(": ").slice(-1)[0];
        if (why) card.querySelector("p").insertAdjacentHTML("afterend", `<p class="tm-why"><b>${esc(R[f.s] || f.s)}:</b> ${esc(why)}</p>`);
      });
    }
    addEventListener("ws:select", ev => { drawMeters(ev.detail); decorate(ev.detail); });
    const now = (el("wsTk").textContent || "").trim();
    if (now) { drawMeters(now); decorate(now); }
  })();
"""

CSS = CSS + PIXEL_CSS
JS = JS + PIXEL_JS


# ---- phase 4: game feel. The Start button, a loading bar while a check runs, the results screen, the pixel spider,
# CRT scanlines and 8-bit sounds (both off unless switched on in Settings) ----
GAME_HTML_NOTE = "built by GAME_JS: #tmStart, #tmLoad and #tmResults are added to the page when it loads"

GAME_CSS = (r"""
  NOT_T .tm-start, NOT_T .tm-load, NOT_T .tm-res { display:none !important; }
  T .run-std { display:none; } T .run-tm { display:inline; }   /* the Run panel's Check now is "Start a check" here */

  /* the Start button: the biggest pixel button on the screen */
  T .tm-start { display:inline-flex; gap:6px; margin-left:auto; }
  T .tm-start + .tm-x { margin-left:0; }
  T .tm-start button { font:10px var(--pxf); letter-spacing:.06em; padding:5px 10px; border:0; cursor:pointer;
    background:var(--amber); color:var(--bg); box-shadow:3px 3px 0 var(--line2); clip-path:var(--notch); }
  T .tm-start button.tm-ghost { background:var(--card2); color:var(--text); box-shadow:inset 0 0 0 2px var(--line2); }
  T .tm-start button:active:not(:disabled) { transform:translate(2px, 2px); box-shadow:1px 1px 0 var(--line2); }
  T .tm-start button:disabled { opacity:.55; cursor:default; }
  T .tm-start button:focus-visible { outline:2px solid var(--text); outline-offset:2px; }

  /* the loading bar takes the meters' place while a check runs */
  T .tm-load { display:none; align-items:center; gap:8px; font:10px var(--pxf); color:var(--dim); min-width:0; }
  T[data-running="1"] .tm-load { display:flex; }
  T[data-running="1"] #tmMeters { display:none; }
  T .tm-load .tm-blocks i { width:7px; }
  T .tm-load b { color:var(--text); font-weight:400; white-space:nowrap; }
  T .tm-load span { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:260px; font-family:var(--mono, ui-monospace, monospace); font-size:11px; }

  /* the results screen at the end of a check: a dialogue box over a dimmed screen */
  T .tm-res { position:fixed; inset:0; z-index:60; display:grid; place-items:center; background:color-mix(in srgb, var(--bg) 70%, transparent); }
  T .tm-res[hidden] { display:none; }
  T .tm-res-box { width:min(560px, calc(100vw - 32px)); max-height:calc(100vh - 64px); overflow:auto; background:var(--card); color:var(--text);
    padding:20px 22px; clip-path:var(--notch); box-shadow:inset 0 0 0 var(--px) var(--line2); }
  T .tm-res h2 { font:16px var(--pxf); letter-spacing:.06em; margin:0 0 4px; }
  T .tm-res .tm-res-sub { color:var(--dim); font-size:13px; margin:0 0 14px; }
  T .tm-res-tally { display:flex; gap:10px; flex-wrap:wrap; margin:0 0 14px; padding:0; list-style:none; }
  T .tm-res-tally li { display:flex; align-items:center; gap:6px; font-size:14px; }
  T .tm-res-tally b { font:18px var(--pxf); }
  T .tm-res ol { list-style:none; margin:0 0 16px; padding:0; display:grid; gap:6px; }
  T .tm-res ol button { all:unset; box-sizing:border-box; width:100%; cursor:pointer; display:grid; grid-template-columns:auto auto 1fr; gap:4px 8px;
    align-items:baseline; padding:8px 10px; background:var(--card2); box-shadow:inset 0 0 0 2px var(--line); }
  T .tm-res ol button:hover, T .tm-res ol button:focus-visible { box-shadow:inset 0 0 0 2px var(--amber); }
  T .tm-res ol small { grid-column:1 / -1; color:var(--dim); font-size:12.5px; line-height:1.4; }
  T .tm-res .tm-res-none { color:var(--dim); font-size:14px; margin:0 0 16px; }
  T .tm-res-go { display:flex; justify-content:flex-end; }
  T .tm-res-go.tm-start { margin-left:0; }
  T[data-motion=on] .tm-res ol li { animation:tm-in .32s steps(4, end) both; }
  T[data-motion=on] .tm-res ol li:nth-child(2) { animation-delay:.12s; } T[data-motion=on] .tm-res ol li:nth-child(3) { animation-delay:.24s; }
  T[data-motion=on] .tm-res ol li:nth-child(n+4) { animation-delay:.36s; }
  @keyframes tm-in { from { opacity:0; transform:translateY(6px); } to { opacity:1; transform:none; } }
  @media (prefers-reduced-motion:reduce) { T .tm-res ol li { animation:none !important; } }

  /* scanlines: thin dark lines over everything, never moving; clicks go through them */
  T[data-crt=on] body::after { content:""; position:fixed; inset:0; z-index:90; pointer-events:none;
    background:repeating-linear-gradient(to bottom, transparent 0 2px, rgba(0, 0, 0, .13) 2px 3px); }
""".replace("NOT_T", NOT_T).replace("T[", T + "[").replace("T {", T + " {").replace("T ", T + " "))

GAME_JS = (PROGRESS_JS + r"""
  // ---- Pixel terminal: the pixel spider sprite (template.py's live crawl calls this in the terminal layout) ----
  window.tmPixelSpider = (ctx, body, clock, C, still) => {
    const FR = __SPRITE__, frame = FR[still ? 0 : Math.floor(clock * 5) % 2], P = 4;
    const w = frame[0].length * P, h = frame.length * P, x0 = Math.round(body.x - w / 2), y0 = Math.round(body.y - h / 2);
    const ink = { l: C.leg, b: C.leg, e: C.tip };
    frame.forEach((row, y) => [...row].forEach((c, x) => { if (ink[c]) { ctx.fillStyle = ink[c]; ctx.fillRect(x0 + x * P, y0 + y * P, P, P); } }));
  };

  // ---- Pixel terminal: Start, the loading bar, the results screen, 8-bit sounds (dashboard/terminal.py) ----
  (() => {
    const el = id => document.getElementById(id);
    const dataEl = el("tmData"); if (!dataEl) return;
    const T = JSON.parse(dataEl.textContent), R = T.rarity || {}, html = document.documentElement;
    const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const inTerminal = () => html.dataset.layout === "terminal";
    const quiet = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

    // 8-bit sounds: square-wave beeps made in the browser (no sound files), only when switched on in Settings
    let ac = null;
    const beep = notes => {
      if (!(window.SETTINGS || {}).sounds || !inTerminal()) return;
      try {
        ac = ac || new (window.AudioContext || window.webkitAudioContext)();
        let t = ac.currentTime;
        for (const [hz, len] of notes) {
          const o = ac.createOscillator(), g = ac.createGain();
          o.type = "square"; o.frequency.value = hz; g.gain.setValueAtTime(.05, t); g.gain.exponentialRampToValueAtTime(.0001, t + len);
          o.connect(g).connect(ac.destination); o.start(t); o.stop(t + len); t += len * .9;
        }
      } catch (e) {}
    };
    const SOUND = { click: [[880, .04]], start: [[523, .07], [659, .07], [784, .1]], done: [[784, .08], [988, .08], [1319, .16]],
                    legendary: [[659, .08], [784, .08], [988, .08], [1319, .1], [1568, .22]] };
    document.addEventListener("click", ev => {
      if (ev.target.closest(".ws button, .tm-dock button, .tm-chart button, .tm-res button") && !ev.target.closest(".tm-start")) beep(SOUND.click);
    });

    // Start (and Last check) on the dock's bar, next to the run log they feed; the loading bar takes the meters' place
    const own = el("wsOwn"), dockX = el("tmDockX"); if (!own || !dockX) return;
    if (!el("ctlBtn")) return;   // the public copy has no Run panel, so no Start, loading bar or results either
    const box = document.createElement("span"); box.className = "tm-start";
    box.innerHTML = `<button type="button" id="tmStart" title="Run one check now: the same as Check now in the Run panel">▶ Start</button>`
      + (T.last_check ? `<button type="button" class="tm-ghost" id="tmLastBtn" title="What the last check found">Last check</button>` : "");
    dockX.before(box);
    const load = document.createElement("div"); load.className = "tm-load"; load.id = "tmLoad"; load.setAttribute("role", "status");
    (el("tmMeters") || own).before(load);
    const served = /^https?:$/.test(location.protocol);
    el("tmStart").onclick = async () => {
      if (!served || !window.runJob) { el("ctlBtn")?.click(); return; }   // opened as a file: the Run panel explains why nothing can start
      beep(SOUND.start); el("tmStart").disabled = true;
      await window.runJob("check");
    };

    // the loading bar follows the Run panel's own status updates (no extra requests)
    const N = 20;
    addEventListener("run:status", ev => {
      const st = ev.detail, running = !!(st && st.running);
      el("tmStart").disabled = running;
      el("tmStart").textContent = running ? "Running…" : "▶ Start";
      if (!running) return;
      const job = st.running === "check" ? tmProgress(st.lines) : null;
      const lit = job ? Math.round(job.p * N) : 0;
      load.innerHTML = `<b>${job ? "Checking" : esc(st.label)}</b><span class="tm-blocks" aria-hidden="true">${
        Array.from({ length: N }, (_, i) => `<i class="${i < lit ? "on" : ""}"></i>`).join("")}</span>`
        + `<span>${job ? esc(job.step) : "running"}</span>`;
      load.title = job ? "How far along, estimated from the check's own log lines" : "";
    });

    // the results screen: what the last check added to the findings log, strongest first
    const res = document.createElement("div"); res.className = "tm-res"; res.id = "tmResults"; res.hidden = true;
    res.setAttribute("role", "dialog"); res.setAttribute("aria-modal", "true"); res.setAttribute("aria-labelledby", "tmResH");
    document.body.append(res);
    const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const nice = d => { const [y, m, dd] = String(d).split("-"); return `${MONTHS[+m - 1]} ${+dd}, ${y}`; };
    let back = null;
    function showResults() {
      const L = T.last_check; if (!L) return;
      const c = L.counts, any = c.high + c.medium + c.low;
      const tally = ["high", "medium", "low"].map(s => `<li><span class="tm-badge ${({ high: "legendary", medium: "rare", low: "common" })[s]}">${esc(R[s])}</span><b>${c[s]}</b> new</li>`).join("");
      res.innerHTML = `<div class="tm-res-box"><h2 id="tmResH">Check complete</h2>
        <p class="tm-res-sub">${nice(L.date)}: ${any ? `${c.high} new legendary, ${c.medium} rare and ${c.low} common, counted from the findings log (new findings and ones whose strength changed).` : "nothing new or changed in the findings log."}</p>
        <ul class="tm-res-tally">${tally}</ul>
        ${any ? `<ol>${L.items.map(i => `<li><button type="button" data-t="${esc(i.t)}">`
          + `<span class="tm-badge ${({ high: "legendary", medium: "rare", low: "common" })[i.s]}">${esc(R[i.s] || i.s)}</span><b>${esc(i.t)}</b>`
          + `<span>${esc(i.title)}${i.why === "strength changed" ? " (strength changed)" : ""}</span><small>${esc(i.text)}</small></button></li>`).join("")}</ol>`
          + (any > L.items.length ? `<p class="tm-res-none">${any - L.items.length} more in the Findings tab.</p>` : "")
        : `<p class="tm-res-none">The findings already on the page are unchanged.</p>`}
        <div class="tm-res-go tm-start"><button type="button" id="tmResOk">Continue</button></div></div>`;
      back = document.activeElement; res.hidden = false; el("tmResOk").focus();
      beep(c.high ? SOUND.legendary : SOUND.done);
    }
    const hideResults = () => { res.hidden = true; back && back.focus && back.focus(); };
    res.addEventListener("click", ev => {
      if (ev.target === res || ev.target.closest("#tmResOk")) return hideResults();
      const pick = ev.target.closest("[data-t]"); if (!pick) return;
      hideResults();
      const row = document.querySelector(`#wsList [data-t="${CSS.escape(pick.dataset.t)}"]`); row && row.click();
    });
    res.addEventListener("keydown", ev => { if (ev.key === "Escape") { ev.stopPropagation(); hideResults(); } });
    if (el("tmLastBtn")) el("tmLastBtn").onclick = showResults;
    window.tmShowResults = showResults;

    // straight after a check this page started, the new page opens on the results (controls.py leaves the note)
    let just = null; try { just = JSON.parse(sessionStorage.getItem("crawler.justRan") || "null"); sessionStorage.removeItem("crawler.justRan"); } catch (e) {}
    if (just && just.job === "check" && inTerminal()) setTimeout(showResults, quiet() ? 0 : 300);
  })();
""").replace("__SPRITE__", json.dumps(SPIDER_FRAMES))

CSS = CSS + GAME_CSS
JS = JS + GAME_JS


# ---- phase 5: the terminal's keys. (key as shown, what it does, the ev.code or ev.key handled, reused from the Workspace)
# 1-9 already open tabs, so the timeframes are Shift+1 / Shift+3 (matched by the key's position, any keyboard layout).
KEYS = (
    ("[", "Pixel terminal: go to the watchlist", "BracketLeft", False),
    ("]", "Pixel terminal: go to the findings", "BracketRight", False),
    ("j", "Next company in the watchlist (k: the one before)", "j", True),
    ("⇧1", "Pixel terminal: chart timeframe 1 year", "Digit1", False),
    ("⇧3", "Pixel terminal: chart timeframe 3 years", "Digit3", False),
    ("A", "Pixel terminal: chart timeframe All", "KeyA", False),
    ("D", "Pixel terminal: show or hide the dock", "KeyD", False),
)


def key_help():
    """The terminal's rows for Settings > Keyboard shortcuts."""
    return "".join(f"\n      <dt><kbd>{k}</kbd>{' <kbd>k</kbd>' if k == 'j' else ''}</dt><dd>{what}</dd>" for k, what, _, _ in KEYS)


KEYS_JS = r"""
  // ---- Pixel terminal keys (dashboard/terminal.py KEYS; j / k are the Workspace's own) ----
  (() => {
    const el = id => document.getElementById(id), html = document.documentElement;
    document.addEventListener("keydown", ev => {
      if (html.dataset.layout !== "terminal" || !document.querySelector('.blk[data-blk="ws"].cur')) return;
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (ev.target.closest && ev.target.closest("input, textarea, select, [contenteditable]")) return;
      if ([...document.querySelectorAll('[role="dialog"]')].some(d => !d.hidden)) return;   // a drawer or the results screen has its own keys
      const code = ev.code, plain = !ev.shiftKey;
      const range = r => { const b = el("tmRange") && el("tmRange").querySelector(`[data-r="${r}"]`); if (b) { ev.preventDefault(); b.click(); } };
      const pane = (side, target) => {   // open a folded pane first, then put the focus in it
        ev.preventDefault();
        const ws = document.querySelector(".blk[data-blk=ws] .ws");
        if (ws && ws.classList.contains(`tm-${side}-off`)) { const f = document.querySelector(`.tm-grip[data-grip="${side}"] .tm-fold`); f && f.click(); }
        requestAnimationFrame(() => { const t = target(); if (t) { t.focus({ preventScroll: true }); t.scrollIntoView({ block: "nearest" }); } });
      };
      if (code === "BracketLeft" && plain) pane("l", () => document.querySelector('#wsList .ws-row[aria-current="true"]') || document.querySelector("#wsList .ws-row"));
      else if (code === "BracketRight" && plain) pane("r", () => { const r = el("wsRail"); if (r) r.tabIndex = -1; return r; });
      else if (code === "Digit1" && ev.shiftKey) range("1Y");
      else if (code === "Digit3" && ev.shiftKey) range("3Y");
      else if (code === "KeyA" && plain) range("All");
      else if (code === "KeyD" && plain) { ev.preventDefault(); el("tmDockX") && el("tmDockX").click(); }
    });
  })();
"""

JS = JS + KEYS_JS
