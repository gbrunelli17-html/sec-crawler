"""
dashboard/heatmap.py: the findings heatmap. Companies down the side, the last 12 weeks across; each cell
is shaded by the strongest finding that week. Clicking a cell opens that company's panel.
"""

import html
from datetime import date, timedelta

from dashboard import view
from findings import rules as fd

e = html.escape
HEAT_WEEKS = 12
HEAT_ROWS = 30           # companies shown: the busiest ones
# strength -> cell color: one amber ramp, darker = weaker, on the dark card (the highlight color is "high")
HEAT_COLORS = {"low": "#5e4d31", "medium": "#a07a43", "high": view.HL}
STRENGTH_RANK = {"low": 1, "medium": 2, "high": 3}


def week_start(d):
    return d - timedelta(days=d.weekday())   # the Monday of that week


def findings_heatmap(found, sector_of, today=None):
    """(svg, table) for the overview card, or ("", "") when nothing was found in the last 12 weeks."""
    today = today or date.today()
    weeks = [week_start(today) - timedelta(weeks=HEAT_WEEKS - 1 - i) for i in range(HEAT_WEEKS)]
    first = weeks[0]
    cells = {}   # (ticker, week) -> findings that week
    for f in found:
        d = fd.to_date(f["date"])
        # "several sources lined up" sums up the others, so it isn't counted again here
        if f["rule"] == "convergence" or not d or d < first or d > today or f["ticker"] not in sector_of:
            continue
        cells.setdefault((f["ticker"], week_start(d)), []).append(f)
    if not cells:
        return "", ""
    per = {}
    for (t, _), fs in cells.items():
        p = per.setdefault(t, [0, 0])
        p[0] += sum(1 for f in fs if f["strength"] == "high")
        p[1] += len(fs)
    tickers = sorted(per, key=lambda t: (-per[t][1], -per[t][0], t))[:HEAT_ROWS]   # most findings first, then most high ones
    L, T, cw, ch, gap = 58, 22, 34, 16, 2
    R = L + HEAT_WEEKS * cw
    h = T + len(tickers) * ch + 8
    out = []
    for i, w in enumerate(weeks):   # week labels, every other week so they don't crowd
        if (HEAT_WEEKS - 1 - i) % 2 == 0:   # counted back from this week, so this week always has a label
            out.append(view.text(L + i * cw + cw / 2, 13, f"{w:%b} {w.day}", "", "middle"))
    for r, t in enumerate(tickers):
        y = T + r * ch
        row = [view.text(L - 8, y + ch - 4, t, "lbl", "end")]
        for i, w in enumerate(weeks):
            fs = cells.get((t, w), [])
            x = L + i * cw
            if not fs:
                row.append(f'<rect x="{x + gap / 2:.1f}" y="{y + gap / 2:.1f}" width="{cw - gap}" height="{ch - gap}" rx="2" class="hm-0"/>')
                continue
            top = max(fs, key=lambda f: STRENGTH_RANK[f["strength"]])["strength"]
            names = "; ".join(dict.fromkeys(view.RULE_TITLES.get(f["rule"], f["rule"]) for f in fs))
            tip = f"{t}, week of {w:%b} {w.day}: {len(fs)} finding{'s' if len(fs) != 1 else ''}, strongest {top}. {names}. Click to open {t}."
            row.append(view.mark(f'<rect x="{x + gap / 2:.1f}" y="{y + gap / 2:.1f}" width="{cw - gap}" height="{ch - gap}" rx="2" fill="{HEAT_COLORS[top]}"/>',
                                 tip, f'data-deep data-t="{e(t)}" data-s="{e(sector_of[t])}"'))
        row.append(view.text(R + 8, y + ch - 4, str(per[t][1]), "lbl"))
        out.append(f'<g class="frow" data-s="{e(sector_of[t])}">' + "".join(row) + "</g>")
    table = ('<table class="vtable"><tr><th>Company</th><th>Week of</th><th>Findings</th><th>Strongest</th><th>Kinds</th></tr>'
             + "".join(f'<tr data-s="{e(sector_of[t])}" data-t="{e(t)}"><td>{e(t)}</td><td>{w:%b} {w.day}</td><td>{len(fs)}</td>'
                       f'<td>{max(fs, key=lambda f: STRENGTH_RANK[f["strength"]])["strength"]}</td>'
                       f'<td>{e("; ".join(dict.fromkeys(view.RULE_TITLES.get(f["rule"], f["rule"]) for f in fs)))}</td></tr>'
                       for t in tickers for w in weeks for fs in [cells.get((t, w))] if fs)
             + "</table>")
    return view.svg(R + 34, h, "Findings per company per week, shaded by the strongest", out), table


def heat_legend():
    sw = "".join(f'<i class="sw" style="background:{HEAT_COLORS[s]}"></i>{s} ' for s in ("low", "medium", "high"))
    return f'<span class="hm-key">{sw}<i class="sw hm-sw0"></i>none</span>'


CSS = """
  /* ---- findings heatmap ---- */
  .vz .hm-0 { fill:var(--card2); }
  .hm-key { display:flex; align-items:center; gap:4px; margin-top:8px; white-space:nowrap; }
  .hm-sw0 { background:var(--card2); border:1px solid var(--line2); }
  .vz .mk[data-deep] { cursor:pointer; }
"""
