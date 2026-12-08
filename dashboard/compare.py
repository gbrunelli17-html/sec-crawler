"""
dashboard/compare.py: the Compare tab. Pick two watched companies and see them side by side.

Nothing new is fetched: it lines up numbers the page already has. The latest quarterly or yearly report's figures
(as reported to the SEC), saved insider buys and sales, and the crawler's findings. A 10-K covers a year and a
10-Q a quarter, so each figure says which period it's for: two companies' latest reports can cover different
lengths, and the table says so instead of hiding it.
"""
import html
import json
from datetime import date

e = html.escape
STRENGTHS = ("high", "medium", "low")
FIGURES = ("Revenue", "Net income", "Operating income", "Cash")   # labels as saved from the SEC's XBRL data


def period_words(n):
    """'year to 2026-09-26' or 'quarter to 2026-06-30', from a saved figure's start and end dates."""
    end = n.get("now_end") or ""
    if not n.get("now_start") or not end:
        return f"on {end}" if end else ""
    days = (date.fromisoformat(end[:10]) - date.fromisoformat(n["now_start"][:10])).days
    return f"{'year' if days > 300 else 'quarter' if days < 100 else f'{days} days'} to {end}"


def company_data(ticker, company, filings, found, sector, lined_up, money, buys_sales):
    """Everything the Compare tab shows for one company, as plain values (the browser lays it out)."""
    report = next((f for f in filings if f["form"] in ("10-Q", "10-K") and f.get("numbers")), None)
    figs = {}
    for n in (report or {}).get("numbers", []):
        if n["label"] in FIGURES:
            figs[n["label"]] = {"v": money(n["now"], n.get("unit", "USD")), "raw": n["now"],
                                "pct": round(n["pct"], 1) if n.get("pct") is not None else None,
                                "when": period_words(n)}
    rev, op = figs.get("Revenue"), figs.get("Operating income")
    if rev and op and rev["raw"] and rev["when"] == op["when"]:
        # worked out from two reported figures for the same period; the table labels it that way
        figs["Operating margin"] = {"v": f"{op['raw'] / rev['raw'] * 100:.1f}%", "pct": None, "when": rev["when"]}
    mine = sorted((f for f in found if f["ticker"] == ticker), key=lambda f: (f["date"] or "")[:10], reverse=True)
    mine = sorted(mine, key=lambda f: STRENGTHS.index(f["strength"]))   # strongest first, newest first within
    buys, sales = buys_sales
    return {"name": company.get("name", ticker), "sector": sector,
            "report": {"form": report["form"], "filed": report["date"], "link": report.get("link", "")} if report else None,
            "figs": figs, "buys": buys, "sales": sales,
            "n": {s: sum(1 for f in mine if f["strength"] == s) for s in STRENGTHS}, "lined": lined_up,
            "top": [{"s": f["strength"], "t": f["text"], "d": f["date"][:10], "l": f["link"]} for f in mine[:4]]}


def data(found, filings, companies, sector_of, convergence, money, timeline):
    """{ticker: company_data} for every watched company. timeline(ticker, its_filings) -> (svg, buys, sales)."""
    out = {}
    for t, c in companies.items():
        mine = [f for f in filings if f["ticker"] == t]
        _, buys, sales = timeline(t, mine)
        out[t] = company_data(t, c, mine, found, sector_of.get(t, "Other"),
                              (convergence.get(t) or {}).get("independent", 0), money, (buys, sales))
    return out


