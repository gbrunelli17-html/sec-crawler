"""
dashboard/tape.py: the insider tape. Every saved open-market buy and sale across the watched companies,
newest first, one row per Form 4 and side, with a value bar on each row so the big ones stand out while you scan.
Its CSS and JS are here too; the page puts them in (sec_crawler.write_dashboard).
"""

import html
import math
from datetime import date, timedelta

from dashboard import view
from findings import rules as fd

e = html.escape
TAPE_FIRST = 25          # rows shown before "Show more"
TAPE_MAX = 400           # rows put on the page at all (newest first)
BAR_FLOOR = 10_000      # the value bar starts at $10K: trades run from thousands to hundreds of millions,
                        # so the bar is on a log scale (each step right = 10x more money), and says so


def tape_rows(filings, sector_of):
    """One row per Form 4 per side (buy or sale): the lines of one filing added up, newest trade first."""
    rows = []
    for f in filings:
        ins = f.get("insider")
        if f["form"] != "4" or not ins or ins.get("other_issuer") or f["ticker"] not in sector_of:
            continue   # unread, or a big holder (a bank, Berkshire) reporting a stake in another company
        for code, side in (("P", "Buy"), ("S", "Sale")):
            txs = [t for t in ins["txs"] if t["code"] == code]
            if not txs:
                continue
            shares = sum(t["shares"] for t in txs)
            value = sum(t["value"] for t in txs)
            # share of the person's direct holding, when the Form 4 says how much they held afterwards
            direct = [t for t in txs if t.get("direct") == "D"]
            after = direct[-1].get("owned_after") if direct else None
            dsh = sum(t["shares"] for t in direct)
            stake = None
            if after is not None and dsh:
                stake = dsh / (dsh + after) * 100 if code == "S" else (dsh / after * 100 if after else None)
            rows.append({"traded": max(t["date"] for t in txs), "filed": f["date"], "ticker": f["ticker"],
                         "sector": sector_of[f["ticker"]], "owner": ins["owner"], "role": ins.get("role", ""),
                         "side": side, "shares": shares, "value": value, "price": value / shares if shares else None,
                         "stake": stake, "plan": ins.get("plan_10b5_1"), "link": f["link"]})
    rows.sort(key=lambda r: (r["traded"], r["filed"]), reverse=True)
    return rows[:TAPE_MAX]


def insider_tape(filings, sector_of):
    rows = tape_rows(filings, sector_of)
    if not rows:
        return '<p class="muted">No insider buys or sales read yet.</p>'
    top = max(max(r["value"] for r in rows), BAR_FLOOR * 10)
    lo, hi = math.log10(BAR_FLOOR), math.log10(top)
    body = []
    for i, r in enumerate(rows):
        buy = r["side"] == "Buy"
        pct = max(2.0, (math.log10(max(r["value"], BAR_FLOOR)) - lo) / (hi - lo) * 100)   # a sliver at least
        stake = f'{r["stake"]:.0f}%' if r["stake"] is not None and r["stake"] >= 1 else ("<1%" if r["stake"] is not None else "—")
        body.append(
            f'<tr class="tp-r{" tp-more" if i >= TAPE_FIRST else ""}" data-s="{e(r["sector"])}" data-t="{e(r["ticker"])}" data-side="{r["side"]}"'
            f'{" hidden" if i >= TAPE_FIRST else ""}>'
            f'<td class="tp-d">{e(r["traded"])}</td>'
            f'<td class="tp-d tp-dim">{e(r["filed"])}</td>'
            f'<td><button type="button" class="tp-t" data-deep data-t="{e(r["ticker"])}" title="Open {e(r["ticker"])}\'s panel">{e(r["ticker"])}</button></td>'
            f'<td class="tp-who"><span>{e(view.trunc(r["owner"], 28))}</span><small>{e(view.trunc(r["role"], 34))}</small></td>'
            f'<td><span class="tp-side {"buy" if buy else "sale"}">{r["side"]}</span></td>'
            f'<td class="num">{r["shares"]:,.0f}</td>'
            f'<td class="num">{"$" + format(r["price"], ",.2f") if r["price"] else "—"}</td>'
            f'<td class="tp-v"><span class="tp-bar {"buy" if buy else "sale"}" style="width:{pct:.1f}%"></span>'
            f'<span class="num">{e(fd.money(r["value"]))}</span></td>'
            f'<td class="num tp-dim">{stake}</td>'
            f'<td class="tp-dim">{"10b5-1" if r["plan"] else ""}</td>'
            f'<td><a href="{e(r["link"])}" target="_blank" rel="noopener" aria-label="Form 4 on SEC.gov">Form 4 ↗</a></td></tr>')
    return f'''<div class="tp-tools" role="group" aria-label="Show">
      <button type="button" class="tp-f on" data-side="ALL" aria-pressed="true">All</button>
      <button type="button" class="tp-f" data-side="Buy" aria-pressed="false">Buys</button>
      <button type="button" class="tp-f" data-side="Sale" aria-pressed="false">Sales</button>
      <span class="tp-count" id="tpCount" aria-live="polite"></span></div>
    <div class="tp-wrap"><table class="tape">
      <thead><tr><th>Traded</th><th>Filed</th><th>Company</th><th>Insider</th><th>Side</th><th class="num">Shares</th>
        <th class="num">Avg price</th><th class="tp-vh">Value <small>bar: log scale, $10K to {e(fd.money(top))}</small></th>
        <th class="num" title="Shares in this filing as a share of the person's direct holding">Of holding</th><th>Plan</th><th></th></tr></thead>
      <tbody>{"".join(body)}</tbody></table></div>
    <p class="tp-empty muted" id="tpEmpty" hidden>No buys or sales match these filters.</p>
    <div class="fmore"><button type="button" id="tpMore">Show more</button></div>
    <p class="fdisc">One row per Form 4 and side: the filing's lines added up. "10b5-1" = the filing says the trade was made under a
      plan set up in advance. These are the Form 4s the daily check saved: all of them since the newest SEC insider data set, fewer before, so this is not every trade.</p>'''


