"""
dashboard/workspace.py: the Workspace view, the page's home: one company at a glance.

    ┌ ticker, name, last close and change, spider while a check runs, Own window ─────────┐
    │ watchlist    │ price chart (candles or line), findings flagged on their dates │ findings │
    │ (↑/↓ moves)  │ the company's panels (insider trades, numbers, filings, ...)   │ (rail)   │
    └──────────────┴──────────────────────────────────────────────────────────────┴──────────┘

Python builds one JSON block (payload()) and the empty layout (render()); the JavaScript below draws everything
from that block in the browser. The chart is uPlot (dashboard/vendor/, MIT licence), which page.py inlines.

Rules this keeps (CLAUDE.md): no made-up numbers (a day without a saved price is a gap, never filled in); prices
(Tiingo, Finnhub: personal use only) are left out of the public copy entirely (public=True); the flags say what was
found and when, never why a price moved or what to do. Colours come from the theme (CSS variables), except
up/down (teal/orange) and high findings (amber), which are the same in every theme.
"""
import html
import json
from datetime import date
from pathlib import Path

from dashboard.big_picture import ranked_companies
from dashboard.headlines_view import public_safe, tidy
from dashboard.view import RULE_TITLES

STRENGTHS = ("high", "medium", "low")
# which kind of source each rule reads, as one letter on its flag (the same kinds the convergence finding counts)
KIND = {"large_sale": "I", "planned_sale": "I", "insider_cluster": "I", "first_buy": "I", "8k_near_insider_trades": "I",
        "receivables_vs_revenue": "F", "inventory_vs_revenue": "F", "profit_vs_cash": "F", "debt_vs_cash": "F",
        "margins": "F", "impairment": "F", "revenue_profit_split": "F", "share_count": "F", "sector_outlier": "F",
        "market_extreme": "F", "stake_change": "O", "activist_stake": "O", "fund_count": "O",
        "risk_factor_changes": "T", "red_flag": "T", "news_spike": "N", "8k_no_coverage": "N", "coverage_no_8k": "N", "short_volume": "S", "short_interest": "S",
        "convergence": "L"}
KIND_NAMES = {"I": "Insider trades", "F": "Financials", "O": "Ownership", "T": "Filing text", "N": "News",
              "S": "Short data", "L": "Several sources lined up"}
TITLES = {**RULE_TITLES, "profit_vs_cash": "Profit outgrowing cash from operations"}


VENDOR = Path(__file__).parent / "vendor"


def vendor():
    """uPlot (MIT licence, dashboard/vendor/uPlot-LICENSE), inlined so the page works offline and from a file."""
    try:
        js = (VENDOR / "uPlot.iife.min.js").read_text(encoding="utf-8")
        css = (VENDOR / "uPlot.min.css").read_text(encoding="utf-8")
    except OSError as ex:   # the Workspace then says it has no chart; the rest of the page is unaffected
        print(f"Couldn't read the chart library: {ex}")
        return ""
    return (f"<style>{css}</style>\n<script>/* uPlot 1.6.32, (c) 2022 Leon Sorokin, MIT licence: dashboard/vendor/uPlot-LICENSE */\n"
            f"{js}</script>\n")


def r4(x):
    return None if x is None else round(float(x), 4)


HEADLINES_EACH = 40   # newest headlines kept per company


def payload(found, stats, companies, sector_of, prices, public=False, headlines=None, paper=None):
    """Everything the Workspace draws, as plain lists and dicts (see the plan for the exact keys)."""
    ranked = ranked_companies(found, (stats or {}).get("convergence") or {})
    order = [p["ticker"] for p in ranked if p["ticker"] in companies]
    order += sorted(t for t in companies if t not in order)
    counts = {p["ticker"]: p for p in ranked}
    cos = []
    for t in order:
        p = counts.get(t, {})
        cos.append({"t": t, "name": (companies.get(t) or {}).get("name", t), "sector": sector_of.get(t, "Other"),
                    "high": p.get("high", 0), "medium": p.get("medium", 0), "low": p.get("low", 0),
                    "lined": p.get("lined_up", 0)})
    fd = {}
    for f in found:
        if f["ticker"] not in companies:
            continue
        fd.setdefault(f["ticker"], []).append({
            "d": str(f["date"])[:10], "s": f["strength"], "rule": f["rule"], "k": KIND.get(f["rule"], "F"),
            "title": TITLES.get(f["rule"], f["rule"]), "text": f.get("text", ""),
            "nums": f.get("numbers", [])[:6], "link": f.get("link", ""), "why": f.get("strength_why", "")})
    for t in fd:   # strongest first, then newest
        fd[t].sort(key=lambda x: (STRENGTHS.index(x["s"]), -date.fromisoformat(x["d"]).toordinal()))
    out = {"cos": cos, "fd": fd, "kinds": KIND_NAMES}
    # headlines naming each company: titles and links only (the store never keeps article text); the public copy
    # drops Finnhub's and every company tag (headlines_view.public_safe), so it has none per company
    hl = {}
    for h in ((headlines or {}).get("items") or {}).values():
        if public:
            h = public_safe(h)
            if h is None:
                continue
        for t in h.get("tickers") or []:
            if t in companies:
                hl.setdefault(t, []).append({"d": str(h.get("published", ""))[:10], "title": tidy(h.get("title", "")),
                                             "source": h.get("source", ""), "link": h.get("link", "")})
    for t in hl:
        hl[t] = sorted(hl[t], key=lambda x: x["d"], reverse=True)[:HEADLINES_EACH]
    out["hl"] = hl
    if not public:   # Tiingo and Finnhub prices: personal use only, so never on the public copy
        px = {}
        for t, days in ((prices or {}).get("closes") or {}).items():
            if t not in companies or not days:
                continue
            ds = sorted(days)
            px[t] = {"d": ds, "o": [r4(days[d].get("o")) for d in ds], "h": [r4(days[d].get("h")) for d in ds],
                     "l": [r4(days[d].get("l")) for d in ds], "c": [r4(days[d]["c"]) for d in ds],
                     "pc_last": r4(days[ds[-1]].get("pc")),
                     "split": {d: days[d]["split"] for d in ds if days[d].get("split")}}
        out["px"] = px
        # paper predictions (research only, never public): each company's calls, newest first, with the rules behind them
        pp = {}
        for r in paper or []:
            if r.get("ticker") in companies:
                pp.setdefault(r["ticker"], []).append({
                    "made": str(r.get("made_at", ""))[:10], "basis_day": r.get("basis_day"), "close": r.get("basis_close"),
                    "call": r.get("call"), "horizons": r.get("horizons", []),
                    "reasons": [{"title": TITLES.get(x.get("rule"), x.get("rule")), "d": x.get("date"), "way": x.get("way")} for x in r.get("reasons", [])]})
        for t in pp:
            pp[t] = sorted(pp[t], key=lambda x: (x["made"], x["basis_day"] or ""), reverse=True)[:30]
        out["pp"] = pp
    return out