def render(found, filings, companies, sector_of, convergence, money, timeline, first_two=()):
    d = data(found, filings, companies, sector_of, convergence, money, timeline)
    tickers = sorted(d)
    a, b = (list(first_two) + [t for t in tickers if t not in first_two])[:2] if len(tickers) >= 2 else (tickers * 2)[:2]
    opts = "".join(f'<option value="{e(t)}">{e(t)} · {e(d[t]["name"])}</option>' for t in tickers)
    payload = json.dumps({"cos": d, "a": a, "b": b}).replace("</", "<\\/")
    return f'''
  <div class="sec-h" id="compareSec"><h2>Compare</h2><p>Two watched companies side by side: the latest report's figures as
    reported to the SEC, saved insider trades and what the crawler found. Nothing here says which is better.</p></div>
  <script type="application/json" class="cmp-data">{payload}</script>
  <div class="cmp-pick">
    <label>First<select id="cmpA">{opts}</select></label>
    <button type="button" class="cmp-swap" id="cmpSwap" title="Swap the two" aria-label="Swap the two companies">⇄</button>
    <label>Second<select id="cmpB">{opts}</select></label>
  </div>
  <div class="cmp-out" id="cmpOut"></div>'''


CSS = r"""
  /* ---- Compare tab ---- */
  #compareSec { scroll-margin-top:calc(var(--bar-h, 96px) + 14px); }
  .cmp-pick { display:flex; align-items:flex-end; gap:10px; flex-wrap:wrap; margin:4px 0 16px; }
  .cmp-pick label { display:flex; flex-direction:column; gap:5px; color:var(--faint); font-size:12.5px; font-weight:600; }
  .cmp-pick select { min-width:240px; background:var(--card); color:var(--text); border:1px solid var(--line2); border-radius:8px;
                     padding:8px 10px; font:14px var(--sans); }
  .cmp-pick select:focus-visible, .cmp-swap:focus-visible { outline:2px solid var(--lit); outline-offset:2px; }
  .cmp-swap { background:var(--card); color:var(--text); border:1px solid var(--line2); border-radius:8px; padding:7px 12px;
              font:16px var(--sans); cursor:pointer; }
  .cmp-swap:hover { border-color:var(--faint); }
  .cmp-t { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:var(--r); overflow:hidden; }
  .cmp-t th, .cmp-t td { padding:10px 14px; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; font-size:14px; }
  .cmp-t thead th { background:var(--card2); font-size:15px; }
  .cmp-t thead th small { display:block; color:var(--dim); font-weight:500; font-size:12.5px; margin-top:2px; }
  .cmp-t tbody th { width:22%; color:var(--dim); font-weight:600; font-size:13px; }
  .cmp-t td { width:39%; font-variant-numeric:tabular-nums; }
  .cmp-t td small { display:block; color:var(--faint); font-size:12px; margin-top:2px; }
  .cmp-t .up { color:var(--accent); font-weight:600; } .cmp-t .down { color:var(--red); font-weight:600; }
  .cmp-t .none { color:var(--faint); }
  .cmp-str b { margin-right:10px; font-weight:700; } .cmp-str .high { color:var(--amber); } .cmp-str .medium { color:var(--text); } .cmp-str .low { color:var(--dim); }
  .cmp-f { margin:0; padding:0; list-style:none; display:grid; gap:8px; }
  .cmp-f li { font-size:13px; line-height:1.45; color:var(--text); }
  .cmp-f li span { display:inline-block; min-width:52px; font-size:11.5px; font-weight:700; color:var(--faint); }
  .cmp-f li span.high { color:var(--amber); }
  .cmp-f a { color:var(--link); font-size:12px; margin-left:4px; }
  .cmp-warn { margin:0 0 10px; padding:9px 12px; border:1px solid color-mix(in srgb, var(--lit) 45%, var(--line)); border-radius:var(--r-sm);
              background:color-mix(in srgb, var(--lit) 7%, var(--card)); font-size:13.5px; color:var(--text); }
  .cmp-deep { margin-top:6px; background:var(--text); color:var(--bg); border:0; border-radius:7px; padding:5px 11px; font:700 12px var(--sans); cursor:pointer; }
  html[data-scheme=light] .cmp-str .high, html[data-scheme=light] .cmp-f li span.high { color:#8f5a00; }
  @media (max-width:760px) { .cmp-pick select { min-width:0; width:100%; } .cmp-pick label { flex:1; }
    .cmp-t th, .cmp-t td { padding:8px; font-size:13px; } .cmp-t tbody th { width:26%; } }
"""