CSS = """
  /* ---- insider tape and data coverage: dense tables, numbers right-aligned in tabular figures ---- */
  .tp-tools { display:flex; align-items:center; gap:6px; margin:0 0 10px; }
  .tp-f { background:transparent; color:var(--dim); border:1px solid var(--line); border-radius:999px; padding:4px 12px; font:500 13px var(--sans); cursor:pointer; }
  .tp-f:hover { color:var(--text); border-color:var(--line2); }
  .tp-f.on { background:var(--text); color:var(--bg); border-color:var(--text); }
  .tp-count { margin-left:auto; color:var(--faint); font-size:12.5px; }
  .tp-wrap { border:1px solid var(--line); border-radius:var(--r); background:var(--card); overflow-x:auto; }
  table.tape { width:100%; border-collapse:collapse; font-size:13px; font-variant-numeric:tabular-nums; }
  .tape th { text-align:left; font-weight:600; font-size:11.5px; color:var(--faint); padding:9px 10px 7px; border-bottom:1px solid var(--line2); white-space:nowrap;
             position:sticky; top:0; background:var(--card); }
  .tape th small { font-weight:400; margin-left:4px; }
  .tape td { padding:5px 10px; border-bottom:1px solid var(--line); vertical-align:middle; white-space:nowrap; }
  .tape tbody tr:last-child td { border-bottom:0; }
  .tape tbody tr:hover td { background:var(--card2); }
  .tape .num { text-align:right; }
  .tp-d { color:var(--text); } .tp-dim { color:var(--dim); }
  .tp-t { all:unset; cursor:pointer; font-weight:700; color:var(--text); padding:2px 6px; margin:-2px -6px; border-radius:5px; }
  .tp-t:hover, .tp-t:focus-visible { background:var(--text); color:var(--bg); }
  .tp-who span { display:block; max-width:220px; overflow:hidden; text-overflow:ellipsis; }
  .tp-who small { display:block; color:var(--faint); font-size:11.5px; max-width:220px; overflow:hidden; text-overflow:ellipsis; }
  .tp-side { font-size:11.5px; font-weight:700; padding:1px 7px; border-radius:999px; border:1px solid; }
  .tp-side.buy { color:var(--accent); } .tp-side.sale { color:var(--red); }
  .tp-v { position:relative; min-width:170px; text-align:right; }
  .tp-v .num { position:relative; }
  .tp-bar { position:absolute; left:10px; top:50%; height:12px; transform:translateY(-50%); max-width:calc(100% - 92px); border-radius:0 4px 4px 0; opacity:.85; }
  .tp-bar.buy { background:var(--accent); } .tp-bar.sale { background:var(--red); }
  .tape a { color:var(--link); text-decoration:none; } .tape a:hover { text-decoration:underline; }
  .tape tr.dim td { opacity:.35; }
"""

JS = r"""
  // ---- insider tape: Buys / Sales, the sector and company filters, and "Show more" ----
  (function tape() {
    const rows = $$(".tape .tp-r"); if (!rows.length) return;
    let side = "ALL", all = false;
    window.filterTape = () => {
      let n = 0, shown = 0;
      rows.forEach(r => {
        const ok = sectorOk(r.dataset.s, r.dataset.t) && (t === "ALL" || r.dataset.t === t) && (side === "ALL" || r.dataset.side === side);
        if (ok) n++;
        r.hidden = !(ok && (all || shown < 25));
        if (!r.hidden) shown++;
      });
      document.getElementById("tpCount").textContent = n + (n === 1 ? " filing" : " filings");
      document.getElementById("tpEmpty").hidden = n > 0;
      const more = document.getElementById("tpMore");
      more.hidden = n <= 25; more.textContent = all ? "Show fewer" : `Show all ${n}`;
    };
    $$(".tp-f").forEach(b => b.onclick = () => {
      side = b.dataset.side;
      $$(".tp-f").forEach(x => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-pressed", on); });
      filterTape();
    });
    document.getElementById("tpMore").onclick = () => { all = !all; filterTape(); };
    filterTape();
  })();

"""