def render(data):
    """The Workspace section: the empty layout plus the data block the JavaScript draws from."""
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    return f'''
  <div class="sec-h ws-h" id="workspace"><h2>Workspace</h2><p>One company at a glance: its price, its findings on the dates
    they happened, and its panels. ↑ and ↓ move through the watchlist.</p></div>
  <script type="application/json" id="wsData">{blob}</script>
  <div class="ws">
    <header class="ws-bar" aria-live="polite">
      <div class="ws-id"><b class="ws-tk" id="wsTk"></b><span class="ws-name" id="wsName"></span><span class="ws-sec" id="wsSec"></span></div>
      <div class="ws-px" id="wsPx"></div>
      <span class="ws-spider" title="A check is running: open Live crawl"><button type="button" class="ws-spider-btn" data-tab-go="crawl">
        <span class="ws-spider-dot" aria-hidden="true"></span>Crawling…</button></span>
      <button type="button" class="ws-own" id="wsOwn" title="Open this company in its own window">Own window</button>
    </header>
    <div class="ws-grid">
      <nav class="ws-list" id="wsList" aria-label="Watchlist"></nav>
      <section class="ws-main" aria-label="Price and panels">
        <div class="ws-tools">
          <div class="ws-seg" id="wsRange" role="group" aria-label="Range"><button data-r="1M">1M</button><button data-r="3M">3M</button>
            <button data-r="6M">6M</button><button data-r="1Y">1Y</button><button data-r="All">All</button></div>
          <div class="ws-seg" id="wsMode" role="group" aria-label="Chart type"><button data-m="candles">Candles</button><button data-m="line">Line</button></div>
          <div class="ws-read" id="wsRead" aria-live="off"></div>
        </div>
        <div class="ws-chart" id="wsChart"></div>
        <p class="ws-sr" id="wsSum" aria-live="polite"></p>
        <p class="ws-note" id="wsNote"></p>
        <div class="ws-tabs" id="wsTabs" role="tablist" aria-label="About this company"></div>
        <div class="ws-panels" id="wsPanels" role="tabpanel"></div>
      </section>
      <aside class="ws-rail" aria-label="Findings"><h3 class="ws-rail-h" id="wsRailH">Findings</h3><div id="wsRail"></div></aside>
    </div>
  </div>'''