JS = r"""
  // ---- Compare tab: two companies side by side (dashboard/compare.py) ----
  (function compare() {
    const box = document.querySelector(".cmp-data"); if (!box) return;
    const D = JSON.parse(box.textContent), A = document.getElementById("cmpA"), B = document.getElementById("cmpB");
    const out = document.getElementById("cmpOut");
    const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    let saved = {}; try { saved = JSON.parse(localStorage.getItem("crawler.compare") || "{}"); } catch (e) {}
    A.value = D.cos[saved.a] ? saved.a : D.a; B.value = D.cos[saved.b] ? saved.b : D.b;
    const fig = (c, k) => {
      const f = c.figs[k]; if (!f) return '<span class="none">not in the latest report</span>';
      const chg = f.pct == null ? "" : ` <span class="${f.pct >= 0 ? "up" : "down"}">${f.pct >= 0 ? "+" : ""}${f.pct}%</span> vs a year earlier`;
      return `${esc(f.v)}${chg}<small>${esc(f.when)}${k === "Operating margin" ? ", operating income ÷ revenue" : ""}</small>`;
    };
    function draw() {
      const a = D.cos[A.value], b = D.cos[B.value];
      localStorage.setItem("crawler.compare", JSON.stringify({ a: A.value, b: B.value }));
      const row = (label, f) => `<tr><th scope="row">${label}</th><td>${f(a, A.value)}</td><td>${f(b, B.value)}</td></tr>`;
      const rep = c => c.report ? `${esc(c.report.form)} filed ${esc(c.report.filed)}${c.report.link ? ` <a href="${esc(c.report.link)}" target="_blank" rel="noopener">SEC ↗</a>` : ""}` : '<span class="none">none saved</span>';
      const strs = c => `<span class="cmp-str"><b class="high">${c.n.high} high</b><b class="medium">${c.n.medium} medium</b><b class="low">${c.n.low} low</b></span>`;
      const tops = c => c.top.length ? `<ul class="cmp-f">${c.top.map(f => `<li><span class="${f.s}">${f.s}</span>${esc(f.t)}<a href="${esc(f.l)}" target="_blank" rel="noopener">source ↗</a></li>`).join("")}</ul>` : '<span class="none">nothing stands out</span>';
      // a 10-K covers a year and a 10-Q a quarter: say so when the two latest reports differ, so sizes aren't misread
      const span = c => ((c.figs.Revenue || {}).when || "").split(" ")[0];
      const differ = span(a) && span(b) && span(a) !== span(b)
        ? `<p class="cmp-warn">${esc(A.value)}'s figures cover a ${esc(span(a))} and ${esc(B.value)}'s a ${esc(span(b))}, so their sizes aren't comparable. The changes vs a year earlier and the margins are.</p>` : "";
      out.innerHTML = differ + `<table class="cmp-t"><thead><tr><th scope="col" aria-label="What"></th>
          <th scope="col">${esc(A.value)}<small>${esc(a.name)} · ${esc(a.sector)}</small></th>
          <th scope="col">${esc(B.value)}<small>${esc(b.name)} · ${esc(b.sector)}</small></th></tr></thead><tbody>
        ${row("Latest report", rep)}
        ${["Revenue", "Net income", "Operating income", "Operating margin", "Cash"].map(k => row(k, c => fig(c, k))).join("")}
        ${row("Insider trades, 12 months", c => `${c.buys} buys, ${c.sales} sales<small>open-market trades in saved Form 4s, not a complete history</small>`)}
        ${row("Findings", strs)}
        ${row("Kinds of source lined up", c => c.lined >= 2 ? `<b>${c.lined}</b> in the same 30 days` : `${c.lined}`)}
        ${row("Strongest findings", tops)}
        ${row("", (c, t) => `<button type="button" class="cmp-deep" data-deep data-t="${esc(t)}">Open ${esc(t)}'s deep dive</button>`)}
      </tbody></table>`;
    }
    A.onchange = B.onchange = draw;
    document.getElementById("cmpSwap").onclick = () => { [A.value, B.value] = [B.value, A.value]; draw(); };
    draw();
  })();
"""