CSS = r"""
  /* ---- Workspace (dashboard/workspace.py) ---- */
  .ws { border:1px solid var(--line); border-radius:var(--r); background:var(--bg); overflow:hidden; }
  .ws-h p { max-width:70ch; }
  /* on the Workspace tab the page is the workspace: no big headline, no section title, the grid fills the screen */
  html[data-tab="ws"]:not([data-layout="page"]) .ws-h { display:none; }
  html[data-tab="ws"]:not([data-layout="page"]) .ws { margin-top:14px; }
  html[data-tab="ws"]:not([data-layout="page"]) .ws-grid { height:calc(100vh - 250px); min-height:560px; }
  html[data-tab="ws"]:not([data-layout="page"]) .ws-list, html[data-tab="ws"]:not([data-layout="page"]) .ws-rail { max-height:none; }
  html[data-tab="ws"]:not([data-layout="page"]) .ws-main { overflow:auto; }
  .ws-bar { display:flex; align-items:center; gap:18px; flex-wrap:wrap; padding:10px 14px; background:var(--card); border-bottom:1px solid var(--line); }
  .ws-id { display:flex; align-items:baseline; gap:10px; min-width:0; }
  .ws-tk { font:800 22px/1 var(--sans); letter-spacing:-.02em; }
  .ws-name { color:var(--text); font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:34ch; }
  .ws-sec { color:var(--faint); font-size:12.5px; }
  .ws-px { display:flex; align-items:baseline; gap:10px; font-variant-numeric:tabular-nums; }
  .ws-px b { font-size:18px; }
  .ws-px small { color:var(--faint); }
  .ws-up { color:var(--up); } .ws-down { color:var(--down); }
  .ws-spider { display:none; }
  html[data-running="1"] .ws-spider { display:inline-flex; }
  .ws-spider-btn { display:inline-flex; align-items:center; gap:7px; background:none; border:1px solid var(--line2); color:var(--text);
                   border-radius:999px; padding:3px 11px; font:600 12.5px var(--sans); cursor:pointer; }
  .ws-spider-dot { width:8px; height:8px; border-radius:50%; background:var(--spider); box-shadow:0 0 8px var(--spider); animation:ws-pulse 1.2s ease-in-out infinite; }
  @keyframes ws-pulse { 50% { opacity:.35; } }
  @media (prefers-reduced-motion:reduce) { .ws-spider-dot { animation:none; } }
  .ws-own { margin-left:auto; background:none; border:1px solid var(--line2); color:var(--dim); border-radius:6px; padding:4px 11px; font:600 12.5px var(--sans); cursor:pointer; }
  .ws-own:hover, .ws-spider-btn:hover { color:var(--text); border-color:var(--text); }
  .ws-grid { display:grid; grid-template-columns:236px minmax(0, 1fr) 320px; min-height:560px; }
  .ws-list { border-right:1px solid var(--line); background:var(--card); overflow:auto; max-height:calc(100vh - 140px); position:sticky; top:0; }
  .ws-row { display:grid; grid-template-columns:50px 1fr auto auto; gap:8px; align-items:baseline; width:100%; padding:7px 12px; border:0;
            border-bottom:1px solid var(--line); background:none; color:var(--text); font:13px var(--sans); text-align:left; cursor:pointer; font-variant-numeric:tabular-nums; }
  .ws-row b { font-weight:700; }
  .ws-row:hover { background:var(--card2); }
  .ws-row[aria-current="true"] { background:var(--card2); box-shadow:inset 3px 0 0 var(--lit); }
  .ws-row .ws-ch { font-size:12px; text-align:right; }
  .ws-row .ws-last { color:var(--dim); font-size:12px; text-align:right; }
  .ws-row .ws-n { font-size:11px; padding:0 6px; border-radius:9px; background:var(--line); color:var(--dim); }
  .ws-row .ws-n.hi { background:color-mix(in srgb, var(--lit) 22%, transparent); color:var(--lit); }
  .ws-row[hidden] { display:none; }
  .ws-row .ws-tm { display:none; }   /* sector, dot and count: shown only in the Pixel terminal (dashboard/terminal.py) */
  .ws-main { min-width:0; padding:10px 14px 14px; }
  .ws-tools { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:6px; }
  .ws-seg { display:inline-flex; border:1px solid var(--line); border-radius:6px; overflow:hidden; }
  .ws-seg button { background:none; border:0; border-right:1px solid var(--line); color:var(--dim); padding:3px 10px; font:600 12px var(--sans); cursor:pointer; }
  .ws-seg button:last-child { border-right:0; }
  .ws-seg[hidden] { display:none; }
  .ws-seg button[aria-pressed="true"] { background:var(--card2); color:var(--text); }
  .ws-read { margin-left:auto; color:var(--dim); font-size:12.5px; font-variant-numeric:tabular-nums; white-space:nowrap; }
  .ws-read b { color:var(--text); font-weight:600; }
  .ws-chart { position:relative; height:420px; }
  .ws-chart .u-over { cursor:crosshair; }
  .ws-chart.ws-chart-tl { height:140px; }
  .ws-none { color:var(--dim); padding:30px 6px; margin:0; }
  /* read by screen readers, not shown: the chart in words */
  .ws-sr { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap; border:0; }
  .ws-note { color:var(--faint); font-size:12px; margin:6px 0 0; }
  .ws-flag { position:absolute; bottom:4px; transform:translateX(-50%); min-width:17px; height:17px; padding:0 4px; border-radius:4px;
             background:var(--card2); border:1px solid var(--line2); color:var(--dim); font:700 10px/15px var(--sans); text-align:center; cursor:pointer; z-index:5; }
  .ws-flag.hi { border-color:var(--lit); color:var(--lit); }
  .ws-flag:hover, .ws-flag:focus-visible { background:var(--text); color:var(--bg); border-color:var(--text); }
  .ws-split { position:absolute; top:2px; transform:translateX(-50%); font:600 10.5px var(--sans); color:var(--faint); pointer-events:none; white-space:nowrap; }
  .ws-tip { position:absolute; z-index:6; max-width:280px; background:var(--card); border:1px solid var(--line2); border-radius:6px; padding:7px 9px;
            font-size:12.5px; color:var(--text); pointer-events:none; box-shadow:0 6px 20px var(--shadow, rgba(0,0,0,.4)); }
  .ws-tip small { color:var(--faint); display:block; }
  .ws-tabs { display:flex; flex-wrap:wrap; gap:2px; margin-top:14px; border-bottom:1px solid var(--line); }
  .ws-tabs button { background:none; border:0; border-bottom:2px solid transparent; color:var(--dim); padding:7px 11px; font:600 13px var(--sans);
                    cursor:pointer; white-space:nowrap; margin-bottom:-1px; }
  .ws-tabs button:hover { color:var(--text); }
  .ws-tabs button[aria-selected="true"] { color:var(--text); border-bottom-color:var(--lit); }
  .ws-tabs button small { color:var(--faint); font-weight:500; margin-left:4px; }
  .ws-panels { padding-top:10px; }
  .ws-panels .dd-close, .ws-panels .dd-own, .ws-panels .dd-head { display:none; }
  .ws-panels .dd-grid { grid-template-columns:1fr; }
  .ws-panels [data-ws][hidden] { display:none; }
  .ws-hl { list-style:none; margin:0; padding:0; }
  .ws-hl li { display:grid; grid-template-columns:92px 1fr; gap:10px; padding:7px 2px; border-bottom:1px solid var(--line); font-size:13.5px; }
  .ws-hl time, .ws-hl small { color:var(--faint); font-size:12px; }
  .ws-hl a { color:var(--text); text-decoration:none; } .ws-hl a:hover { text-decoration:underline; }
  .ws-pp { width:100%; border-collapse:collapse; font-size:13px; font-variant-numeric:tabular-nums; }
  .ws-pp th { text-align:left; color:var(--faint); font-weight:500; padding:5px 8px; border-bottom:1px solid var(--line); }
  .ws-pp td { padding:6px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
  .ws-pp .up { color:var(--up); } .ws-pp .down { color:var(--down); } .ws-pp .none { color:var(--dim); }
  .ws-muted { color:var(--dim); font-size:13px; }
  .ws-rail { border-left:1px solid var(--line); background:var(--card); overflow:auto; max-height:calc(100vh - 140px); position:sticky; top:0; }
  .ws-rail-h { margin:0; padding:10px 14px; font-size:14px; border-bottom:1px solid var(--line); }
  .ws-fd { padding:10px 14px; border-bottom:1px solid var(--line); cursor:pointer; }
  .ws-fd:hover { background:var(--card2); }
  .ws-fd.lit { background:color-mix(in srgb, var(--lit) 10%, var(--card)); box-shadow:inset 3px 0 0 var(--lit); }
  .ws-fd header { display:flex; gap:8px; align-items:baseline; flex-wrap:wrap; font-size:12px; color:var(--faint); }
  .ws-s { font-size:11px; font-weight:600; padding:0 6px; border-radius:9px; background:var(--line); color:var(--dim); }
  .ws-s.high { background:color-mix(in srgb, var(--lit) 22%, transparent); color:var(--lit); }
  .ws-fd p { margin:5px 0; font-size:13.5px; line-height:1.4; }
  .ws-fd dl { display:grid; grid-template-columns:auto 1fr; gap:1px 10px; margin:4px 0; font-size:12px; }
  .ws-fd dt { color:var(--faint); } .ws-fd dd { margin:0; color:var(--dim); font-variant-numeric:tabular-nums; }
  .ws-fd footer { display:flex; justify-content:space-between; gap:8px; font-size:12px; color:var(--faint); }
  .ws-fd footer a { color:var(--dim); }
  .ws-empty { color:var(--dim); padding:14px; margin:0; }
  @media (max-width:1100px) { .ws-grid { grid-template-columns:170px minmax(0, 1fr); } .ws-rail { grid-column:1 / -1; border-left:0; border-top:1px solid var(--line); max-height:none; position:static; } }
  @media (max-width:700px) { .ws-grid { grid-template-columns:1fr; } .ws-list { max-height:220px; position:static; border-right:0; } }
"""

# the Workspace in the browser. Reads #wsData; uses the page's openDeepWindow, sectorOk and showTab when present.
JS = r"""
  // ---- Workspace: one company at a glance (dashboard/workspace.py) ----
  (() => {
    const dataEl = document.getElementById("wsData");
    if (!dataEl) return;
    const D = JSON.parse(dataEl.textContent);
    window.wsD = D;   // the Pixel terminal's chart (dashboard/terminal.py) reads the same data instead of parsing it again
    const upCol = () => cssVar("--up") || "#2bb3a3", downCol = () => cssVar("--down") || "#f0703c";   // from the theme
    const $ = id => document.getElementById(id);
    const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const cssVar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const nice = d => { const [y, m, dd] = d.split("-"); return `${MONTHS[+m - 1]} ${+dd}, ${y}`; };
    const tsOf = d => Date.parse(d + "T00:00:00Z") / 1000;   // a day as uPlot time (seconds, UTC midnight)
    const dayOf = ts => new Date(ts * 1000).toISOString().slice(0, 10);
    const money = v => v == null ? "–" : v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

    // what you chose last time (this browser only)
    const SAVE = "crawler.workspace";
    const st = Object.assign({ t: null, range: "6M", mode: "candles", tab: "overview" }, (() => { try { return JSON.parse(localStorage.getItem(SAVE) || "{}"); } catch (e) { return {}; } })());
    const save = () => { try { localStorage.setItem(SAVE, JSON.stringify(st)); } catch (e) {} };
    const byT = Object.fromEntries(D.cos.map(c => [c.t, c]));
    const fromHash = () => { const m = location.hash.match(/^#(?:ws|company)\/([^/]+)/); return m && byT[decodeURIComponent(m[1])] ? decodeURIComponent(m[1]) : null; };
    st.t = fromHash() || st.t;   // a link like #ws/NVDA opens that company
    if (!byT[st.t]) st.t = D.cos.length ? D.cos[0].t : null;
    addEventListener("hashchange", () => { const t = fromHash(); if (t && t !== st.t) select(t, true); });

    // ---- the daily change: the last saved close against the close the day before it ----
    function change(t) {
      const p = D.px && D.px[t]; if (!p || !p.c.length) return null;
      const n = p.c.length, last = p.c[n - 1], prev = p.pc_last != null ? p.pc_last : (n > 1 ? p.c[n - 2] : null);
      if (prev == null || !prev) return { last, day: p.d[n - 1] };
      return { last, day: p.d[n - 1], diff: last - prev, pct: (last - prev) / prev * 100 };
    }
    const chText = ch => ch && ch.diff != null ? `<span class="${ch.diff >= 0 ? "ws-up" : "ws-down"}">${ch.diff >= 0 ? "▲" : "▼"} ${Math.abs(ch.pct).toFixed(1)}%</span>` : "";

    // ---- watchlist ----
    const list = $("wsList");
    list.innerHTML = D.cos.map((c, i) => {
      const ch = change(c.t), n = c.high + c.medium + c.low, top = c.high ? "high" : c.medium ? "medium" : c.low ? "low" : "";
      // data-i (this order) and data-n (all findings) let the Pixel terminal sort the rows; the .ws-tm parts show only there
      return `<button type="button" class="ws-row" tabindex="-1" data-t="${esc(c.t)}" data-s="${esc(c.sector)}" data-i="${i}" data-n="${n}" title="${esc(c.name)}${top ? ` · strongest finding: ${top}` : ""}">
        <i class="ws-tm ws-dot ${top}" aria-hidden="true"></i><b>${esc(c.t)}</b><span class="ws-tm ws-sec2">${esc(c.sector)}</span><span class="ws-last">${ch ? money(ch.last) : ""}</span><span class="ws-ch">${chText(ch)}</span>${c.high ? `<span class="ws-n hi" title="${c.high} high-strength findings">${c.high}</span>` : c.medium ? `<span class="ws-n" title="${c.medium} medium findings">${c.medium}</span>` : "<span></span>"}<span class="ws-tm ws-tot">${n || ""}</span></button>`;
    }).join("");
    const rows = () => [...list.querySelectorAll(".ws-row")];
    const shownRows = () => rows().filter(r => !r.hidden);
    list.addEventListener("click", ev => { const r = ev.target.closest(".ws-row"); if (r) select(r.dataset.t, true); });
    list.addEventListener("keydown", ev => {
      if (!["ArrowDown", "ArrowUp", "j", "k"].includes(ev.key)) return;
      ev.preventDefault(); step(ev.key === "ArrowDown" || ev.key === "j" ? 1 : -1);
    });
    function step(dir) {
      const s = shownRows(), i = s.findIndex(r => r.dataset.t === st.t);
      const next = s[Math.max(0, Math.min(s.length - 1, (i < 0 ? 0 : i + dir)))];
      if (next) { select(next.dataset.t, true); next.focus(); }
    }
    // the page's sector filter (and "pinned") applies to the watchlist too
    window.wsFilter = () => {
      rows().forEach(r => r.hidden = typeof sectorOk === "function" && !sectorOk(r.dataset.s, r.dataset.t));
      const s = shownRows();
      if (s.length && !s.some(r => r.dataset.t === st.t)) select(s[0].dataset.t, false);
    };
    // j / k anywhere on the Workspace (not while typing)
    document.addEventListener("keydown", ev => {
      if (!document.querySelector('.blk[data-blk="ws"].cur') || ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (ev.target.closest && ev.target.closest("input, textarea, select, [contenteditable]")) return;
      if ((ev.key === "j" || ev.key === "k") && !list.contains(ev.target)) { ev.preventDefault(); step(ev.key === "j" ? 1 : -1); }
    });

    // ---- one company ----
    window.wsSelect = t => { if (byT[t] && t !== st.t) select(t, false); };   // the company page (dashboard/static/site.js) picks the company
    function select(t, user) {
      if (!byT[t]) return;
      st.t = t; save();
      rows().forEach(r => { const on = r.dataset.t === t; r.setAttribute("aria-current", on ? "true" : "false"); r.tabIndex = on ? 0 : -1; });   // Tab lands on the chosen row; arrows move
      const c = byT[t], ch = change(t);
      $("wsTk").textContent = t; $("wsName").textContent = c.name; $("wsSec").textContent = c.sector;
      $("wsPx").innerHTML = ch ? `<b>${money(ch.last)}</b>${ch.diff != null ? `<span class="${ch.diff >= 0 ? "ws-up" : "ws-down"}">${ch.diff >= 0 ? "▲ +" : "▼ −"}${money(Math.abs(ch.diff))} (${Math.abs(ch.pct).toFixed(1)}%)</span>` : ""}<small>close ${nice(ch.day)}</small>`
                               : `<small>${D.px ? "No prices saved yet" : ""}</small>`;
      rail(t); panels(t); chart(t);
      dispatchEvent(new CustomEvent("ws:select", { detail: t }));   // the Pixel terminal's chart follows
      // keep the chosen row in view inside the watchlist (without scrolling the page itself)
      const r = list.querySelector(`.ws-row[data-t="${CSS.escape(t)}"]`);
      if (r && (r.offsetTop < list.scrollTop || r.offsetTop + r.offsetHeight > list.scrollTop + list.clientHeight)) list.scrollTop = r.offsetTop - list.clientHeight / 3;
      // the address names the company, so a bookmark or a reload comes back to it (only while the Workspace is open)
      // (a pick inside the Workspace goes through the address, so the company page's header follows it too)
      const want = "#company/" + encodeURIComponent(t);
      if (user && location.hash.startsWith("#company/") && !location.hash.startsWith(want)) location.hash = want;
      else if (location.hash.startsWith("#ws")) history.replaceState(null, "", want);
    }
    $("wsOwn").addEventListener("click", () => { if (window.openDeepWindow) openDeepWindow(st.t); });
    document.querySelectorAll("[data-tab-go]").forEach(b => b.addEventListener("click", () => window.showTab && showTab(b.dataset.tabGo)));

    // ---- findings rail ----
    function rail(t) {
      const fs = D.fd[t] || [];
      $("wsRailH").textContent = fs.length ? `Findings ${fs.length}` : "Findings";
      $("wsRail").innerHTML = fs.length ? fs.map((f, i) => `<article class="ws-fd" data-i="${i}" data-d="${f.d}" tabindex="0">
          <header><span class="ws-s ${f.s}">${f.s}</span><time>${nice(f.d)}</time><span>${esc(f.title)}</span></header>
          <p>${esc(f.text)}</p>
          ${f.nums.length ? `<dl>${f.nums.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` : ""}
          <footer>${f.link ? `<a href="${esc(f.link)}" target="_blank" rel="noopener">Source</a>` : "<span></span>"}<small title="${esc(f.why)}">${esc(D.kinds[f.k] || "")}</small></footer>
        </article>`).join("") : `<p class="ws-empty">No findings for ${esc(t)} yet.</p>`;
    }
    $("wsRail").addEventListener("click", ev => {
      if (ev.target.closest("a")) return;
      const card = ev.target.closest(".ws-fd"); if (card) light(card.dataset.d, true);
    });
    function light(d, fromRail) {   // a finding's date: highlight its cards, and point the chart at it
      document.querySelectorAll("#wsRail .ws-fd").forEach(c => c.classList.toggle("lit", c.dataset.d === d));
      const first = document.querySelector(`#wsRail .ws-fd[data-d="${d}"]`);
      if (first && !fromRail) first.scrollIntoView({ block: "nearest", behavior: "smooth" });
      if (fromRail && plot) {
        const ts = tsOf(d), [x0, x1] = [plot.scales.x.min, plot.scales.x.max];
        if (ts < x0 || ts > x1) { st.range = "All"; save(); setRange(); }
        plot.setCursor({ left: plot.valToPos(ts, "x"), top: plot.bbox.height / devicePixelRatio / 2 });
      }
    }

    // ---- the tabs under the chart: the company's deep-dive blocks, one tab at a time, plus its headlines and, on
    // the private page, one more tab (PAPER_JS). Its findings aren't repeated here: they're in the rail.
    const TABS = [["overview", "Overview"], ["numbers", "Numbers"], ["insiders", "Insiders"], ["owners", "Owners"], ["news", "News"],
                  ["headlines", "Headlines"], ["shorts", "Short data"], ["filings", "Filings"], ["paper", "Paper"]];
    function panels(t) {
      const tpl = document.getElementById("dd-" + t), box = $("wsPanels");
      box.innerHTML = "";
      if (tpl) box.appendChild(tpl.content.cloneNode(true));
      box.querySelectorAll('[data-ws="findings"]').forEach(b => b.remove());
      const hl = (D.hl || {})[t] || [];
      const hlBox = document.createElement("div"); hlBox.dataset.ws = "headlines"; hlBox.className = "dd-b";
      hlBox.innerHTML = hl.length ? `<h4>Headlines <small>titles and links only, newest first</small></h4><ul class="ws-hl">${hl.map(h =>
          `<li><time>${h.d ? nice(h.d) : ""}</time><span><a href="${esc(h.link)}" target="_blank" rel="noopener">${esc(h.title)}</a> <small>${esc(h.source)}</small></span></li>`).join("")}</ul>`
        : `<h4>Headlines</h4><p class="ws-muted">No headlines naming ${esc(t)} saved${D.px ? "" : " on this copy of the page"}.</p>`;
      (box.querySelector(".dd-grid") || box).appendChild(hlBox);
      if (D.pp && window.wsPaperBox) (box.querySelector(".dd-grid") || box).appendChild(wsPaperBox(t, D, { esc, nice, money }));   // private page only
      const have = new Set([...box.querySelectorAll("[data-ws]")].map(b => b.dataset.ws));
      const tabs = TABS.filter(([k]) => have.has(k));
      if (!tabs.some(([k]) => k === st.tab)) st.tab = tabs.length ? tabs[0][0] : null;
      const count = k => k === "headlines" ? hl.length : k === "paper" ? ((D.pp || {})[t] || []).length : 0;   // D.pp: private only
      $("wsTabs").innerHTML = tabs.map(([k, name]) => `<button type="button" role="tab" data-k="${k}" aria-selected="${k === st.tab}" tabindex="${k === st.tab ? 0 : -1}">${name}${count(k) ? `<small>${count(k)}</small>` : ""}</button>`).join("");
      showPanel();
    }
    function showPanel() {
      $("wsPanels").querySelectorAll("[data-ws]").forEach(b => b.hidden = b.dataset.ws !== st.tab);
      $("wsTabs").querySelectorAll("button").forEach(b => { const on = b.dataset.k === st.tab; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; });
    }
    $("wsTabs").addEventListener("click", ev => { const b = ev.target.closest("button"); if (b) { st.tab = b.dataset.k; save(); showPanel(); } });
    $("wsTabs").addEventListener("keydown", ev => {   // ← and → move between the tabs
      if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
      const bs = [...$("wsTabs").querySelectorAll("button")], i = bs.findIndex(b => b.dataset.k === st.tab);
      const n = bs[(i + (ev.key === "ArrowRight" ? 1 : -1) + bs.length) % bs.length];
      if (n) { ev.preventDefault(); st.tab = n.dataset.k; save(); showPanel(); n.focus(); }
    });

    // ---- the price chart (uPlot) ----
    let plot = null, px = null, xs = [], flagEls = [], tip = null, sumTimer = null;
    const RANGE_DAYS = { "1M": 31, "3M": 92, "6M": 183, "1Y": 366 };
    // the chart in words, for screen readers: the visible days' first and last close, change, low, high, flags
    function summarize() {
      const el = $("wsSum"); if (!el) return;
      if (!plot || !px) { el.textContent = ""; return; }
      const [a, b] = [plot.scales.x.min, plot.scales.x.max];
      const idx = xs.map((x, i) => i).filter(i => xs[i] >= a && xs[i] <= b);
      if (!idx.length) { el.textContent = ""; return; }
      const i0 = idx[0], i1 = idx[idx.length - 1], first = px.c[i0], last = px.c[i1];
      const lows = idx.map(i => px.l[i] != null ? px.l[i] : px.c[i]), highs = idx.map(i => px.h[i] != null ? px.h[i] : px.c[i]);
      const flagged = new Set((D.fd[st.t] || []).map(f => f.d).filter(d => d >= px.d[i0] && d <= px.d[i1])).size;
      const pct = first ? (last - first) / first * 100 : 0;
      el.textContent = `${st.t} daily prices, ${nice(px.d[i0])} to ${nice(px.d[i1])}: from ${money(first)} to ${money(last)} `
        + `(${pct >= 0 ? "+" : "−"}${Math.abs(pct).toFixed(1)}%); low ${money(Math.min(...lows))}, high ${money(Math.max(...highs))}; `
        + `${flagged} date${flagged === 1 ? "" : "s"} with findings (listed under Findings).`;
    }

    function setRange() {
      document.querySelectorAll("#wsRange button").forEach(b => b.setAttribute("aria-pressed", b.dataset.r === st.range));
      if (!plot || !xs.length) return;
      const max = xs[xs.length - 1], days = RANGE_DAYS[st.range];
      plot.setScale("x", { min: days ? Math.max(xs[0], max - days * 86400) : xs[0], max: max + 86400 / 2 });   // the setScale hook updates the summary once the chart has settled
    }
    document.querySelectorAll("#wsRange button").forEach(b => b.addEventListener("click", () => { st.range = b.dataset.r; save(); setRange(); }));
    document.querySelectorAll("#wsMode button").forEach(b => b.addEventListener("click", () => { st.mode = b.dataset.m; save(); chart(st.t); }));

    // the price scale follows what's on screen: uPlot gives the lowest and highest value of the visible days across
    // the series, and two invisible series (each day's low and high) make that the candles' range, not just the closes
    const yRange = (u, lo, hi) => {
      if (lo == null || hi == null) return [0, 1];
      const pad = (hi - lo) * 0.08 || hi * 0.02 || 1;
      return [lo - pad * 1.6, hi + pad];   // a little more room at the bottom for the flags
    };

    function drawCandles(u) {
      if (st.mode !== "candles") return;
      const ctx = u.ctx, dpr = devicePixelRatio;
      const [a, b] = [u.scales.x.min, u.scales.x.max];
      const vis = xs.filter(x => x >= a && x <= b).length || 1;
      const w = Math.max(1 * dpr, Math.min(11 * dpr, u.bbox.width / vis * 0.62));
      const UP = upCol(), DOWN = downCol();
      ctx.save();
      ctx.beginPath(); ctx.rect(u.bbox.left, u.bbox.top, u.bbox.width, u.bbox.height); ctx.clip();
      for (let i = 0; i < xs.length; i++) {
        if (xs[i] < a - 86400 || xs[i] > b + 86400) continue;
        const c = px.c[i], o = px.o[i] != null ? px.o[i] : c, h = px.h[i] != null ? px.h[i] : Math.max(o, c), l = px.l[i] != null ? px.l[i] : Math.min(o, c);
        const x = u.valToPos(xs[i], "x", true), col = c >= o ? UP : DOWN;
        ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = Math.max(1, dpr);
        ctx.beginPath(); ctx.moveTo(Math.round(x) + .5, u.valToPos(h, "y", true)); ctx.lineTo(Math.round(x) + .5, u.valToPos(l, "y", true)); ctx.stroke();
        const yo = u.valToPos(o, "y", true), yc = u.valToPos(c, "y", true);
        ctx.fillRect(x - w / 2, Math.min(yo, yc), w, Math.max(Math.abs(yc - yo), dpr));
      }
      ctx.restore();
    }

    // flags: one per finding date, as small buttons laid over the chart (so they can be hovered, clicked and tabbed to)
    function placeFlags(u) {
      const [a, b] = [u.scales.x.min, u.scales.x.max];
      const rowEnd = [];   // flags too close to the one before go up a row, so none hides another
      flagEls.slice().sort((p, q) => p.dataset.ts - q.dataset.ts).forEach(f => {
        const ts = +f.dataset.ts, on = ts >= a && ts <= b;
        f.style.display = on ? "" : "none";
        if (!on) return;
        const x = u.valToPos(ts, "x");
        f.style.left = x + "px";
        if (f.classList.contains("ws-split")) return;
        let row = 0;
        while (row < 2 && rowEnd[row] != null && x - rowEnd[row] < 22) row++;   // at most three rows
        rowEnd[row] = x;
        f.style.bottom = (4 + row * 21) + "px";
      });
    }
    function makeFlags(u, t) {
      const fs = D.fd[t] || [], days = {};
      fs.forEach(f => (days[f.d] = days[f.d] || []).push(f));
      flagEls = Object.entries(days).map(([d, items]) => {
        const el = document.createElement("button");
        el.type = "button"; el.tabIndex = -1;   // mouse only: the same findings are in the rail, which the keyboard reaches
        el.className = "ws-flag" + (items.some(f => f.s === "high") ? " hi" : "");
        el.dataset.ts = tsOf(d); el.dataset.d = d;
        el.textContent = items.length > 1 ? items.length : items[0].k;
        el.setAttribute("aria-label", `${nice(d)}: ${items.map(f => f.s + " " + f.title).join("; ")}`);
        el.addEventListener("mouseenter", () => showTip(el, d, items));
        el.addEventListener("focus", () => showTip(el, d, items));
        el.addEventListener("mouseleave", hideTip); el.addEventListener("blur", hideTip);
        el.addEventListener("click", ev => { ev.stopPropagation(); light(d, false); });
        u.over.appendChild(el);
        return el;
      });
      // split days: a label so the jump isn't read as a move
      Object.entries((px && px.split) || {}).forEach(([d, f]) => {
        const el = document.createElement("span");
        el.className = "ws-flag-split ws-split"; el.dataset.ts = tsOf(d);
        el.textContent = `${f >= 1 ? `${+f}-for-1` : `1-for-${+(1 / f).toFixed(2)}`} split`;
        u.over.appendChild(el); flagEls.push(el);
      });
    }
    function showTip(el, d, items) {
      hideTip();
      tip = document.createElement("div"); tip.className = "ws-tip";
      tip.innerHTML = `<small>${nice(d)}</small>` + items.map(f => `<div><b>${esc(f.s)}</b> · ${esc(f.text)}</div>`).join("");
      $("wsChart").appendChild(tip);
      const box = $("wsChart").getBoundingClientRect(), r = el.getBoundingClientRect();
      tip.style.left = Math.min(box.width - 290, Math.max(0, r.left - box.left - 20)) + "px";
      tip.style.bottom = (box.bottom - r.top + 6) + "px";
    }
    function hideTip() { if (tip) { tip.remove(); tip = null; } }

    function readout(u) {
      const i = u.cursor.idx, el = $("wsRead");
      if (i == null || !px) { el.innerHTML = ""; return; }
      const prev = i > 0 ? px.c[i - 1] : null, c = px.c[i];
      const ch = prev ? `<span class="${c >= prev ? "ws-up" : "ws-down"}">${c >= prev ? "+" : "−"}${Math.abs((c - prev) / prev * 100).toFixed(2)}%</span>` : "";
      el.innerHTML = `${nice(px.d[i])} &nbsp;O <b>${money(px.o[i])}</b> H <b>${money(px.h[i])}</b> L <b>${money(px.l[i])}</b> C <b>${money(c)}</b> ${ch}`;
    }

    // a split (marked on the first day at the new price) makes every earlier price look N times higher. For the
    // chart only, days before a split are divided by its factor, so the line compares like with like; the saved
    // prices never change, and the note under the chart says which split was adjusted for.
    function splitAdjusted(p) {
      const splits = Object.entries(p.split || {}).filter(([, f]) => f && f !== 1);
      if (!splits.length) return { ...p, adjusted: [] };
      const div = p.d.map(d => splits.reduce((m, [day, f]) => d < day ? m * f : m, 1));
      const by = arr => arr.map((v, i) => v == null ? null : v / div[i]);
      return { ...p, o: by(p.o), h: by(p.h), l: by(p.l), c: by(p.c), adjusted: splits };
    }

    // no prices (the public copy, or none saved yet): the findings alone, flagged on a time axis from a month before
    // the first to today, so when things happened is still visible. Nothing is drawn where a price would be.
    function timeline(t, box, note) {
      const fs = D.fd[t], days = fs.map(f => tsOf(f.d));
      const end = Math.floor(Date.now() / 86400000) * 86400, start = Math.min(...days) - 31 * 86400;
      xs = []; for (let x = start; x <= end; x += 86400) xs.push(x);
      const axis = cssVar("--dim") || "#93a4b3", grid = cssVar("--line") || "#2a3a4a";
      box.classList.add("ws-chart-tl");
      $("wsMode").hidden = true;   // candles or a line mean nothing without prices
      plot = new uPlot({
        width: Math.max(300, box.clientWidth), height: 130,
        scales: { x: { time: true }, y: { range: [0, 1] } },
        series: [{}, { stroke: "transparent", points: { show: false } }],
        axes: [{ stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, font: `11px ${cssVar("--sans") || "system-ui"}` }, { show: false }],
        cursor: { drag: { x: true, y: false, setScale: true }, points: { show: false }, y: false }, legend: { show: false },
        hooks: { draw: [placeFlags], setScale: [placeFlags] },
      }, [xs, xs.map(() => null)], box);
      makeFlags(plot, t); placeFlags(plot); requestAnimationFrame(() => plot && placeFlags(plot));
      plot.over.addEventListener("dblclick", () => setTimeout(() => plot && plot.setScale("x", { min: xs[0], max: xs[xs.length - 1] }), 0));
      $("wsRead").innerHTML = "";
      $("wsSum").textContent = `${t}: ${fs.length} finding${fs.length === 1 ? "" : "s"} between ${nice(dayOf(Math.min(...days)))} and ${nice(dayOf(Math.max(...days)))}, listed under Findings.`;
      note.textContent = (D.px ? `No prices saved for ${t} yet: they fill in from the next check. ` : "No prices on this copy of the page. ")
        + "Each flag is a finding on the day it's dated; hover to read it, click to find it on the right.";
    }

    function chart(t) {
      const box = $("wsChart"), note = $("wsNote");
      if (plot) { plot.destroy(); plot = null; }
      box.innerHTML = ""; hideTip(); flagEls = []; box.classList.remove("ws-chart-tl"); $("wsMode").hidden = false;
      box.removeAttribute("aria-hidden");
      document.querySelectorAll("#wsMode button").forEach(b => b.setAttribute("aria-pressed", b.dataset.m === st.mode));
      px = D.px && D.px[t] ? splitAdjusted(D.px[t]) : null;
      if ((!px || px.d.length < 2) && typeof uPlot !== "undefined" && (D.fd[t] || []).length) return timeline(t, box, note);
      if (!px || px.d.length < 2 || typeof uPlot === "undefined") {
        const fs = D.fd[t] || [];
        box.innerHTML = `<p class="ws-none">${!D.px ? "No prices on this copy of the page." : `No prices saved for ${esc(t)} yet: they fill in from the next check.`}</p>`;
        note.textContent = fs.length ? `Findings, newest first: ${[...fs].sort((a, b) => b.d.localeCompare(a.d)).map(f => nice(f.d)).join(" · ")}` : "";
        $("wsRead").innerHTML = ""; summarize();
        return;
      }
      xs = px.d.map(tsOf);
      const grid = cssVar("--line") || "#2a3a4a", axis = cssVar("--dim") || "#93a4b3";
      const opts = {
        width: Math.max(300, box.clientWidth), height: box.clientHeight || 360,
        scales: { x: { time: true }, y: { auto: true, range: yRange } },
        series: [{}, { label: "Close", stroke: st.mode === "line" ? cssVar("--text") || "#e9eef3" : "transparent", width: 2, points: { show: false }, spanGaps: false },
                 { label: "Low", stroke: "transparent", points: { show: false } }, { label: "High", stroke: "transparent", points: { show: false } }],
        axes: [
          { stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, font: `11px ${cssVar("--sans") || "system-ui"}` },
          { stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, size: 58, side: 1,
            values: (u, v) => v.map(x => money(x)), font: `11px ${cssVar("--sans") || "system-ui"}` },
        ],
        cursor: { drag: { x: true, y: false, setScale: true }, points: { show: false }, y: false },
        legend: { show: false },
        hooks: { draw: [drawCandles, placeFlags], setCursor: [readout], setScale: [placeFlags, () => { clearTimeout(sumTimer); sumTimer = setTimeout(summarize, 300); }] },
      };
      // for the scale only: a day with no saved low/high uses its close (nothing is drawn from these two)
      const lows = st.mode === "candles" ? px.l.map((v, i) => v != null ? v : px.c[i]) : px.c;
      const highs = st.mode === "candles" ? px.h.map((v, i) => v != null ? v : px.c[i]) : px.c;
      plot = new uPlot(opts, [xs, px.c, lows, highs], box);
      box.setAttribute("aria-hidden", "true");   // a picture to a screen reader; #wsSum says it in words
      makeFlags(plot, t);   // right away, so the first draw already places them
      setRange(); placeFlags(plot);
      requestAnimationFrame(() => plot && placeFlags(plot));
      plot.over.addEventListener("dblclick", () => setTimeout(setRange, 0));   // double-click: back to the chosen range
      const adj = px.adjusted.map(([d, f]) => `prices before ${nice(d)} are divided by ${+f >= 1 ? +f : `1/${+(1 / f).toFixed(2)}`} for that day's split`).join("; ");
      note.textContent = "Daily prices as reported (gaps are days with no saved price)" + (adj ? `, except: ${adj}, so the line compares like with like` : "")
        + ". Drag across the chart to zoom; double-click to go back. Flags are findings on the day they're dated.";
    }
    // the chart follows the box's size, and redraws in a new theme's colours
    new ResizeObserver(() => { if (plot) plot.setSize({ width: Math.max(300, $("wsChart").clientWidth), height: $("wsChart").clientHeight || 360 }); }).observe($("wsChart"));
    let themeTimer = null;
    new MutationObserver(() => { clearTimeout(themeTimer); themeTimer = setTimeout(() => st.t && chart(st.t), 120); })
      .observe(document.documentElement, { attributes: true, attributeFilter: ["style", "data-theme", "class"] });

    if (st.t) select(st.t, false);
    window.wsFilter();
  })();
"""

# the Paper tab: paper predictions are research only and never on the public copy, so this part of the Workspace's
# JavaScript is added by page.py to the private page only (check_public.py looks for it). It runs before JS.
PAPER_JS = r"""
  // ---- Workspace: the Paper tab (paper predictions, private page only) ----
  window.wsPaperBox = (t, D, { esc, nice, money }) => {
        const pp = D.pp[t] || [];
        const ppBox = document.createElement("div"); ppBox.dataset.ws = "paper"; ppBox.className = "dd-b";
        const way = c => c === "up" ? `<span class="up">▲ up</span>` : c === "down" ? `<span class="down">▼ down</span>` : `<span class="none">no clear signal</span>`;
        ppBox.innerHTML = `<h4>Paper calls <small>research only: written rules, logged before the result; scores are on Big picture</small></h4>` + (pp.length
          ? `<table class="ws-pp"><thead><tr><th>Logged</th><th>From the close of</th><th>Call (1 and 5 trading days)</th><th>Rules behind it</th></tr></thead><tbody>${pp.map(r =>
              `<tr><td>${nice(r.made)}</td><td>${r.basis_day ? nice(r.basis_day) : "–"} · ${money(r.close)}</td><td>${way(r.call)}</td><td>${r.reasons.length ? r.reasons.map(x => `${esc(x.title)} (${nice(x.d)}, ${esc(x.way)})`).join("<br>") : '<span class="none">none in the last 7 days</span>'}</td></tr>`).join("")}</tbody></table>`
          : `<p class="ws-muted">No paper calls logged for ${esc(t)} yet.</p>`);
        return ppBox;
  };
"""
