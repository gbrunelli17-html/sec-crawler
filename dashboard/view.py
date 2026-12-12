"""
dashboard/view.py: draws the dashboard's "What stands out" section from the findings.

Everything here is drawing: it turns findings (from findings/rules.py) into HTML and SVG charts.
The charts are plain SVG built as text, the same way sec_crawler.py draws the insider timelines,
so there's no chart library to install and the page still works when opened as a local file.

Color rules (checked with a colorblind validator, not by eye):
  BUY / UP    teal    and   SALE / DOWN  orange: tell apart for red-green colorblind readers
              (the old green/red pair didn't). Buys also sit ABOVE the line as ▲, sales BELOW as ▼,
              so color is never the only clue.
  HIGHLIGHT   amber: the company or sale a finding is about. Everything else is gray.
"""

import html
import json
import math
import statistics
from datetime import date, timedelta

from findings import rules as fd

BUY, SALE, HL, OTHER = "#2bb3a3", "#f0703c", "#f0b45a", "#6e7681"
UP, DOWN = BUY, SALE
W = 520          # card chart width in SVG units; close to the real width on screen, so text stays ~11px
WIDE = 560       # overview chart width
e = html.escape

RULE_TITLES = {
    "insider_cluster": "Insider buying cluster",
    "large_sale": "Unusually large insider sale",
    "planned_sale": "Planned insider sale (Form 144)",
    "activist_stake": "Schedule 13D (5%+ owner)",
    "stake_change": "5%+ owner change (13G)",
    "market_extreme": "Far from all large companies",
    "revenue_profit_split": "Revenue and profit split",
    "sector_outlier": "Revenue growth vs its sector",
    "8k_near_insider_trades": "Flagged 8-K near insider trades",
    "risk_factor_changes": "Risk factors changed",
    "red_flag": "Red-flag phrase in a filing",
    "receivables_vs_revenue": "Receivables outgrowing revenue",
    "inventory_vs_revenue": "Inventory outgrowing revenue",
    "share_count": "Share count change",
    "debt_vs_cash": "Debt up, cash down",
    "profit_vs_cash": "Profit up, operating cash down",
    "margins": "Margin below a year earlier",
    "impairment": "Large impairment charge",
    "first_buy": "First insider buy in saved history",
    "news_spike": "News volume spike",
    "8k_no_coverage": "8-K with no news story",
    "coverage_no_8k": "News spike with no 8-K",
    "short_volume": "Off-exchange short volume jump",
    "short_interest": "Short interest change",
    "fund_count": "Change in funds holding (13F)",
    "convergence": "Several sources lined up",
}


# ---------------- small drawing helpers ----------------

def nice(d):
    d = fd.to_date(d) if isinstance(d, str) else d
    return f"{d:%b} {d.day}, {d.year}" if d else ""


def short(d):
    return f"{d:%b} {d.day}"


def scale(v, lo, hi, a, b):
    """Map v from the range lo..hi onto a..b (a data value -> a pixel position)."""
    return (a + b) / 2 if hi == lo else a + (v - lo) / (hi - lo) * (b - a)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def anchor(x, width):
    """Text alignment so labels near the edges don't run off the chart."""
    return "start" if x < width * 0.2 else "end" if x > width * 0.8 else "middle"


def trunc(s, n):
    return s if len(s) <= n else s[:n - 1] + "…"


def svg(width, height, label, body):
    return (f'<svg viewBox="0 0 {width} {height:.0f}" class="vz" role="img" aria-label="{e(label)}">'
            + "".join(body) + "</svg>")


def text(x, y, s, cls="", anc="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anc}" class="{cls}">{e(s)}</text>'


def mark(inner, tip, attrs=""):
    """Wraps a mark so hovering or tabbing to it shows a tooltip. The transparent circle around
    it is a bigger target, so you don't have to land exactly on a small dot."""
    return f'<g class="mk" data-tip="{e(tip)}" tabindex="0" {attrs}>{inner}</g>'


def dot(x, y, r, color, tip, attrs=""):
    # the 2px ring in the card color keeps overlapping dots readable
    return mark(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{max(r + 6, 12):.1f}" fill="transparent"/>'
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{color}" stroke="var(--card)" stroke-width="2"/>', tip, attrs)


def triangle(x, y, r, up, color, tip):
    h = r * 1.15
    pts = (f"{x:.1f},{y - h:.1f} {x - r:.1f},{y + h * .6:.1f} {x + r:.1f},{y + h * .6:.1f}" if up else
           f"{x:.1f},{y + h:.1f} {x - r:.1f},{y - h * .6:.1f} {x + r:.1f},{y - h * .6:.1f}")
    return mark(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{max(r + 6, 12):.1f}" fill="transparent"/>'
                f'<polygon points="{pts}" fill="{color}" stroke="var(--card)" stroke-width="2" stroke-linejoin="round"/>', tip)


def hbar(x0, x1, y, h, color, tip):
    """A horizontal bar from the zero line x0 to x1: square at zero, 4px rounded at the data end."""
    r = min(4, abs(x1 - x0), h / 2)
    if x1 >= x0:
        d = f"M{x0:.1f},{y:.1f} H{x1 - r:.1f} Q{x1:.1f},{y:.1f} {x1:.1f},{y + r:.1f} V{y + h - r:.1f} Q{x1:.1f},{y + h:.1f} {x1 - r:.1f},{y + h:.1f} H{x0:.1f} Z"
    else:
        d = f"M{x0:.1f},{y:.1f} H{x1 + r:.1f} Q{x1:.1f},{y:.1f} {x1:.1f},{y + r:.1f} V{y + h - r:.1f} Q{x1:.1f},{y + h:.1f} {x1 + r:.1f},{y + h:.1f} H{x0:.1f} Z"
    return mark(f'<rect x="{min(x0, x1) - 2:.1f}" y="{y - 4:.1f}" width="{abs(x1 - x0) + 4:.1f}" height="{h + 8:.1f}" fill="transparent"/>'
                f'<path d="{d}" fill="{color}"/>', tip)


def place_labels(cands, width, spots=((9, -7, "start"), (-9, -7, "end"), (0, -11, "middle"), (0, 19, "middle"))):
    """Labels that don't sit on top of each other. cands: (x, y, text, css class) in order of importance.
    Each label tries the spots around its point (right, left, above, below); if every spot would cover
    a label already placed, it's left off. Its value is still in the tooltip and the table view."""
    placed, out = [], []
    for x, y, s, cls in cands:
        w, h = 6.6 * len(s) + 4, 13
        for dx, dy, anc in spots:
            tx, ty = x + dx, y + dy
            x0 = tx if anc == "start" else tx - w if anc == "end" else tx - w / 2
            box = (x0, ty - h + 3, x0 + w, ty + 3)
            if box[0] < 0 or box[2] > width or any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in placed):
                continue
            placed.append(box)
            out.append(text(tx, ty, s, cls, anc))
            break
    return out


def nice_step(span, target=5):
    """A round tick spacing (1, 2, 2.5, 5 x 10^n) giving about `target` ticks."""
    raw = span / max(target, 1)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    return next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)


# ---------------- one small chart per finding ----------------

def chart_trades(c):
    """Insider cluster: one lane per insider, a dot per buy, sized by value."""
    pts = c["points"]
    owners = list(dict.fromkeys(p["owner"] for p in pts))
    days = [fd.to_date(p["date"]) for p in pts]
    first, last = min(days), max(days)
    pad = max(3, (last - first).days * 0.12)
    lo, hi = first - timedelta(days=pad), last + timedelta(days=pad)
    L, R, lane, top = 150, W - 24, 26, 8
    h = top + lane * len(owners) + 24
    vmax = max(p["value"] for p in pts) or 1
    out = []
    for i, o in enumerate(owners):
        y = top + lane * i + lane / 2
        out.append(f'<line x1="{L}" x2="{R}" y1="{y}" y2="{y}" class="grid"/>')
        out.append(text(L - 10, y + 4, trunc(o, 22), "lbl", "end"))
    for p, d in zip(pts, days):
        x = scale((d - lo).days, 0, (hi - lo).days, L, R)
        y = top + lane * owners.index(p["owner"]) + lane / 2
        out.append(dot(x, y, 4 + 5 * math.sqrt(p["value"] / vmax), BUY,
                       f"{p['owner']} bought {fd.money(p['value'])} on {nice(d)}"))
    for d, anc in ((first, "start"), (last, "end")) if first != last else ((first, "middle"),):
        out.append(text(scale((d - lo).days, 0, (hi - lo).days, L, R), h - 6, short(d), "", anc))
    return svg(W, h, "Open-market buys by insider and date", out)


def chart_sales(c):
    """Large sale: every other saved sale (gray) on a log scale, the median, and this sale (amber)."""
    vals = [o["value"] for o in c["others"]] + [c["this"]]
    lo, hi = min(vals) / 1.8, max(vals) * 1.8
    L, R, mid, h = 24, W - 24, 38, 84
    X = lambda v: scale(math.log10(v), math.log10(lo), math.log10(hi), L, R)
    out = []
    for k in range(math.ceil(math.log10(lo)), math.floor(math.log10(hi)) + 1):   # $10K, $100K, $1M ...
        x = X(10 ** k)
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="14" y2="62" class="grid"/>')
        out.append(text(x, h - 6, fd.money(10 ** k), "", "middle"))
    for i, o in enumerate(c["others"]):
        out.append(dot(X(o["value"]), mid + ((i % 3) - 1) * 7, 4.5, OTHER, f"{o['owner']} sold {fd.money(o['value'])} on {nice(o['date'])}"))
    xm = X(c["median"])
    out.append(f'<line x1="{xm:.1f}" x2="{xm:.1f}" y1="14" y2="62" class="ref"/>')
    out.append(text(xm, 10, f"median {fd.money(c['median'])}", "lbl", anchor(xm, W)))
    xt = X(c["this"])
    out.append(dot(xt, mid, 7, HL, f"This sale: {fd.money(c['this'])}"))
    out.append(text(xt, mid - 14, f"{c.get('label', 'this sale')} {fd.money(c['this'])}", "lbl strong", anchor(xt, W)))
    return svg(W, h, "This sale compared with the company's other saved sales, log scale", out)


def chart_market(c):
    """Every large company on one measure, as a histogram (gray), the median, and this company (amber)."""
    vals = c["values"]
    lo, hi = vals[max(0, len(vals) // 100)], vals[min(len(vals) - 1, len(vals) * 99 // 100)]   # 1st to 99th percentile
    lo, hi = min(lo, c["this"]), max(hi, c["this"])
    pad = (hi - lo) * 0.04 or 1
    lo, hi = lo - pad, hi + pad
    bins = 40
    counts = [0] * bins
    for v in vals:   # the few beyond the range are counted in the end bins
        counts[min(bins - 1, max(0, int((v - lo) / (hi - lo) * bins)))] += 1
    L, R, base, h = 24, W - 24, 62, 88
    X = lambda v: scale(v, lo, hi, L, R)
    bw = (R - L) / bins
    out = []
    for i, n in enumerate(counts):
        if n:
            bh = 44 * n / max(counts)
            out.append(f'<rect x="{L + i * bw + 0.5:.1f}" y="{base - bh:.1f}" width="{bw - 1:.1f}" height="{bh:.1f}" '
                       f'fill="{OTHER}" opacity=".55"><title>{n} companies</title></rect>')
    med = statistics.median(vals)
    fmt = (lambda v: f"{v:+.0f}%") if c["growth"] else (lambda v: f"{v:.0f}%")
    xm = X(med)
    out.append(f'<line x1="{xm:.1f}" x2="{xm:.1f}" y1="14" y2="{base}" class="ref"/>')
    out.append(text(xm, h - 6, f"median {fmt(med)}", "lbl", anchor(xm, W)))
    xt = X(c["this"])
    out.append(f'<line x1="{xt:.1f}" x2="{xt:.1f}" y1="14" y2="{base}" stroke="{HL}" stroke-width="2.5"/>')
    out.append(dot(xt, base, 6, HL, f"{c['ticker']}: {fmt(c['this'])}"))
    out.append(text(xt, 10, f"{c['ticker']} {fmt(c['this'])}", "lbl strong", anchor(xt, W)))
    return svg(W, h, f"{c['label']} of {len(vals)} large companies", out)


def chart_bars(c):
    """Revenue vs profit: % change from a year earlier, bars left (down) or right (up) of zero."""
    items = c["items"]
    L, R, row, top = 150, W - 64, 28, 4
    h = top + row * len(items) + 20
    m = min(100, max(10, max(abs(i["pct"]) for i in items) * 1.15))   # past ±100% the bar stops at the edge
    X = lambda p: scale(clamp(p, -m, m), -m, m, L, R)
    x0 = X(0)
    out = [f'<line x1="{x0:.1f}" x2="{x0:.1f}" y1="{top}" y2="{h - 16}" class="ref"/>', text(x0, h - 4, "0%", "", "middle")]
    for i, it in enumerate(items):
        y = top + i * row + 7
        out.append(text(L - 10, y + 11, it["label"], "lbl", "end"))
        out.append(hbar(x0, X(it["pct"]), y, 14, UP if it["pct"] >= 0 else DOWN,
                        f"{it['label']}: {fd.money(it['before'])} a year earlier, {fd.money(it['now'])} now ({fd.pct(it['pct'])})"))
        off = " (off scale)" if abs(it["pct"]) > m else ""
        # value at the bar's tip when it goes right; just right of zero when it goes left, so it never hits the labels
        out.append(text(X(it["pct"]) + 6 if it["pct"] >= 0 else x0 + 6, y + 11, fd.pct(it["pct"]) + off, "lbl"))
    return svg(W, h, "Percent change from a year earlier", out)


def chart_strip(c):
    """Sector outlier: every company in the sector by revenue growth; the median; this company in amber."""
    pts = c["points"]
    vals = [p["pct"] for p in pts] + [c["median"], 0]
    lo, hi = max(-100, min(vals)), min(150, max(vals))
    pad = (hi - lo) * 0.08 or 5
    lo, hi = lo - pad, hi + pad
    L, R, mid, h = 24, W - 24, 40, 82
    X = lambda p: scale(clamp(p, lo, hi), lo, hi, L, R)
    out = []
    if lo < 0 < hi:
        out.append(f'<line x1="{X(0):.1f}" x2="{X(0):.1f}" y1="20" y2="60" class="grid"/>')
        out.append(text(X(0), h - 4, "0%", "", "middle"))
    xm = X(c["median"])
    out.append(f'<line x1="{xm:.1f}" x2="{xm:.1f}" y1="20" y2="60" class="ref"/>')
    out.append(text(xm, h - 4 if not (lo < 0 < hi and abs(xm - X(0)) < 60) else 12, f"sector median {fd.pct(c['median'])}", "lbl", anchor(xm, W)))
    for i, p in enumerate(q for q in pts if q["ticker"] != c["this"]):
        out.append(dot(X(p["pct"]), mid + (6 if i % 2 else -6), 5, OTHER, f"{p['ticker']}: revenue {fd.pct(p['pct'])}"))
    me = next(p for p in pts if p["ticker"] == c["this"])
    xt = X(me["pct"])
    out.append(dot(xt, mid, 7, HL, f"{me['ticker']}: revenue {fd.pct(me['pct'])}"))
    out.append(text(xt, 12, f"{me['ticker']} {fd.pct(me['pct'])}", "lbl strong", anchor(xt, W)))
    return svg(W, h, "Revenue growth of each company in the sector", out)


def chart_timeline(c):
    """8-K near insider trades: 30 days either side of the 8-K, buys above the line, sales below."""
    ev = fd.to_date(c["event"])
    lo, hi = ev - timedelta(days=fd.NEAR_8K_DAYS), ev + timedelta(days=fd.NEAR_8K_DAYS)
    L, R, axis, h = 24, W - 24, 50, 100
    X = lambda d: scale((d - lo).days, 0, (hi - lo).days, L, R)
    vmax = max([p["value"] for p in c["points"]] or [1]) or 1
    out = [f'<line x1="{L}" x2="{R}" y1="{axis}" y2="{axis}" class="grid"/>',
           f'<line x1="{X(ev):.1f}" x2="{X(ev):.1f}" y1="14" y2="{h - 16}" class="ref"/>',
           text(X(ev), 10, f"8-K filed {short(ev)}", "lbl strong", "middle"),
           text(L, h - 4, f"{fd.NEAR_8K_DAYS} days before", "", "start"),
           text(R, h - 4, f"{fd.NEAR_8K_DAYS} days after", "", "end")]
    stacked = {}
    for p in c["points"]:
        d = fd.to_date(p["date"])
        r = 4 + 4 * math.sqrt(max(p["value"], 0) / vmax)
        k = stacked.get((d, p["kind"]), 0)
        stacked[(d, p["kind"])] = k + 1
        buy = p["kind"] == "buy"
        y = axis - 12 - r - k * 9 if buy else axis + 12 + r + k * 9
        out.append(triangle(X(d), clamp(y, 18, h - 22), r, buy, BUY if buy else SALE,
                            f"{p['owner']} {'bought' if buy else 'sold'} {fd.money(p['value'])} on {nice(d)}"))
    return svg(W, h, "Insider buys and sales around the 8-K", out)


def chart_lines(c):
    """Accounting checks: up to two lines over the last 8 quarters on one axis (indexed when the two are
    different sizes). The flagged number is amber, what it's compared with is gray. Hollow points are
    4th quarters worked out by subtraction rather than reported on their own."""
    series = c["series"]
    ends = sorted({p[0] for s_ in series for p in s_["points"]})
    if len(ends) < 2:
        return ""
    vals = [p[1] for s_ in series for p in s_["points"]]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.12 or abs(hi) * 0.05 or 1
    lo, hi = lo - pad, hi + pad
    L, R, T, B, h = 46, W - 96, 14, 120, 142
    X = lambda e_: scale(ends.index(e_), 0, len(ends) - 1, L, R)
    Y = lambda v: scale(v, lo, hi, B, T)
    out = []
    step = nice_step(hi - lo, 4)
    v = math.ceil(lo / step) * step
    while v <= hi:
        out.append(f'<line x1="{L}" x2="{R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/>')
        out.append(text(L - 6, Y(v) + 4, f"{v:,.0f}" if step >= 1 else f"{v:,.1f}", "", "end"))
        v += step
    for i, e_ in enumerate(ends):
        if i in (0, len(ends) - 1) or i == len(ends) // 2:
            d_ = fd.to_date(e_)
            out.append(text(X(e_), h - 4, f"{d_:%b} \u2019{d_:%y}", "", "middle"))   # quarter end, like Sep ’26
    labels = []
    for s_ in sorted(series, key=lambda s_: s_["hl"]):   # gray first, so the amber line is drawn on top
        color = HL if s_["hl"] else OTHER
        pts = s_["points"]
        path = " ".join(f"{'M' if i == 0 else 'L'}{X(p[0]):.1f},{Y(p[1]):.1f}" for i, p in enumerate(pts))
        out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        for p in pts:
            tip = f"{s_['name']}, quarter ended {nice(p[0])}: {p[1]:,.1f}" + (" (4th quarter, worked out)" if p[2] else "")
            x, y = X(p[0]), Y(p[1])
            out.append(mark(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="transparent"/>'
                            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{"var(--card)" if p[2] else color}" stroke="{color}" stroke-width="2"/>', tip))
        last = pts[-1]
        labels.append((X(last[0]), Y(last[1]), f"{last[1]:,.0f}" if abs(last[1]) >= 100 else f"{last[1]:,.1f}",
                       "lbl strong" if s_["hl"] else "lbl"))
    out += place_labels(list(reversed(labels)), W, spots=((10, 4, "start"), (10, -10, "start"), (10, 18, "start")))
    out.append(text(L, 9, c.get("unit", ""), "dimtxt"))
    if len(series) > 1:   # two lines: a legend names them (the line-end labels carry only the latest value)
        x = R
        for s_ in reversed(series):
            label = s_["name"]
            x -= 6.6 * len(label) + 24
            out.append(f'<line x1="{x:.1f}" x2="{x + 14:.1f}" y1="6" y2="6" stroke="{HL if s_["hl"] else OTHER}" stroke-width="2"/>')
            out.append(text(x + 18, 10, label, "lbl"))
    return svg(W, h, ", ".join(s_["name"] for s_ in series) + " by quarter", out)


def chart_news(c):
    """News spike: articles per day (bars), the normal level (white line), the recent days in amber,
    then the top headlines from those days, linked to the articles."""
    days = sorted(c["daily"])
    if not days:
        return ""
    hi = max(max(c["daily"].values()), c["normal"], 1) * 1.15
    L, R, T, B, h = 34, W - 10, 14, 104, 124
    bw = (R - L) / len(days)
    Y = lambda v: scale(v, 0, hi, B, T)
    out = [f'<line x1="{L}" x2="{R}" y1="{B}" y2="{B}" class="ref0"/>']
    step = nice_step(hi, 3)
    v = step
    while v < hi:
        out.append(f'<line x1="{L}" x2="{R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/>')
        out.append(text(L - 6, Y(v) + 4, f"{v:,.0f}", "", "end")); v += step
    for i, d in enumerate(days):
        n = c["daily"][d]
        x, recent = L + i * bw, d in c["recent_days"]
        top = Y(n)
        out.append(mark(f'<rect x="{x + 1:.1f}" y="{T:.1f}" width="{bw - 2:.1f}" height="{B - T:.1f}" fill="transparent"/>'
                        f'<rect x="{x + 1:.1f}" y="{min(top, B - 2):.1f}" width="{max(1, bw - 2):.1f}" height="{max(2, B - top):.1f}" rx="2" fill="{HL if recent else OTHER}"/>',
                        f"{nice(d)}: {n} article{'s' if n != 1 else ''}" + (" (recent window)" if recent else "")))
        if i in (0, len(days) - 1):
            dd = fd.to_date(d)
            out.append(text(x + bw / 2, h - 4, f"{dd:%b} {dd.day}", "", "middle"))
    yn = Y(c["normal"])
    out.append(f'<line x1="{L}" x2="{R}" y1="{yn:.1f}" y2="{yn:.1f}" class="ref" stroke-dasharray="4 3"/>')
    out.append(text(L + 4, yn - 5, f"normal {c['normal']:.1f}/day", "lbl"))
    heads = "".join(f'<li><a href="{e(a["url"])}" target="_blank" rel="noopener">{e(a["title"])}</a><span>{e(a["domain"])} · {e(nice(a["date"]))}</span></li>'
                    for a in c["headlines"])
    return svg(W, h, "News articles per day", out) + (f'<ul class="news-list">{heads}</ul>' if heads else "")


def overview_news(nstats, found, sector_of):
    """Every company's news over the last 3 days vs its normal, highest first (top 15).
    Amber = a news finding; the white line is the 3x level where the rule starts."""
    from sources import news as ns
    ok = sorted(((t, x) for t, x in nstats.items() if x.get("status") == "ok"), key=lambda kv: -kv[1]["times"])
    missing = sorted(t for t, x in nstats.items() if x.get("status") != "ok")
    if not ok:
        return "", "", missing
    flagged = {f["ticker"] for f in found if f["rule"] == "news_spike"}
    top = ok[:15]
    L, R, row = 52, W - 60, 17
    hi = max(max(x["times"] for _, x in top), ns.SPIKE[0]) * 1.1
    X = lambda v: scale(v, 0, hi, L, R)
    h = 16 + len(top) * row + 18
    out = []
    for i, (t, x) in enumerate(top):
        y = 10 + i * row
        out.append(f'<g class="frow" data-s="{e(sector_of.get(t, "Other"))}">' + text(L - 6, y + 11, t, "lbl", "end")
                   + hbar(L, X(x["times"]), y + 2, 11, HL if t in flagged else OTHER,
                          f"{t}: {x['recent_total']} articles in 3 days, {x['times']:.1f}x its normal ({x['normal_avg']:.1f}/day)")
                   + text(X(x["times"]) + 5, y + 11, f"{x['times']:.1f}x") + "</g>")
    xr = X(ns.SPIKE[0])
    out.append(f'<line x1="{xr:.1f}" x2="{xr:.1f}" y1="6" y2="{h - 16}" class="ref"/>')
    out.append(text(xr, h - 4, f"{ns.SPIKE[0]}x normal", "lbl", "middle"))
    table = ('<table class="vtable"><thead><tr><th>Company</th><th>Articles, last 3 days</th><th>Normal per day</th><th>Times normal</th></tr></thead><tbody>'
             + "".join(f'<tr data-s="{e(sector_of.get(t, "Other"))}"><td>{e(t)}</td><td>{x["recent_total"]}</td><td>{x["normal_avg"]:.1f}</td><td>{x["times"]:.1f}x</td></tr>' for t, x in ok)
             + "</tbody></table>")
    return svg(W, h, "News volume vs normal, top 15 companies", out), table, missing


def chart_shorts(c):
    """Off-exchange short volume share: the last trading days as a gray line, the 20-day average as a white
    dashed line, the flagged latest day as an amber dot."""
    pts = c["points"]
    vals = [v for _, v in pts] + [c["avg"]]
    lo, hi = max(0, min(vals) - 5), min(100, max(vals) + 5)
    L, R, T, B, h = 36, W - 70, 12, 100, 120
    X = lambda i: scale(i, 0, len(pts) - 1, L, R)
    Y = lambda v: scale(v, lo, hi, B, T)
    out = []
    step = nice_step(hi - lo, 3)
    v = math.ceil(lo / step) * step
    while v <= hi:
        out.append(f'<line x1="{L}" x2="{R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/>')
        out.append(text(L - 6, Y(v) + 4, f"{v:.0f}%", "", "end")); v += step
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(sh):.1f}" for i, (_, sh) in enumerate(pts[:-1]))
    path += f" L{X(len(pts) - 1):.1f},{Y(pts[-1][1]):.1f}"
    out.append(f'<path d="{path}" fill="none" stroke="{OTHER}" stroke-width="2" stroke-linejoin="round"/>')
    for i, (d, sh) in enumerate(pts[:-1]):
        out.append(mark(f'<circle cx="{X(i):.1f}" cy="{Y(sh):.1f}" r="9" fill="transparent"/>', f"{nice(d)}: {sh:.1f}% short"))
    ya = Y(c["avg"])
    out.append(f'<line x1="{L}" x2="{R}" y1="{ya:.1f}" y2="{ya:.1f}" class="ref" stroke-dasharray="4 3"/>')
    out.append(text(R + 6, ya + 4, f"avg {c['avg']:.0f}%", "lbl"))
    d, sh = pts[-1]
    flagged = c.get("flagged", True)
    out.append(dot(X(len(pts) - 1), Y(sh), 6, HL if flagged else OTHER, f"{nice(d)}: {sh:.1f}% short" + (" (flagged)" if flagged else "")))
    out.append(text(X(len(pts) - 1) + 9, Y(sh) - 6, f"{sh:.0f}%", "lbl strong"))
    for i in (0, len(pts) - 1):
        dd = fd.to_date(pts[i][0])
        out.append(text(X(i), h - 4, f"{dd:%b} {dd.day}", "", "middle"))
    return svg(W, h, "Off-exchange short volume share by day", out)


def shares(n):
    """12,345,678 -> 12.3M: short enough for a chart label."""
    for cut, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= cut:
            return f"{n / cut:.1f}{unit}"
    return f"{n:,.0f}"


def chart_short_interest(c):
    """Shares sold short on each settlement date: one gray bar per report, newest at the bottom; the newest is
    amber when it's a finding. The days-to-cover figure sits next to each bar."""
    pts = c["points"]                         # [(date, shares short, days to cover)] oldest first
    w = 380                                   # drawn narrow: it sits in a third-width deep-dive column
    L, R, row, top = 78, w - 104, 24, 4
    h = top + row * len(pts) + 6
    m = max(p[1] for p in pts) or 1
    X = lambda v: scale(v, 0, m, L, R)
    out = []
    for i, (d, n, dtc) in enumerate(pts):
        y = top + i * row + 5
        last = i == len(pts) - 1
        color = HL if last and c.get("flagged") else OTHER
        out.append(text(L - 10, y + 11, nice(d), "lbl strong" if last else "lbl", "end"))
        out.append(hbar(L, X(n), y, 14, color, f"{nice(d)}: {n:,} shares sold short, {dtc:.2f} days to cover"
                                                 + (" (flagged)" if color == HL else "")))
        out.append(text(X(n) + 6, y + 11, f"{shares(n)} · {dtc:.1f} days", "lbl strong" if last else "lbl"))
    return svg(w, h, "Shares sold short on each FINRA settlement date", out)


def overview_shorts(sstats, found, sector_of):
    """Latest off-exchange short share minus each company's own 20-day average, top 15."""
    from sources import shorts as ss
    rows = []
    for t, pts in sstats.items():
        if len(pts) >= ss.MIN_DAYS + 1:
            base = pts[:-1][-ss.BASE_DAYS:]
            avg = sum(x[1] for x in base) / len(base)
            rows.append((t, pts[-1][1] - avg, pts[-1][1], avg, pts[-1][0]))
    if not rows:
        return "", ""
    rows.sort(key=lambda r: -r[1])
    flagged = {f["ticker"] for f in found if f["rule"] == "short_volume"}
    top = rows[:15]
    hi = max(max(r[1] for r in top), ss.JUMP[0]) * 1.15
    lo = min(0, min(r[1] for r in top))
    L, R, row = 52, W - 60, 17
    X = lambda v: scale(v, lo, hi, L, R)
    h = 16 + len(top) * row + 18
    out = [f'<line x1="{X(0):.1f}" x2="{X(0):.1f}" y1="6" y2="{h - 16}" class="ref0"/>']
    for i, (t, jump, share, avg, day) in enumerate(top):
        y = 10 + i * row
        out.append(f'<g class="frow" data-s="{e(sector_of.get(t, "Other"))}">' + text(L - 6, y + 11, t, "lbl", "end")
                   + hbar(X(0), X(jump), y + 2, 11, HL if t in flagged else OTHER,
                          f"{t} on {nice(day)}: {share:.1f}% short vs its average {avg:.1f}% ({jump:+.1f} points)")
                   + text(max(X(jump), X(0)) + 5, y + 11, f"{jump:+.1f}") + "</g>")
    xr = X(ss.JUMP[0])
    out.append(f'<line x1="{xr:.1f}" x2="{xr:.1f}" y1="6" y2="{h - 16}" class="ref"/>')
    out.append(text(xr, h - 4, f"+{ss.JUMP[0]} points", "lbl", "middle"))
    table = ('<table class="vtable"><thead><tr><th>Company</th><th>Day</th><th>Short share</th><th>20-day average</th><th>Points above</th></tr></thead><tbody>'
             + "".join(f'<tr data-s="{e(sector_of.get(t, "Other"))}"><td>{e(t)}</td><td>{e(day)}</td><td>{share:.1f}%</td><td>{avg:.1f}%</td><td>{j:+.1f}</td></tr>'
                       for t, j, share, avg, day in rows) + "</tbody></table>")
    return svg(W, h, "Off-exchange short volume share vs each company's average", out), table


def economy_slot():
    """Where the economy numbers go. It's empty in the saved page on purpose: FRED numbers are never saved,
    so the page asks the local server (python3 sec_crawler.py --serve) for fresh ones when it opens."""
    return ('<div class="econ econ-off" id="econ">Economy numbers from FRED (fed funds, 10-year yield, CPI, '
            'unemployment, oil) show here when the dashboard is opened with <code>python3 sec_crawler.py --serve</code>. '
            "They're fetched fresh each time and never saved.</div>")


def chart_stack(c):
    """Convergence: one row per kind of source on a shared date axis; each finding is a dot,
    amber for high, gray otherwise, with its strength in the tooltip."""
    start, end = fd.to_date(c["start"]), fd.to_date(c["end"])
    span = max(1, (end - start).days)
    L, R, row = 110, W - 16, 26
    X = lambda d: scale((fd.to_date(d) - start).days, 0, span, L, R)
    h = 10 + len(c["rows"]) * row + 22
    out = []
    for i, r in enumerate(c["rows"]):
        y = 10 + i * row + row / 2
        out.append(f'<line x1="{L}" x2="{R}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>')
        out.append(text(L - 8, y + 4, r["kind"], "lbl", "end"))
        for pt in r["points"]:
            out.append(dot(X(pt["date"]), y, 6 if pt["strength"] == "high" else 5, HL if pt["strength"] == "high" else OTHER,
                           f"{nice(pt['date'])} · {pt['strength']}: {pt['text']}"))
    out.append(text(L, h - 4, nice(start), "", "start"))
    out.append(text(R, h - 4, nice(end), "", "end"))
    return svg(W, h, "Findings by kind of source over time", out)


def overview_convergence(scores, found, sector_of):
    """Companies by how many independent kinds of source had findings in their busiest 30 days (top 15)."""
    rows = sorted(((t, x) for t, x in scores.items() if x.get("independent", 0) >= 1),
                  key=lambda kv: (-kv[1]["independent"], -len(kv[1]["kinds"]), kv[0]))[:15]
    if not rows:
        return "", ""
    flagged = {f["ticker"] for f in found if f["rule"] == "convergence"}
    hi = max(3, max(x["independent"] for _, x in rows))
    L, R, row = 52, W - 150, 17
    X = lambda v: scale(v, 0, hi, L, R)
    h = 16 + len(rows) * row + 18
    out = []
    for i, (t, x) in enumerate(rows):
        y = 10 + i * row
        out.append(f'<g class="frow" data-s="{e(sector_of.get(t, "Other"))}">' + text(L - 6, y + 11, t, "lbl", "end")
                   + hbar(L, X(x["independent"]), y + 2, 11, HL if t in flagged else OTHER,
                          f"{t}: {x['independent']} independent kind(s) between {nice(x['start'])} and {nice(x['end'])}: {', '.join(x['kinds'])}")
                   + text(X(x["independent"]) + 5, y + 11, trunc(", ".join(x["kinds"]), 30), "dimtxt") + "</g>")
    for v in range(1, hi + 1):
        out.append(text(X(v), h - 4, str(v), "", "middle"))
    table = ('<table class="vtable"><thead><tr><th>Company</th><th>Independent kinds</th><th>Kinds</th><th>Window</th></tr></thead><tbody>'
             + "".join(f'<tr data-s="{e(sector_of.get(t, "Other"))}"><td>{e(t)}</td><td>{x["independent"]}</td><td>{e(", ".join(x["kinds"]))}</td>'
                       f'<td>{e(x["start"])} to {e(x["end"])}</td></tr>' for t, x in sorted(scores.items(), key=lambda kv: -kv[1].get("independent", 0)))
             + "</tbody></table>")
    return svg(W, h, "Companies by independent kinds of source", out), table


def chart_share(c):
    """One or two horizontal bars on a 0..max% scale: this period highlighted, the year-earlier one gray."""
    items = c["items"]
    L, R, row, top = 190, W - 90, 28, 4
    h = top + row * len(items) + 20
    m = max(1, max(i["pct"] for i in items) * 1.15)
    X = lambda p: scale(clamp(p, 0, m), 0, m, L, R)
    out = [f'<line x1="{L}" x2="{L}" y1="{top}" y2="{h - 16}" class="ref"/>', text(L, h - 4, "0%", "", "middle")]
    for i, it in enumerate(items):
        y = top + i * row + 7
        out.append(text(L - 10, y + 11, it["label"], "lbl", "end"))
        out.append(hbar(L, X(it["pct"]), y, 14, HL if it["hl"] else OTHER, f"{it['label']}: {fd.money(it['value'])} = {it['pct']:.1f}% of revenue"))
        out.append(text(X(it["pct"]) + 6, y + 11, f"{it['pct']:.1f}% · {fd.money(it['value'])}", "lbl"))
    return svg(W, h, c.get("unit", ""), out)


def chart_rfdiff(c):
    """One bar split into carried-over (gray), added (teal) and removed (orange) sentences,
    then the changed passages themselves: added with a teal edge, removed struck through in orange."""
    total = max(1, c["kept"] + c["n_added"] + c["n_removed"])
    x, parts = 0.0, []
    for n, color, what in ((c["kept"], OTHER, "carried over"), (c["n_added"], BUY, "added"), (c["n_removed"], SALE, "removed")):
        if n:
            w = n / total * W
            parts.append(mark(f'<rect x="{x:.1f}" y="6" width="{max(2, w - 2):.1f}" height="16" rx="3" fill="{color}"/>',
                              f"{n} sentence{'s' if n != 1 else ''} {what}"))
            if w > 70:
                parts.append(text(x + 6, 18, f"{n} {what}", "lbl-in"))
            x += w
    bar = svg(W, 28, f"{c['n_added']} added, {c['n_removed']} removed, {c['kept']} carried over", "".join(parts))
    rows = "".join(f'<li class="rf-add"><span>+ p. {x["page"]}</span>{e(x["text"])}{"…" if len(x["text"]) >= 300 else ""}</li>' for x in c["added"])
    rows += "".join(f'<li class="rf-rem"><span>− p. {x["page"]}</span><s>{e(x["text"])}{"…" if len(x["text"]) >= 300 else ""}</s></li>' for x in c["removed"])
    return bar + f'<ul class="rf-list">{rows}</ul>'


def chart_funds(c):
    """Big funds (13F): how many funds reported the company, the quarter before (gray) and the latest (colored)."""
    hi = max(c["before"], c["now"])
    L, R = 150, W - 64
    out = []
    for i, (label, day, n, color) in enumerate((("Quarter before", c["before_day"], c["before"], OTHER),
                                                 ("Latest quarter", c["day"], c["now"], BUY if c["now"] >= c["before"] else SALE))):
        y = 6 + i * 28
        out.append(text(L - 10, y + 11, label, "lbl", "end"))
        out.append(hbar(L, scale(n, 0, hi, L, R), y, 14, color, f"{n:,} funds on {nice(day)}"))
        out.append(text(scale(n, 0, hi, L, R) + 6, y + 11, f"{n:,}", "lbl"))
    return svg(W, 64, "Number of funds reporting the company", out)


def chart_quote(c):
    """The sentence the red flag was found in, with its page, exactly as written."""
    return "".join(f'<blockquote class="fd-quote">{e(q["text"])}<cite>p. {q["page"]}</cite></blockquote>' for q in c["quotes"][:2])


CHARTS = {"market": chart_market, "share": chart_share, "trades": chart_trades, "sales": chart_sales, "bars": chart_bars, "strip": chart_strip, "timeline": chart_timeline,
          "rfdiff": chart_rfdiff, "quote": chart_quote, "lines": chart_lines, "news": chart_news, "shorts": chart_shorts, "stack": chart_stack,
          "short_interest": chart_short_interest, "funds": chart_funds}
LEGENDS = {"timeline": f'<div class="vlegend"><span><i style="color:{BUY}">▲</i> buys (above the line)</span>'
                       f'<span><i style="color:{SALE}">▼</i> sales (below)</span></div>',
           "rfdiff": f'<div class="vlegend"><span><i style="color:{BUY}">■</i> added (+)</span><span><i style="color:{SALE}">■</i> removed (−, struck through)</span>'
                     f'<span><i style="color:{OTHER}">■</i> carried over</span></div>'}


# ---------------- the two overview charts ----------------

def overview_sectors(stats, found, sector_order):
    """Every company's revenue growth, one row per sector, with the sector median."""
    outliers = {f["ticker"] for f in found if f["rule"] == "sector_outlier"}
    rows = [s for s in sector_order if s in stats]
    vals = [p for s in rows for p in stats[s]["growth"].values()] + [0]
    lo, hi = max(-60, min(vals)), min(120, max(vals))
    step = nice_step(hi - lo)
    lo, hi = math.floor(lo / step) * step, math.ceil(hi / step) * step
    L, R, row, top = 158, WIDE - 112, 30, 30
    h = top + row * len(rows) + 8
    X = lambda p: scale(clamp(p, lo, hi), lo, hi, L, R)
    out, labels = [], []
    v = lo
    while v <= hi + 1e-9:
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{top - 8}" y2="{h - 4}" class="{"ref0" if v == 0 else "grid"}"/>')
        out.append(text(X(v), top - 14, f"{v:+.0f}%" if v else "0%", "", "middle"))
        v += step
    out.append(text(WIDE - 4, top - 14, "with data", "", "end"))
    for i, s in enumerate(rows):
        st, y = stats[s], top + i * row + row / 2
        out.append(f'<g class="frow" data-s="{e(s)}">')
        out.append(text(L - 10, y + 4, s, "lbl", "end"))
        total = len(st["growth"]) + len(st["missing"])
        out.append(text(WIDE - 4, y + 4, f"{len(st['growth'])} of {total}" + (" · no median" if st["median"] is None else ""), "", "end"))
        if st["median"] is not None:
            xm = X(st["median"])
            out.append(mark(f'<rect x="{xm - 5:.1f}" y="{y - 11:.1f}" width="10" height="22" fill="transparent"/>'
                            f'<line x1="{xm:.1f}" x2="{xm:.1f}" y1="{y - 9:.1f}" y2="{y + 9:.1f}" class="med"/>',
                            f"{s} median: {fd.pct(st['median'])}"))
        for t, p in sorted(st["growth"].items(), key=lambda kv: kv[0] in outliers):   # highlighted ones drawn last, on top
            hot = t in outliers
            off = p < lo or p > hi
            tip = f"{t} ({s}): revenue {fd.pct(p)} vs a year earlier" + (f", sector median {fd.pct(st['median'])}" if st["median"] is not None else "") + (" · off the scale" if off else "")
            out.append(dot(X(p), y, 6 if hot else 4.5, HL if hot else OTHER, tip, f'data-t="{e(t)}"'))
            if hot or off:
                labels.append((X(p), y, f"{t}" + (f" {fd.pct(p)}" if off else ""), "lbl strong" if hot else "lbl"))
        out.append("</g>")
    out += place_labels(labels, R + 40, spots=((0, -10, "middle"), (0, 20, "middle"), (9, 4, "start"), (-9, 4, "end")))
    table = "".join(
        f'<tr data-s="{e(s)}"><td>{e(s)}</td><td>{fd.pct(stats[s]["median"]) if stats[s]["median"] is not None else "—"}</td>'
        f'<td>{e(", ".join(f"{t} {fd.pct(p)}" for t, p in sorted(stats[s]["growth"].items(), key=lambda kv: -kv[1])))}</td>'
        f'<td>{e(", ".join(stats[s]["missing"]) or "—")}</td></tr>' for s in rows)
    return (svg(WIDE, h, "Revenue growth by company, grouped by sector", out),
            f'<table class="vtable"><thead><tr><th>Sector</th><th>Median</th><th>Companies</th><th>No figure</th></tr></thead><tbody>{table}</tbody></table>')


def overview_scatter(filings, sector_of, found):
    """Revenue change vs net income change for each company's latest report."""
    split = {f["ticker"] for f in found if f["rule"] == "revenue_profit_split"}
    pts, left_out = [], []
    for t, f in fd.latest_reports([f for f in filings if f["ticker"] in sector_of]).items():
        nums = {n["label"]: n for n in f["numbers"]}
        rev, ni = nums.get("Revenue"), nums.get("Net income")
        if not (rev and ni and "pct" in rev and "pct" in ni and rev["now_end"] == ni["now_end"]):
            continue
        if min(rev["before"], rev["now"], ni["before"], ni["now"]) <= 0:
            left_out.append(t)   # a % change across a loss reads backwards, so don't plot it
            continue
        pts.append((t, rev["pct"], ni["pct"], fd.period_words(rev)))
    if not pts:
        return "", "", ""
    H = 330
    L, R, T, B = 56, WIDE - 16, 16, H - 44
    def dom(vs):
        lo, hi = max(-100, min(vs + [0])), min(100, max(vs + [0]))
        st = nice_step(hi - lo, 4)
        return math.floor(lo / st) * st, math.ceil(hi / st) * st, st
    xlo, xhi, xs = dom([p[1] for p in pts])
    ylo, yhi, ys = dom([p[2] for p in pts])
    X = lambda v: scale(clamp(v, xlo, xhi), xlo, xhi, L, R)
    Y = lambda v: scale(clamp(v, ylo, yhi), ylo, yhi, B, T)
    out = []
    v = xlo
    while v <= xhi + 1e-9:
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{T}" y2="{B}" class="{"ref0" if v == 0 else "grid"}"/>')
        out.append(text(X(v), B + 16, f"{v:+.0f}%" if v else "0%", "", "middle"))
        v += xs
    v = ylo
    while v <= yhi + 1e-9:
        out.append(f'<line x1="{L}" x2="{R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="{"ref0" if v == 0 else "grid"}"/>')
        out.append(text(L - 8, Y(v) + 4, f"{v:+.0f}%" if v else "0%", "", "end"))
        v += ys
    out += [text((L + R) / 2, H - 6, "Revenue change vs a year earlier", "lbl", "middle"),
            f'<text transform="translate(14 {(T + B) / 2:.0f}) rotate(-90)" text-anchor="middle" class="lbl">Net income change</text>',
            text(L + 6, T + 12, "Revenue down, profit up", "dimtxt"), text(R - 6, T + 12, "Both up", "dimtxt", "end"),
            text(L + 6, B - 6, "Both down", "dimtxt"), text(R - 6, B - 6, "Revenue up, profit down", "dimtxt", "end")]
    labels = []
    for t, rx, ny, per in sorted(pts, key=lambda p: p[0] in split):
        # amber only when it's net income that moved the other way (a split can be about operating income instead)
        hot, off = t in split and (rx > 0) != (ny > 0), not (xlo <= rx <= xhi and ylo <= ny <= yhi)
        tip = f"{t}: revenue {fd.pct(rx)}, net income {fd.pct(ny)} ({per})" + (" · off the scale, drawn at the edge" if off else "")
        attrs = f'data-s="{e(sector_of.get(t, ""))}" data-t="{e(t)}"'
        if off:   # hollow ring = the real value is past the edge of the chart
            out.append(mark(f'<circle cx="{X(rx):.1f}" cy="{Y(ny):.1f}" r="12" fill="transparent"/><circle cx="{X(rx):.1f}" cy="{Y(ny):.1f}" r="5" fill="none" stroke="{HL if hot else OTHER}" stroke-width="2"/>', tip, attrs))
        else:
            out.append(dot(X(rx), Y(ny), 6 if hot else 4.5, HL if hot else OTHER, tip, attrs))
        if hot:
            labels.append((X(rx), Y(ny), t, "lbl strong"))
    # the points furthest from the middle get their labels first; the crowded middle is what gets left off
    out += place_labels(sorted(labels, key=lambda l: -abs(l[0] - X(0)) - abs(l[1] - Y(0))), WIDE)
    note = (f"Left out because one of the periods was a loss, so a % change would read backwards: {', '.join(sorted(left_out))}."
            if left_out else "")
    table = "".join(f'<tr data-s="{e(sector_of.get(t, ""))}"><td>{e(t)}</td><td>{fd.pct(rx)}</td><td>{fd.pct(ny)}</td><td>{e(per)}</td></tr>'
                    for t, rx, ny, per in sorted(pts))
    return (svg(WIDE, H, "Revenue change against net income change, one dot per company", out),
            f'<table class="vtable"><thead><tr><th>Company</th><th>Revenue</th><th>Net income</th><th>Period</th></tr></thead><tbody>{table}</tbody></table>',
            note)


# ---------------- the whole section ----------------

def overview_accounting(coverage, sector_of, sector_order):
    """The five accounting checks x every company: amber = flagged, gray = checked and nothing stood out,
    outline only = the company doesn't report the numbers (banks mostly). Companies run in sector order."""
    from findings import accounting as fa
    tickers = sorted(coverage, key=lambda t: (sector_order.index(sector_of[t]) if sector_of.get(t) in sector_order else 99, t))
    if not tickers:
        return "", ""
    L, top, row = 150, 10, 26
    cw = (W - L - 4) / len(tickers)
    out = []
    for i, check in enumerate(fa.CHECKS):
        y = top + i * row
        out.append(text(L - 8, y + 13, check, "lbl", "end"))
        for j, t in enumerate(tickers):
            st = coverage[t].get(check, "not reported")
            x = L + j * cw
            if st.startswith("flag"):
                fill, stroke, what = HL, "none", f"flagged ({st.split(':')[1]})"
            elif st == "checked":
                fill, stroke, what = OTHER, "none", "checked, nothing stood out"
            else:
                fill, stroke, what = "none", "var(--line)", st
            out.append(f'<g class="frow" data-s="{e(sector_of.get(t, "Other"))}">' + mark(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(1.5, cw - 1.5):.1f}" height="18" rx="1.5" fill="{fill}" stroke="{stroke}"/>',
                f"{t} · {check}: {what}") + "</g>")
    h = top + len(fa.CHECKS) * row + 14
    out.append(text(L, h - 2, f"{len(tickers)} companies, grouped by sector", "dimtxt"))
    table = ('<table class="vtable"><thead><tr><th>Company</th>' + "".join(f"<th>{e(c)}</th>" for c in fa.CHECKS) + "</tr></thead><tbody>"
             + "".join(f'<tr data-s="{e(sector_of.get(t, "Other"))}"><td>{e(t)}</td>'
                       + "".join(f"<td>{e(coverage[t].get(c, 'not reported').replace('flag:', 'flagged: '))}</td>" for c in fa.CHECKS) + "</tr>"
                       for t in tickers) + "</tbody></table>")
    return svg(W, h, "Accounting checks for every company", out), table


def strength_badge(s):
    n = fd.STRENGTH_RANK[s]
    return f'<span class="str {s}" title="Strength: {s}">{"<i></i>" * n}{"<i class=off></i>" * (3 - n)}{s.capitalize()}</span>'


CAL_WEEKS = 52
CAL_STEPS = (100_000, 1_000_000, 10_000_000)   # net $ per week: under $100K, $100K-1M, $1-10M, $10M+


def overview_calendar(filings, sector_of, sector_order, today=None):
    """Insider-trade calendar: one row per sector, one column per week for a year. Each cell is that week's open-market
    buys minus sales in the saved Form 4s: teal = more bought, orange = more sold, stronger color = more money,
    faint = none."""
    today = today or date.today()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=CAL_WEEKS - 1)   # the Monday 51 weeks back
    cells = {}
    for tr in fd.insider_trades(filings, {"P", "S"}):
        s = sector_of.get(tr["ticker"])
        wk = (tr["date"] - start).days // 7
        if s is None or not 0 <= wk < CAL_WEEKS or not tr["value"]:
            continue
        c = cells.setdefault((s, wk), {"buy": 0.0, "sale": 0.0, "n": 0, "tickers": set()})
        c["buy" if tr["code"] == "P" else "sale"] += tr["value"]
        c["n"] += 1
        c["tickers"].add(tr["ticker"])
    if not cells:
        return "", ""
    rows = [s for s in sector_order if any(k[0] == s for k in cells)]
    L, top, row, R = 150, 26, 17, WIDE - 8
    cw = (R - L) / CAL_WEEKS
    h = top + row * len(rows) + 30
    out = []
    starts, month = [], None
    for wk in range(CAL_WEEKS):   # the week each month starts in
        d = start + timedelta(weeks=wk)
        if d.month != month:
            month = d.month
            starts.append((wk, d.strftime("%b")))
    if len(starts) > 1 and starts[1][0] - starts[0][0] < 4:
        starts = starts[1:]   # the first month is only a sliver of a few weeks: its label would crowd the next
    for wk, label in starts:
        if wk < CAL_WEEKS - 2:
            out.append(text(L + wk * cw, top - 9, label, "", "start"))
    for i, s in enumerate(rows):
        y = top + i * row
        out.append(f'<g class="frow" data-s="{e(s)}">')
        out.append(text(L - 10, y + row / 2 + 4, s, "lbl", "end"))
        for wk in range(CAL_WEEKS):
            x = L + wk * cw
            c = cells.get((s, wk))
            if not c:
                out.append(f'<rect x="{x + 1:.1f}" y="{y + 1:.1f}" width="{cw - 2:.1f}" height="{row - 2:.1f}" rx="2" class="cal0"/>')
                continue
            net = c["buy"] - c["sale"]
            step = sum(1 for v in CAL_STEPS if abs(net) >= v)   # 0..3
            color = BUY if net > 0 else SALE if net < 0 else OTHER
            week = start + timedelta(weeks=wk)
            tip = (f"{s}, week of {nice(week)}: " + ", ".join(p for p in (
                f"bought {fd.money(c['buy'])}" if c["buy"] else "", f"sold {fd.money(c['sale'])}" if c["sale"] else "") if p)
                + f" ({c['n']} trade line{'s' if c['n'] != 1 else ''}: {', '.join(sorted(c['tickers']))})")
            out.append(mark(f'<rect x="{x + 1:.1f}" y="{y + 1:.1f}" width="{cw - 2:.1f}" height="{row - 2:.1f}" rx="2" '
                            f'fill="{color}" opacity="{0.3 + 0.7 * step / 3:.2f}"/>', tip))
        out.append("</g>")
    # legend: the four steps for each side, in the text color, swatches carry the color
    ly = h - 12
    lx = L
    for label, color, room in (("more sold", SALE, 64), ("more bought", BUY, 80)):   # room: the label's width
        out.append(text(lx, ly + 4, label, "", "start"))
        lx += room
        for step in range(4):
            out.append(f'<rect x="{lx:.1f}" y="{ly - 6:.1f}" width="10" height="10" rx="2" fill="{color}" opacity="{0.3 + 0.7 * step / 3:.2f}"/>')
            lx += 13
        lx += 18
    out.append(text(lx, ly + 4, "stronger color = more money", "", "start"))
    table = "".join(
        f'<tr data-s="{e(s)}"><td>{e(nice(start + timedelta(weeks=wk)))}</td><td>{e(s)}</td><td>{fd.money(c["buy"]) if c["buy"] else "—"}</td>'
        f'<td>{fd.money(c["sale"]) if c["sale"] else "—"}</td><td>{e(", ".join(sorted(c["tickers"])))}</td></tr>'
        for (s, wk), c in sorted(cells.items(), key=lambda kv: (-kv[0][1], kv[0][0])))
    return (svg(WIDE, h, "Insider buys and sales by sector and week, last 12 months", out),
            f'<table class="vtable"><thead><tr><th>Week of</th><th>Sector</th><th>Bought</th><th>Sold</th><th>Companies</th></tr></thead><tbody>{table}</tbody></table>')


def overview_margins(market, medians, found, sector_of, sector_order):
    """Sector side-by-sides: every company's operating margin, one small panel per sector on the same scale,
    with the middle of all large companies as a dashed line."""
    if not market:
        return "", ""
    # amber only where the operating margin itself is in the top or bottom 2% (the same cut the findings use)
    flagged = {t for t, p in market.items() if (m := p["measures"].get("op_margin")) and not 2 < m["pct"] < 98}
    rows = {}
    for t, p in market.items():
        m = p["measures"].get("op_margin")
        if m and sector_of.get(t):
            rows.setdefault(sector_of[t], []).append((t, m["value"], p["period"]))
    if not rows:
        return "", ""
    periods = sorted({p for r in rows.values() for _, _, p in r}, reverse=True)
    med = medians.get(f"{periods[0]}|op_margin")
    vals = [v for r in rows.values() for _, v, _ in r] + [0, med or 0]
    lo, hi = min(-10, math.floor(min(vals) / 10) * 10), max(60, math.ceil(max(vals) / 10) * 10)
    PW, L, rh, top = 250, 46, 15, 22
    X = lambda v: scale(clamp(v, lo, hi), lo, hi, L, PW - 34)
    panels = []
    for s in [s for s in sector_order if s in rows]:
        items = sorted(rows[s], key=lambda r: -r[1])
        h = top + rh * len(items) + 6
        out = [text(4, 13, s, "lbl strong", "start")]
        for v in (0, med) if med is not None else (0,):
            out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{top - 4}" y2="{h - 2:.1f}" class="{"ref0" if v == 0 else "ref"}"'
                       + (' stroke-dasharray="3 3"' if v else "") + "/>")
        for i, (t, v, period) in enumerate(items):
            y = top + i * rh
            hot = t in flagged
            out.append(text(L - 6, y + 9, t, "lbl" + (" strong" if hot else ""), "end"))
            out.append(hbar(X(0), X(v), y + 2, rh - 5, HL if hot else OTHER,
                            f"{t}: operating margin {v:.1f}% ({period}); all large companies' middle: {med:.1f}%" if med is not None
                            else f"{t}: operating margin {v:.1f}% ({period})"))
            out.append(text(PW - 2, y + 9, f"{v:.0f}%", "", "end"))
        panels.append(f'<div class="smpanel">{svg(PW, h, f"Operating margin, {s}", out)}</div>')
    table = "".join(f'<tr data-s="{e(s)}"><td>{e(s)}</td><td>{e(t)}</td><td>{v:.1f}%</td><td>{e(p)}</td></tr>'
                    for s in sector_order if s in rows for t, v, p in sorted(rows[s], key=lambda r: -r[1]))
    return ('<div class="smgrid">' + "".join(panels) + "</div>",
            f'<table class="vtable"><thead><tr><th>Sector</th><th>Company</th><th>Operating margin</th><th>Quarter</th></tr></thead><tbody>{table}</tbody></table>')


def owners_block(t, filings):
    """5%+ owners from the saved 13G / 13D filings: each owner's latest share, and the one before if saved."""
    rows = [r for r in fd.stake_filings(filings) if r["f"]["ticker"] == t]
    if not rows:
        return ('<div class="dd-b"><h4>5%+ owners</h4><p class="muted small">No 13G or 13D filings in the SEC\'s newer format saved '
                "for this company.</p></div>")
    latest = {}
    for r in rows:   # oldest first, so the last one per owner wins and the one before becomes "before"
        prev = latest.get(r["key"])
        latest[r["key"]] = {**r, "before": prev["owner"]["pct"] if prev else None}
    items = sorted(latest.values(), key=lambda r: -r["owner"]["pct"])[:8]
    hi = max(10, max(r["owner"]["pct"] for r in items))
    L, R, rh, top = 170, W - 60, 20, 6
    X = lambda v: scale(v, 0, hi, L, R)
    out = [f'<line x1="{X(5):.1f}" x2="{X(5):.1f}" y1="0" y2="{top + rh * len(items):.0f}" class="ref" stroke-dasharray="3 3"/>']
    for i, r in enumerate(items):
        y = top + i * rh
        name, pct, before = fd.plain_name(r["owner"]["name"]), r["owner"]["pct"], r["before"]
        out.append(text(L - 8, y + 12, trunc(name, 26), "lbl", "end"))
        tip = f"{name}: {pct:g}% as of {nice(r['day'])}" + (f", {before:g}% in the filing before" if before is not None else "")
        out.append(hbar(X(0), X(pct), y + 4, rh - 8, SALE if before is not None and pct < before else BUY if before is not None and pct > before else OTHER, tip))
        if before is not None and before != pct:   # a tick where the stake was before
            out.append(f'<line x1="{X(before):.1f}" x2="{X(before):.1f}" y1="{y + 1}" y2="{y + rh - 1}" stroke="var(--ink)" stroke-width="2"/>')
        out.append(text(R + 6, y + 12, f"{pct:g}%", "", "start"))
    out.append(text(X(5), top + rh * len(items) + 12, "5%", "", "middle"))
    h = top + rh * len(items) + 18
    return ('<div class="dd-b"><h4>5%+ owners <small>latest 13G / 13D per owner; tick = the filing before; '
            f'<i class="sw" style="background:{BUY}"></i>up <i class="sw" style="background:{SALE}"></i>down</small></h4>'
            + svg(W, h, f"Owners of 5% or more of {t}", out) + "</div>")


def funds_block(t, h):
    """Big funds (13F): how many reported holding the company at the last quarter's end, and the ten biggest.
    h: this company's summary from sources/holdings_13f.py, or None."""
    if not h:
        return ('<div class="dd-b"><h4>Big funds (13F)</h4><p class="muted small">No 13F holdings for this company: '
                "no Schedule 13G/13D about it gave its CUSIP (the code funds list it under).</p></div>")
    comparable = h["filers_before"] > 0
    then = (f'; {h["filers_before"]:,} funds and {shares(h["shares_before"])} shares on {nice(h["before"])}' if comparable
            else f"; no fund listed this CUSIP on {nice(h['before'])}, so there's no comparison")
    head = (f'<p class="small">{h["filers"]:,} funds reported {shares(h["shares"])} shares on {nice(h["period"])}{e(then)}.</p>')
    for old in h.get("predecessors", []):   # an old CUSIP of the same company: its own numbers, never added in
        head += (f'<p class="small muted">Under the old CUSIP {e(old["cusip"])} (the SEC\'s 13(f) list marks it removed): '
                 f'{old["filers"]:,} funds and {shares(old["shares"])} shares on {nice(h["period"])}, '
                 f'{old["filers_before"]:,} funds and {shares(old["shares_before"])} shares on {nice(h["before"])}. '
                 "Not added together: the list doesn't say how old shares became new ones.</p>")
    items = h["top"]
    hi = max(x["shares"] for x in items)
    L, R, rh, top = 170, W - 60, 20, 4
    X = lambda v: scale(v, 0, hi, L, R)
    out = []
    for i, x in enumerate(items):
        y = top + i * rh
        name, now, before = fd.plain_name(x["name"]), x["shares"], x["shares_before"]
        out.append(text(L - 8, y + 12, trunc(name, 26), "lbl", "end"))
        tip = (f"{name}: {now:,} shares on {nice(h['period'])}"
               + (f", {before:,} on {nice(h['before'])}" if before is not None else f", none listed on {nice(h['before'])}"))
        color = OTHER if before is None or before == now else BUY if now > before else SALE
        out.append(hbar(X(0), X(now), y + 4, rh - 8, color, tip))
        if before is not None and before != now and before <= hi:
            out.append(f'<line x1="{X(before):.1f}" x2="{X(before):.1f}" y1="{y + 1}" y2="{y + rh - 1}" stroke="var(--ink)" stroke-width="2"/>')
        out.append(text(R + 6, y + 12, shares(now), "", "start"))
    left = (f' {h["left_out"]:,} filer{"s" if h["left_out"] != 1 else ""} left out: their value per share was more than 2x '
            "away from everyone else's (a likely typo in the filing).") if h["left_out"] else ""
    return ('<div class="dd-b"><h4>Big funds (13F) <small>the ten largest holders by shares; tick = the quarter before; '
            f'<i class="sw" style="background:{BUY}"></i>more <i class="sw" style="background:{SALE}"></i>fewer</small></h4>'
            + head + svg(W, top + rh * len(items) + 4, f"Largest fund holders of {t}", out)
            + f'<p class="muted small">From the SEC\'s Form 13F data sets, as filed (not checked by the SEC): original quarterly '
            f"reports only, shares only (no options). Funds file up to 45 days after the quarter ends; one fund can file "
            f"under several names, so the totals can overlap.{e(left)}</p></div>")


def share_words(pct):
    """A percentile as text: whole numbers, except near the ends, where rounding would say 0% or 100%."""
    whole = f"{pct:.0f}"
    return f"{pct:.1f}%" if whole in ("0", "100") and 0 < pct < 100 else f"{whole}%"


SHORT_MEASURES = {"growth": "Revenue growth (1 yr)", "op_margin": "Operating margin", "net_margin": "Profit margin"}


def market_block(t, market, medians, why_not=None):
    """Where the company sits among all large companies on each measure (from SEC frames).
    why_not: the reason it isn't placed, from sources/frames.why_not_placed."""
    p = (market or {}).get(t)
    if not p or not p["measures"]:
        return ('<div class="dd-b"><h4>Among all large companies</h4><p class="muted small">Not placed: '
                + e(why_not or "the SEC's frames data has no comparable quarterly revenue for it") + ".</p></div>")
    from sources import frames as fr
    L, R, rh, top = 170, W - 60, 26, 10
    out = []
    for i, (key, m) in enumerate(p["measures"].items()):
        y = top + i * rh
        out.append(text(L - 8, y + 12, SHORT_MEASURES[key], "lbl", "end"))
        out.append(f'<rect x="{L}" y="{y + 5}" width="{R - L}" height="6" rx="3" class="cal0"/>')
        x = scale(m["pct"], 0, 100, L, R)
        out.append(f'<line x1="{scale(50, 0, 100, L, R):.1f}" x2="{scale(50, 0, 100, L, R):.1f}" y1="{y}" y2="{y + 16}" class="ref"/>')
        val = f"{m['value']:+.1f}%" if key == "growth" else f"{m['value']:.1f}%"
        out.append(dot(x, y + 8, 6, HL if m["pct"] >= 98 or m["pct"] <= 2 else OTHER,
                       f"{t} {fr.MEASURES[key].lower()}: {val}, above {share_words(m['pct'])} of {m['of']} large companies"))
        out.append(text(R + 8, y + 12, val, "", "start"))
    y = top + rh * len(p["measures"])
    out += [text(L, y + 8, "lowest", "", "start"), text(scale(50, 0, 100, L, R), y + 8, "middle", "", "middle"), text(R, y + 8, "highest", "", "end")]
    return (f'<div class="dd-b"><h4>Among all large companies <small>{e(fr.quarter_words(p["period"]))}, '
            f'companies with $1B+ revenue (SEC frames)</small></h4>' + svg(W, y + 14, f"{t} among all large companies", out) + "</div>")



def finding_card(f, watchable):
    try:   # one chart that can't be drawn shouldn't take the whole findings list down with it
        chart = CHARTS[f["chart"]["type"]](f["chart"]) if f["chart"]["type"] in CHARTS else ""
    except Exception as err:
        print(f"  couldn't draw the chart for {f['ticker']} {f['rule']}: {err}")
        chart = ""
    nums = "".join(f'<div><dt>{e(a)}</dt><dd>{e(b)}</dd></div>' for a, b in f["numbers"])
    docs = [a for a in f["docs"] if a in watchable][:4]
    # what the spider needs to read this finding's lines first and end with how it was worked out
    brief = {"text": f["text"], "strength": f["strength"], "why": f["strength_why"], "rule": RULE_TITLES.get(f["rule"], f["rule"]),
             "rule_text": f.get("rule_text", ""), "calc": f.get("calc") or [], "evidence": f.get("evidence") or []}
    watch = (f'<button class="fd-watch" data-docs="{e(json.dumps(docs))}" data-fd="{e(json.dumps(brief))}">Watch the crawler read '
             f'{"it" if len(docs) == 1 else f"the {len(docs)} filings"} ›</button>' if docs
             else '<span class="muted small">No saved filing text to crawl for this one.</span>')
    return f'''
      <article class="fd" data-s="{e(f["sector"])}" data-t="{e(f["ticker"])}" data-r="{e(f["rule"])}" data-str="{f["strength"]}">
        <div class="fd-top">{strength_badge(f["strength"])}<b class="fd-t">{e(f["ticker"])}</b>
          <span class="fd-rule">{e(RULE_TITLES.get(f["rule"], f["rule"]))}</span><span class="fd-date">{e(nice(f["date"]))}</span></div>
        <p class="fd-text">{e(f["text"])}</p>
        <div class="fd-chart">{LEGENDS.get(f["chart"]["type"], "")}{chart}</div>
        <dl class="fd-nums">{nums}</dl>
        <p class="fd-why"><b>Why {e(f["strength"])}:</b> {e(f["strength_why"].split(": ", 1)[-1])}. <span>Rule: {e(f["rule_text"])}.</span>
          {f'<br><span class="fd-note">{e(f["note"])}</span>' if f["note"] else ""}</p>
        <div class="fd-act"><a href="{e(f["link"])}" target="_blank" rel="noopener">Check it on SEC.gov ↗</a>{watch}</div>
      </article>'''


def insider_totals_by_ticker(filings, sector_of):
    """For the tiles: Form 4s with open-market buys, and the value of insider sales, last 12 months."""
    since = date.today() - timedelta(days=365)
    out = {t: {"buys": 0, "sales": 0.0} for t in sector_of}
    seen = set()
    for t in fd.insider_trades([f for f in filings if f["ticker"] in sector_of], {"P", "S"}):
        if t["date"] < since:
            continue
        if t["code"] == "P" and t["accession"] not in seen:
            seen.add(t["accession"])
            out[t["ticker"]]["buys"] += 1
        elif t["code"] == "S":
            out[t["ticker"]]["sales"] += t["value"]
    return out


def render(found, stats, filings, sector_of, sector_order, watchable):
    """The full "What stands out" section. watchable = accessions the crawler can show."""
    counts = {s: sum(1 for f in found if f["strength"] == s) for s in ("high", "medium", "low")}
    rules = {}
    for f in found:
        rules[f["rule"]] = rules.get(f["rule"], 0) + 1
    rule_chips = f'<button class="rchip on" data-r="ALL">All ({len(found)})</button>' + "".join(
        f'<button class="rchip" data-r="{e(r)}">{e(RULE_TITLES.get(r, r))} ({n})</button>' for r, n in rules.items())
    sec_svg, sec_table = overview_sectors(stats, found, sector_order)
    sc_svg, sc_table, sc_note = overview_scatter(filings, sector_of, found)
    ac_svg, ac_table = overview_accounting(stats.get("accounting", {}), sector_of, sector_order)
    nw_svg, nw_table, nw_missing = overview_news(stats.get("news", {}), found, sector_of)
    sh_svg, sh_table = overview_shorts(stats.get("shorts", {}), found, sector_of)
    cv_svg, cv_table = overview_convergence(stats.get("convergence", {}), found, sector_of)
    from dashboard import heatmap   # imported here: heatmap.py imports this file
    hm_svg, hm_table = heatmap.findings_heatmap(found, sector_of)
    cal_svg, cal_table = overview_calendar(filings, sector_of, sector_order)
    mg_html, mg_table = overview_margins(stats.get("market"), stats.get("market_medians", {}), found, sector_of, sector_order)
    heatcard = (f'''<figure class="vcard vwide"><figcaption><b>Findings by week</b><span>The busiest companies over the last
          12 weeks. Each square is shaded by the strongest finding that week; the number is each company's total.
          "Several sources lined up" isn't counted again here. Click a square to open the company.{heatmap.heat_legend()}</span></figcaption>{hm_svg}
          <details><summary>Show as a table</summary>{hm_table}</details></figure>''' if hm_svg else "")
    calcard = (f'''<figure class="vcard vwide"><figcaption><b>Insider trades by week</b><span>Open-market buys minus sales in the saved
          Form 4s, by sector, for the last 12 months. Saved Form 4s: all since the newest SEC insider data set, fewer before, so this is not every trade.</span></figcaption>{cal_svg}
          <details><summary>Show as a table</summary>{cal_table}</details></figure>''' if cal_svg else "")
    mgcard = (f'''<figure class="vcard vwide"><figcaption><b>Operating margin, sector by sector</b><span>Each company's latest quarter in the
          SEC's frames data, all panels on the same scale. Dashed line: the middle of all companies with $1B+ revenue; amber: in the top or
          bottom 2% of them. Banks aren't shown: they don't report operating income.</span></figcaption>{mg_html}
          <details><summary>Show as a table</summary>{mg_table}</details></figure>''' if mg_html else "")
    convcard = (f'''<figure class="vcard vwide"><figcaption><b>Where several sources line up</b><span>Each company's busiest 30 days: how many
          independent kinds of source (insider trades, 5%+ owners, filing text, financials, 8-K, news{'' if stats.get('public') else ', short selling'}) had findings. Kinds from the same filing count once.
          Amber = 2+ in the last four months. Lined up in time only; not a cause, not a prediction.</span></figcaption>{cv_svg}
          <details><summary>Show as a table</summary>{cv_table}</details></figure>''' if cv_svg else "")
    shortcard = (f'''<figure class="vcard"><figcaption><b>Off-exchange short volume vs normal</b><span>Latest trading day's short share of the volume
          reported to FINRA, minus each company's own 20-day average (points). Top 15; amber ones are findings. Short volume is not short interest.</span></figcaption>{sh_svg}
          <details><summary>Show as a table</summary>{sh_table}</details></figure>''' if sh_svg else "")
    newscard = (f'''<figure class="vcard"><figcaption><b>News vs normal</b><span>English-language headlines naming each company over the last
          3 full days, as a multiple of its own normal (the 11 days before). Top 15; amber ones are findings. Source: GDELT.</span></figcaption>{nw_svg}
          {f'<p class="vnote">No news yet for: {e(", ".join(nw_missing))} (GDELT refused or hasn\'t been asked yet).</p>' if nw_missing else ""}
          <details><summary>Show as a table</summary>{nw_table}</details></figure>''' if nw_svg else
        '''<figure class="vcard"><figcaption><b>News vs normal</b><span>Source: GDELT.</span></figcaption>
          <p class="vnote">No news counted yet: GDELT refused requests (HTTP 429, too many requests) on the last check.
          The crawler tries again on its next check, at most once every 6 hours per company.</p></figure>''' if nw_missing else "")
    accounting = (f'''<figure class="vcard"><figcaption><b>Accounting checks</b><span>Each square is a company: <i class="sw" style="background:{HL}"></i>flagged,
          <i class="sw" style="background:{OTHER}"></i>checked and nothing stood out, <i class="sw sw-o"></i>numbers not reported
          (most banks don't tag these). Needs 6+ quarters of history.</span></figcaption>{ac_svg}
          <details><summary>Show as a table</summary>{ac_table}</details></figure>''' if ac_svg else "")
    totals = insider_totals_by_ticker(filings, sector_of)
    tiles = (f'<button type="button" class="ftile fpick on" data-str="ALL" aria-pressed="true"><b id="ftAll">{len(found)}</b><span>Findings</span></button>'
             + "".join(f'<button type="button" class="ftile fpick" data-str="{s}" aria-pressed="false" title="Show only {s}-strength findings"><b id="ft_{s}">{counts[s]}</b><span>{strength_badge(s)}</span></button>'
                       for s in ("high", "medium", "low"))
             + f'<div class="ftile"><b id="ftBuys">{sum(v["buys"] for v in totals.values())}</b><span>Form 4s with open-market insider buys, last 12 months</span></div>'
             + f'<div class="ftile"><b id="ftSales">{fd.money(sum(v["sales"] for v in totals.values()))}</b><span>Insider sales, last 12 months</span></div>')
    cards = "".join(finding_card(f, watchable) for f in found) or '<p class="muted">No findings yet.</p>'
    scatter = (f'''<figure class="vcard"><figcaption><b>Revenue vs net income</b><span>Change vs a year earlier in each company's latest
          report. Dots in the top-left and bottom-right moved opposite ways; amber ones are findings.</span></figcaption>{sc_svg}
          {f'<p class="vnote">{e(sc_note)}</p>' if sc_note else ""}<details><summary>Show as a table</summary>{sc_table}</details></figure>''' if sc_svg else "")
    return f'''
  <section id="findings">
  <div class="sec-h sec-first"><h2>What stands out</h2><p>Strongest first, then newest. Filter by kind of finding below, or by sector above.</p></div>
  <div class="ftiles">{tiles}</div>
  {'' if stats.get('public') else economy_slot()}
  <div class="vgrid">
    {convcard}
    {heatcard}
    {calcard}
    {mgcard}
    <figure class="vcard"><figcaption><b>Revenue growth by sector</b><span>Latest 10-Q or 10-K vs a year earlier. Each dot is a company,
      the white tick is the sector median, amber dots are findings. Periods can differ by company.</span></figcaption>{sec_svg}
      <details><summary>Show as a table</summary>{sec_table}</details></figure>
    {scatter}
    {accounting}
    {newscard}
    {shortcard}
  </div>
  <div class="rchips"><button type="button" class="newonly" id="fStrOff" hidden></button>{rule_chips}</div>
  <div class="fgrid" id="fgrid">{cards}</div>
  <p class="fempty" id="fEmpty" hidden>No findings match these filters.</p>
  <div class="fmore"><button id="fMore" hidden></button></div>
  <p class="fdisc">Findings say what's in the filings, not why it happened or what to do about it. Insider numbers come from the Form 4s
    the crawler saved (all since the newest SEC insider data set, fewer before), so they're not a complete history.</p>
  <script>const INSIDER_TOTALS = {json.dumps(totals)};</script>
  </section>'''


# ---------------- company deep-dive (Stage G) ----------------

def insider_events(filings, ticker, n=10):
    """The company's saved open-market buys and sales, one row per Form 4, newest first, with the share
    of the person's direct holding when the Form 4 gives it."""
    rows = []
    for f in filings:
        ins = f.get("insider")
        if f["ticker"] != ticker or f["form"] != "4" or not ins or ins.get("other_issuer"):
            continue
        for code, kind in (("S", "Sale"), ("P", "Buy")):
            txs = [t for t in ins["txs"] if t["code"] == code]
            if not txs:
                continue
            value, shares = sum(t["value"] for t in txs), sum(t["shares"] for t in txs)
            direct = [t for t in txs if t.get("direct") == "D"]
            after = direct[-1].get("owned_after") if direct else None
            dsh = sum(t["shares"] for t in direct)
            stake = (dsh / (dsh + after) * 100 if code == "S" else dsh / after * 100 if after else None) if after is not None and dsh else None
            rows.append({"date": max(t["date"] for t in txs), "owner": ins["owner"], "role": ins.get("role", ""), "kind": kind,
                         "value": value, "shares": shares, "stake": stake, "plan": ins.get("plan_10b5_1"), "link": f["link"]})
    return sorted(rows, key=lambda r: r["date"], reverse=True)[:n]


# which Workspace tab each deep-dive block belongs to, by the start of its heading (dashboard/workspace.py shows one
# tab at a time; the pop-out deep dive ignores this and shows them all). A block not listed goes on Overview.
WS_TABS = (("Signal timeline", "overview"), ("Free cash flow", "numbers"), ("Quarterly trends", "numbers"),
           ("Among all large companies", "numbers"), ("5%+ owners", "owners"), ("Big funds", "owners"),
           ("Insider", "insiders"), ("News", "news"), ("Off-exchange", "shorts"), ("Short interest", "shorts"),
           ("Recent filings", "filings"), ("Its findings", "findings"))


def ws_tag(block):
    """Add data-ws="<tab>" to one block's opening <div class="dd-b ...">."""
    head = block.split("<h4>", 1)[1] if "<h4>" in block else ""
    tab = next((k for start, k in WS_TABS if head.startswith(start)), None)
    if tab is None:
        tab = "numbers" if "by quarter" in head.split("</h4>")[0] else "overview"
    return block.replace("<div class=\"dd-b", f'<div data-ws="{tab}" class="dd-b', 1)


def deep_dive(t, company, found, stats, filings, news, sector_of):
    """Everything about one company in one panel. Every block says so when its data is missing."""
    from findings import convergence as fc
    mine = [f for f in found if f["ticker"] == t]
    blocks = []
    # 1. signal timeline: every finding in the last 180 days, one row per kind of source
    recent = [f for f in mine if f["rule"] in fc.KIND and fd.to_date(f["date"]) and (date.today() - fd.to_date(f["date"])).days <= 180]
    if recent:
        ds = [fd.to_date(f["date"]) for f in recent]
        rows = [{"kind": k, "points": [{"date": f["date"], "strength": f["strength"], "text": f["text"][:160]} for f in recent if fc.KIND[f["rule"]] == k]}
                for k in fc.KINDS]
        chart = chart_stack({"start": (min(ds) - timedelta(days=5)).isoformat(), "end": min(max(ds) + timedelta(days=5), date.today()).isoformat(),   # a little room, never past today
                             "rows": [r for r in rows if r["points"]]})
        blocks.append(f'<div class="dd-b dd-wide"><h4>Signal timeline <small>findings in the last 180 days, by kind of source</small></h4>{chart}</div>')
    else:
        blocks.append('<div class="dd-b dd-wide"><h4>Signal timeline</h4><p class="muted small">No findings in the last 180 days.</p></div>')
    # 2. quarterly trends
    h = (company or {}).get("history") or {}
    ser = h.get("series", {})
    trends = []
    if len(ser.get("Revenue", [])) >= 2:
        trends.append(("Revenue", "$ billions", [[e_, round(v / 1e9, 2), d] for e_, v, d in ser["Revenue"][-8:]]))
    from findings import accounting as fa
    om = fa.margin_series(ser.get("Revenue", []), ser.get("Operating income", []))
    if len(om) >= 2:
        trends.append(("Operating margin", "% of revenue", om[-8:]))
    if len(ser.get("Diluted shares", [])) >= 2:
        trends.append(("Diluted shares", "millions", [[e_, round(v / 1e6, 1), d] for e_, v, d in ser["Diluted shares"][-8:]]))
    for name, unit, pts in trends:
        blocks.append(f'<div class="dd-b"><h4>{e(name)} <small>by quarter</small></h4>'
                      + chart_lines({"unit": unit, "series": [{"name": name, "hl": False, "points": pts}]}) + "</div>")
    # free cash flow = operating cash flow - capital spending, for quarters that have both (hollow = worked out
    # from year-to-date numbers). Not for banks: their operating cash flow includes trading and lending.
    if sector_of.get(t) in fa.NO_CASH_CHECK:
        blocks.append('<div class="dd-b"><h4>Free cash flow</h4><p class="muted small">Not shown for banks: a bank\'s '
                      'operating cash flow includes its trading and lending, so it says little about the business.</p></div>')
    elif ser.get("Operating cash flow") and ser.get("Capital spending"):
        capex = {p_[0]: p_ for p_ in ser["Capital spending"]}
        fcf = [[e_, round((v - capex[e_][1]) / 1e9, 2), d or capex[e_][2]] for e_, v, d in ser["Operating cash flow"] if e_ in capex]
        if len(fcf) >= 2:
            blocks.append('<div class="dd-b"><h4>Free cash flow <small>by quarter: operating cash flow minus capital spending</small></h4>'
                          + chart_lines({"unit": "$ billions", "series": [{"name": "Free cash flow", "hl": False, "points": fcf[-8:]}]})
                          + '<p class="muted small">Hollow points are worked out from year-to-date cash flow numbers.</p></div>')
    elif h:
        blocks.append('<div class="dd-b"><h4>Free cash flow</h4><p class="muted small">Not reported: this company doesn\'t '
                      'tag operating cash flow and capital spending in a usable way.</p></div>')
    if not trends:
        blocks.append('<div class="dd-b"><h4>Quarterly trends</h4><p class="muted small">'
                      + ("Not reported: this company doesn't tag revenue, operating income or share count in a usable way." if h else "No quarterly history saved yet.") + "</p></div>")
    # 2b. ownership and where it sits among all large companies (13G / 13D filings, SEC frames)
    blocks.append(owners_block(t, filings))
    blocks.append(funds_block(t, (stats.get("holdings_13f") or {}).get(t)))
    blocks.append(market_block(t, stats.get("market"), stats.get("market_medians", {}), stats.get("market_missing", {}).get(t)))
    # 3. insider history
    ev = insider_events(filings, t)
    if ev:
        trs = ""
        for r in ev:
            stake = f"{r['stake']:.0f}%" if r["stake"] is not None else "—"
            plan = {True: "yes", False: "no", None: "—"}[r["plan"]]
            trs += (f'<tr><td>{e(r["date"])}</td><td>{e(r["owner"])}<small>{e(r["role"])}</small></td>'
                    f'<td class="{"up" if r["kind"] == "Buy" else "down"}">{r["kind"]}</td><td>{e(fd.money(r["value"]))}</td>'
                    f'<td>{stake}</td><td>{plan}</td><td><a href="{e(r["link"])}" target="_blank" rel="noopener">Form 4 ↗</a></td></tr>')
        blocks.append('<div class="dd-b dd-wide"><h4>Insider buys and sales <small>saved Form 4s (all since the newest SEC insider data set, fewer before; not a complete history)</small></h4>'
                      '<table class="vtable dd-t"><thead><tr><th>Date</th><th>Insider</th><th>Type</th><th>Value</th><th title="Sales: share of the direct holding sold. Buys: added vs what they held after.">Share of holding</th><th>10b5-1 plan</th><th></th></tr></thead>'
                      f'<tbody>{trs}</tbody></table></div>')
    else:
        blocks.append('<div class="dd-b"><h4>Insider buys and sales</h4><p class="muted small">No open-market buys or sales in the saved Form 4s.</p></div>')
    # 4. news
    n = (news or {}).get(t) or {}
    if n.get("status") == "ok" and n.get("daily"):
        from sources import news as ns
        sp = ns.spike(n["daily"])
        heads = sorted(n.get("articles", []), key=lambda a: a["date"], reverse=True)[:5]
        blocks.append('<div class="dd-b"><h4>News <small>headlines naming the company per day (GDELT)</small></h4>'
                      + chart_news({"daily": n["daily"], "normal": sp["normal_avg"] if sp else 0, "recent_days": sp["recent_days"] if sp else [],
                                    "headlines": heads}) + "</div>")
    else:
        blocks.append(f'<div class="dd-b"><h4>News</h4><p class="muted small">No news counted yet ({e(n.get("status", "not fetched yet"))}).</p></div>')
    # 5. short volume (left out of the public copy: FINRA's terms don't allow passing its data on)
    sh = (stats.get("shorts") or {}).get(t) or []
    if stats.get("public"):
        pass
    elif len(sh) >= 5:
        base = sh[:-1][-20:]
        blocks.append('<div class="dd-b"><h4>Off-exchange short volume <small>share of FINRA-reported volume; not short interest</small></h4>'
                      + chart_shorts({"points": [[d, v] for d, v, *_ in sh], "avg": sum(x[1] for x in base) / len(base),
                                      "flagged": any(f["rule"] == "short_volume" for f in mine)}) + "</div>")
    else:
        blocks.append('<div class="dd-b"><h4>Off-exchange short volume</h4><p class="muted small">Not enough FINRA days saved yet.</p></div>')
    # 5b. short interest: a different number (shares sold short and not yet bought back, twice a month)
    si = (stats.get("short_interest") or {}).get(t) or []
    if stats.get("public"):
        pass
    elif si:
        blocks.append('<div class="dd-b"><h4>Short interest <small>shares sold short and not yet bought back, '
                      'as brokers reported them to FINRA; days to cover = shares short ÷ average daily volume</small></h4>'
                      + chart_short_interest({"points": si, "flagged": any(f["rule"] == "short_interest" for f in mine)}) + "</div>")
    else:
        blocks.append('<div class="dd-b"><h4>Short interest</h4><p class="muted small">No FINRA short interest reports saved yet.</p></div>')
    # 6. recent filings
    fl = [f for f in filings if f["ticker"] == t and f["form"] != "4"][:8]
    if fl:
        blocks.append('<div class="dd-b"><h4>Recent filings</h4><ul class="dd-list">' + "".join(
            f'<li><b>{e(f["form"])}</b> {e(nice(f["date"]))} <a href="{e(f["link"])}" target="_blank" rel="noopener">SEC.gov ↗</a></li>' for f in fl) + "</ul></div>")
    # 7. its findings
    if mine:
        blocks.append('<div class="dd-b dd-wide"><h4>Its findings <small>strongest first</small></h4><ul class="dd-list">' + "".join(
            f'<li>{strength_badge(f["strength"])} <span class="fd-rule">{e(RULE_TITLES.get(f["rule"], f["rule"]))}</span> '
            f'<span class="muted small">{e(nice(f["date"]))}</span><br>{e(f["text"])} <a href="{e(f["link"])}" target="_blank" rel="noopener">source ↗</a></li>'
            for f in mine) + "</ul></div>")
    name = (company or {}).get("name", t)
    return (f'<template id="dd-{e(t)}"><div class="dd-head"><b>{e(t)}</b><span>{e(name)}</span><em class="sec">{e(sector_of.get(t, "Other"))}</em>'
            f'<span class="muted small">{len(mine)} finding{"s" if len(mine) != 1 else ""}</span></div><div class="dd-grid">{"".join(ws_tag(b) for b in blocks)}</div></template>')


def deep_dives(found, stats, filings, companies, news, sector_of):
    """All the deep-dive panels (hidden until opened) plus the empty panel they open into."""
    body = "".join(deep_dive(t, c, found, stats, filings, news, sector_of) for t, c in companies.items())
    return (body + '<div id="ddPanel" class="dd-panel" hidden role="dialog" aria-modal="true" aria-label="Company deep dive">'
            '<div class="dd-inner"><button class="dd-close" aria-label="Close">×</button><div id="ddBody"></div></div></div>')


CSS = r"""
  /* ---- findings ---- */
  .filterbar { position:sticky; top:0; z-index:20; display:flex; flex-wrap:wrap; align-items:center; gap:6px 18px; margin:0 calc(-1 * max(20px, 3vw)); padding:10px max(20px, 3vw) 6px;
               background:color-mix(in srgb, var(--bg) 90%, transparent); backdrop-filter:blur(10px); border-block:1px solid var(--line); }
  .filterbar .chips { margin-bottom:4px; flex:1; min-width:0; }
  .jump { display:flex; gap:2px; margin-bottom:4px; }
  .jump a { color:var(--dim); text-decoration:none; font-weight:600; font-size:13px; padding:5px 10px; border-radius:7px; white-space:nowrap; }
  .jump a:hover { color:var(--text); background:var(--card2); }
  #stageWrap, #findings, #list, #readDoc, #coCards, #filingsSec, #tapeSec, #coverageSec, #bigPicture { scroll-margin-top:calc(var(--bar-h, 96px) + 14px); }   /* jumping to a section shouldn't hide its top under the sticky bar */
  .filterbar .fb-label { color:var(--faint); font-size:12.5px; font-weight:600; margin-right:2px; align-self:center; }
  .sec-first { margin-top:30px; border-top:0; padding-top:0; }
  .h2-sub { font-weight:400; margin-left:8px; color:var(--dim); font-size:13px; }
  .ftiles { display:grid; grid-template-columns:repeat(6, minmax(0, 1fr)); border:1px solid var(--line); border-radius:var(--r); background:var(--card); }
  .ftile { padding:12px 16px; border-left:1px solid var(--line); min-width:0; }
  button.ftile { all:unset; box-sizing:border-box; padding:12px 16px; border-left:1px solid var(--line); min-width:0; cursor:pointer; color:var(--text); }
  button.ftile:hover { background:var(--card2); }
  button.ftile:focus-visible { outline:2px solid var(--act); outline-offset:-2px; }
  button.ftile.on { box-shadow:inset 0 -3px 0 var(--text); }   /* the strength being shown */
  .ftiles > :first-child { border-left:0; }
  .ftile:first-child { border-left:0; }
  .ftile b { display:block; font:700 24px/1.15 var(--head); letter-spacing:-.02em; font-variant-numeric:tabular-nums; } .ftile span { color:var(--dim); font-size:12px; line-height:1.35; display:block; margin-top:2px; }
  .str { display:inline-flex; align-items:center; gap:2px; font-size:12px; font-weight:700; color:var(--text); white-space:nowrap; }
  .str i { display:inline-block; width:4px; height:11px; border-radius:1px; background:var(--amber); }
  .str i:nth-child(2) { height:13px; } .str i:nth-child(3) { height:15px; margin-right:6px; }
  .str i.off { background:var(--line2); }
  .str.medium i:not(.off) { background:#c9a25a; } .str.low i:not(.off) { background:var(--dim); }
  .vgrid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(460px, 100%), 1fr)); gap:14px; margin-top:14px; }
  .vcard { margin:0; background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:16px 18px 14px; min-width:0; }
  .vcard figcaption b { display:block; font:700 15.5px/1.3 var(--head); letter-spacing:-.01em; } .vcard figcaption span { display:block; color:var(--dim); font-size:12.5px; line-height:1.45; margin:3px 0 10px; max-width:70ch; }
  .vcard details { margin-top:8px; } .vcard summary { color:var(--link); font-size:12.5px; font-weight:500; cursor:pointer; }
  .vnote { color:var(--dim); font-size:12px; margin:6px 0 0; }
  .vtable { font-size:12px; margin-top:6px; } .vtable td { vertical-align:top; }
  .vz { width:100%; height:auto; display:block; overflow:visible; }
  .vz text { fill:var(--dim); font:11px var(--sans); font-variant-numeric:tabular-nums; }
  .vz text.lbl { fill:var(--text); } .vz text.strong { font-weight:700; } .vz text.dimtxt { fill:var(--faint); }
  .vz .cal0 { fill: color-mix(in srgb, var(--ink, #e6e6e6) 6%, transparent); }
.smgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 6px 18px; }
.smpanel svg { width: 100%; height: auto; }
.vz .grid { stroke:var(--line); stroke-width:1; } .vz .ref0 { stroke:var(--line2); stroke-width:1; }
  .vz .ref, .vz .med { stroke:var(--text); stroke-width:1.5; }
  .vz .mk { cursor:default; outline:none; } .vz .mk:focus-visible circle:last-child, .vz .mk:focus-visible polygon { stroke:var(--text); }
  .vz .frow.dim, .vz .mk.dim { opacity:.18; } .vtable tr.dim { display:none; }
  .vlegend { display:flex; gap:14px; font-size:12px; color:var(--dim); margin-bottom:4px; } .vlegend i { font-style:normal; }
  .vtip { position:fixed; z-index:60; pointer-events:none; background:#0a121a; color:var(--text); border:1px solid var(--line2); border-radius:8px;
          padding:6px 9px; font-size:12px; max-width:300px; box-shadow:0 8px 24px rgba(0,0,0,.4); opacity:0; transition:opacity .12s; }
  .rchips { display:flex; flex-wrap:wrap; gap:6px; margin:22px 0 12px; }
  .rchip { background:transparent; color:var(--dim); border:1px solid var(--line); border-radius:999px; padding:5px 12px; font:500 13px var(--sans); cursor:pointer; }
  .rchip:hover { color:var(--text); border-color:var(--line2); }
  .rchip.on { background:var(--text); color:var(--bg); border-color:var(--text); }
  .fgrid { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(520px, 100%), 1fr)); gap:14px; }
  /* each finding carries its strength as a rail down its left edge: the page's one loud element */
  /* the same for finding cards: each has a chart, and there are about 200 */
  .fd { content-visibility:auto; contain-intrinsic-size:auto 430px; }
  .fd { position:relative; background:var(--card); border:1px solid var(--line); border-radius:var(--r-sm); padding:16px 18px 14px 22px; display:flex; flex-direction:column; gap:10px; min-width:0; overflow:hidden; }
  .fd::before { content:""; position:absolute; left:0; top:0; bottom:0; width:5px; background:var(--line2); }
  .fd[data-str="high"]::before { background:var(--amber); }
  .fd[data-str="medium"]::before { background:color-mix(in srgb, var(--amber) 45%, var(--card)); }
  .fd[hidden] { display:none; }
  .fd-top { display:flex; flex-wrap:wrap; align-items:center; gap:6px 12px; }
  .fd-t { font:800 18px var(--head); letter-spacing:-.01em; } .fd-rule { color:var(--dim); font-size:13px; font-weight:500; } .fd-date { margin-left:auto; color:var(--dim); font-size:12.5px; font-variant-numeric:tabular-nums; }
  .fd-text { margin:0; font-size:15px; line-height:1.55; max-width:75ch; }
  .rf-list { list-style:none; margin:8px 0 4px; padding:0; display:grid; gap:6px; font-size:12.5px; line-height:1.45; }
  .rf-list li { padding:7px 10px; border-radius:6px; background:var(--card2); border-left:3px solid; }
  .rf-list li span { display:block; font-size:11px; color:var(--dim); margin-bottom:2px; }
  .rf-add { border-color:var(--up) !important; } .rf-rem { border-color:var(--down) !important; } .rf-rem s { color:var(--dim); }
  .fd-quote { margin:4px 0 8px; padding:7px 12px; border-left:3px solid #f0b45a; background:var(--card2); border-radius:0 6px 6px 0; font-size:13px; line-height:1.5; }
  .fd-quote cite { display:block; font-style:normal; font-size:11px; color:var(--dim); margin-top:3px; }
  i.sw { display:inline-block; width:10px; height:10px; border-radius:2px; vertical-align:-1px; margin:0 3px 0 6px; } .sw-o { border:1px solid var(--line2); }
  .news-list { list-style:none; margin:8px 0 2px; padding:0; display:grid; gap:6px; font-size:12.5px; line-height:1.4; }
  .news-list a { color:var(--text); text-decoration:none; } .news-list a:hover { text-decoration:underline; }
  .news-list span { display:block; font-size:11px; color:var(--dim); }
  .econ { margin:12px 0 4px; } .econ-off { font-size:12.5px; color:var(--dim); border:1px dashed var(--line2); border-radius:var(--r-sm); padding:9px 13px; }
  .econ-h { font-size:12.5px; color:var(--dim); margin-bottom:6px; } .econ-h span { opacity:.8; }
  .etiles { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px; }
  .etile { background:var(--card); border:1px solid var(--line); border-radius:var(--r-sm); padding:9px 12px; display:flex; flex-direction:column; gap:1px; }
  .etile span { font-size:11.5px; color:var(--dim); } .etile b { font:700 17px var(--head); font-variant-numeric:tabular-nums; } .etile small { font-size:11px; color:var(--dim); }
  .spark { width:100%; height:30px; margin-top:3px; }
  .econ-note { font-size:11.5px; color:var(--dim); margin:6px 0 0; } .econ-note a { color:inherit; }
  .vcard.vwide { grid-column:1 / -1; }
  .co-deep { margin-top:auto; align-self:flex-start; background:none; border:1px solid var(--line2); color:var(--text); border-radius:7px; padding:5px 11px; font:600 12px var(--sans); cursor:pointer; }
  .co-deep:hover { background:var(--text); color:var(--bg); border-color:var(--text); }
  .co .co-fd + .co-deep, .co .tl-wrap + .co-deep { margin-top:10px; }
  .fd-t { cursor:pointer; text-decoration:underline dotted var(--faint); text-underline-offset:4px; } .fd-t:hover { text-decoration-color:var(--text); }
  .dd-panel { position:fixed; inset:0; z-index:60; background:rgba(5,10,15,.72); backdrop-filter:blur(3px); overflow:auto; padding:28px 16px; }
  .dd-inner { max-width:1240px; margin:0 auto; background:var(--bg); border:1px solid var(--line2); border-radius:var(--r); padding:22px 24px; position:relative; }
  .dd-close { position:absolute; right:14px; top:10px; width:36px; height:36px; border-radius:8px; background:none; border:1px solid var(--line2); color:var(--text); font-size:22px; line-height:1; cursor:pointer; }
  .dd-close:hover { background:var(--card2); }
  .dd-head { display:flex; gap:10px; align-items:baseline; flex-wrap:wrap; margin-bottom:16px; padding-right:48px; } .dd-head b { font:800 26px var(--head); letter-spacing:-.02em; }
  .dd-head .sec { font-style:normal; font-size:11.5px; color:var(--dim); border:1px solid var(--line); border-radius:999px; padding:1px 9px; }
  .dd-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(340px, 100%), 1fr)); gap:14px; }
  .dd-b { background:var(--card); border:1px solid var(--line); border-radius:var(--r-sm); padding:12px 14px; min-width:0; overflow-x:auto; }
  .dd-b h4 { margin:0 0 8px; font:700 14px var(--head); } .dd-b h4 small { font-weight:400; color:var(--dim); margin-left:4px; }
  .dd-wide { grid-column:1 / -1; } .dd-wide > .vz { max-width:720px; }   /* charts are drawn 520 wide; don't blow them up */
  .dd-b a { color:var(--link); text-decoration:none; } .dd-b a:hover { text-decoration:underline; }
  .vcard.vwide > .vz { max-width:640px; }   /* drawn 520 wide: past ~640 its text grows oversized */
  /* wide cards: the explanation runs beside the chart instead of leaving half the card empty */
  @media (min-width:1000px) {
    .vcard.vwide { display:grid; grid-template-columns:minmax(0, 1fr) minmax(0, 640px); column-gap:36px; align-items:start; }
    .vcard.vwide > figcaption { grid-column:1; grid-row:1 / span 6; }
    .vcard.vwide > :not(figcaption) { grid-column:2; }
  } .dd-list { margin:0; padding-left:16px; display:grid; gap:6px; font-size:13px; line-height:1.45; }
  .dd-t td small { display:block; color:var(--dim); font-size:11px; } .dd-t .up { color:var(--up); } .dd-t .down { color:var(--down); }
  .lbl-in { font-size:10.5px; fill:#0f1923; font-weight:600; }
  .fd-chart { background:var(--bg); border:1px solid var(--line); border-radius:var(--r-sm); padding:12px 14px 8px; }
  /* the numbers as a ledger: label above, figure below, fine rule between rows */
  .fd-nums { display:grid; grid-template-columns:repeat(auto-fill, minmax(150px, 1fr)); gap:0 18px; margin:0; }
  .fd-nums > div, .fd-nums dt { min-width:0; }
  .fd-nums dt { color:var(--dim); font-size:12px; padding-top:7px; border-top:1px solid var(--line); } .fd-nums dd { margin:0 0 7px; font-size:14px; font-weight:600; font-variant-numeric:tabular-nums; }
  .fd-why { margin:0; font-size:13px; color:var(--dim); line-height:1.5; } .fd-why b { color:var(--text); font-weight:600; } .fd-note { color:#a0947a; }
  .fd-act { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; margin-top:auto; padding-top:10px; border-top:1px solid var(--line); }
  .fd-act a { color:var(--link); font-size:13px; font-weight:500; text-decoration:none; } .fd-act a:hover { text-decoration:underline; }
  .fd-watch { background:var(--text); color:var(--bg); border:0; border-radius:8px; padding:7px 13px; font:700 13px var(--sans); cursor:pointer; }
  .fd-watch:hover { background:#fff; }
  .fmore { text-align:center; margin-top:16px; } .fmore button { background:transparent; color:var(--text); border:1px solid var(--line2); border-radius:8px; padding:9px 18px; font:600 13px var(--sans); cursor:pointer; }
  .fmore button:hover { background:var(--card2); }
  .fempty { color:var(--dim); text-align:center; padding:24px; }
  .fdisc { color:var(--faint); font-size:12.5px; margin:14px 0 0; max-width:90ch; }
  .co-fd { align-self:flex-start; margin-top:8px; font-size:11.5px; font-weight:700; color:var(--amber); background:color-mix(in srgb, var(--amber) 13%, transparent); padding:2px 8px; border-radius:5px; }
  .rp-fd { border-left-color:var(--amber) !important; } .rp-fd span { background:#a8741a !important; }
  @media (max-width:980px) { .ftiles { grid-template-columns:repeat(3, minmax(0, 1fr)); } .ftile:nth-child(4) { border-left:0; } .ftile:nth-child(n+4) { border-top:1px solid var(--line); } }
  @media (max-width:620px) {
    .ftiles { grid-template-columns:repeat(2, minmax(0, 1fr)); } .ftile:nth-child(odd) { border-left:0; } .ftile:nth-child(4) { border-left:1px solid var(--line); } .ftile:nth-child(n+3) { border-top:1px solid var(--line); }
    .fd-date { margin-left:0; } .fd { padding-left:18px; }
    /* phones: one swipeable row each for sections and sectors */
    .jump, .filterbar .chips { flex-wrap:nowrap; overflow-x:auto; scrollbar-width:none; } .filterbar .chip { flex:none; } .filterbar .chips { flex-basis:100%; }
    /* charts keep readable text and scroll sideways instead of shrinking to tiny type */
    .vcard, .fd-chart { overflow-x:auto; } .vz { min-width:500px; }
  }
  @media (prefers-reduced-motion:reduce) { html { scroll-behavior:auto; } * { transition:none !important; } }
"""

JS = r"""
  // ---- economy: FRED numbers are never saved, so the page asks the local server for fresh ones (server.py) ----
  (function economy() {
    const box = document.getElementById("econ");
    if (!box || !location.protocol.startsWith("http")) return;   // opened as a plain file: keep the explanation
    const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
    // monthly numbers (CPI, unemployment) are dated the 1st by FRED but cover the whole month: show just the month
    const nice = (d, monthly) => new Date(d + "T12:00:00").toLocaleDateString("en-US", monthly ? { month: "short", year: "numeric" } : { month: "short", day: "numeric", year: "numeric" });
    box.textContent = "Getting economy numbers from FRED...";
    fetch("/api/economy", { cache: "no-store" }).then(r => r.json()).then(d => {
      const notice = `<p class="econ-note">${esc(d.notice)} <a href="${esc(d.terms)}" target="_blank" rel="noopener">FRED API terms of use</a></p>`;
      if (d.status === "no key") {
        box.innerHTML = "Economy numbers are off: add <code>FRED_API_KEY=...</code> to <code>.env</code>, then start <code>--serve</code> again.";
        return;
      }
      const tiles = Object.entries(d.series || {}).map(([sid, x]) => {
        const sm = x.summary, vs = (x.points || []).map(p => p[1]);
        if (!sm || vs.length < 2) return "";
        const lo = Math.min(...vs), hi = Math.max(...vs);
        const y = v => hi > lo ? 30 - (v - lo) / (hi - lo) * 26 : 17;   // a small line, top = highest
        const line = vs.map((v, i) => (i ? "L" : "M") + (2 + i / (vs.length - 1) * 116).toFixed(1) + "," + y(v).toFixed(1)).join(" ");
        const pct = x.unit === "%";
        const pts = x.points, monthly = (new Date(pts[pts.length - 1][0]) - new Date(pts[pts.length - 2][0])) / 864e5 >= 28;
        const chg = sm.year_ago == null ? "no value a year earlier" : pct ? (sm.value - sm.year_ago >= 0 ? "+" : "") + (sm.value - sm.year_ago).toFixed(2) + " pts"
                  : (sm.value / sm.year_ago - 1 >= 0 ? "+" : "") + ((sm.value / sm.year_ago - 1) * 100).toFixed(1) + "%";
        return `<div class="etile" title="${esc(x.name)} from FRED (${esc(sid)}), latest ${esc(sm.date)}; a year earlier: ${esc(sm.year_ago_date || "FRED has no value for that month")}. Shown next to: ${esc(x.sectors.join(", "))}">`
             + `<span>${esc(x.name)}</span><b>${x.unit.startsWith("$") ? "$" : ""}${sm.value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${pct ? "%" : ""}</b>`
             + `<small>${esc(chg)}${sm.year_ago == null ? "" : " vs a year ago"} · ${esc(nice(sm.date, monthly))}</small>`
             + `<svg viewBox="0 0 120 34" class="spark" aria-hidden="true"><path d="${line}" fill="none" stroke="#6e7681" stroke-width="1.5"/></svg></div>`;
      }).join("");
      if (!tiles) { box.innerHTML = "FRED didn't answer just now; refresh the page in a minute to try again." + notice; return; }
      box.className = "econ";
      box.innerHTML = `<div class="econ-h">Economy, for context <span>(FRED, fetched just now and not saved; not a cause of any finding)</span></div>`
                    + `<div class="etiles">${tiles}</div>` + notice;
    }).catch(() => { box.textContent = "Couldn't reach the local server for economy numbers. Is --serve still running?"; });
  })();
  // ---- findings: filters, "show all", tooltips, and sending the crawler to a finding's filings ----
  const FDOCS = __FDOCS__;
  // the deep-dive overlay is written inside the Findings section; move it to the page itself, so it still shows
  // when it's opened from another tab (Big picture, Tape, Compare) while the Findings tab is hidden
  { const ddp = document.getElementById("ddPanel"); if (ddp && ddp.parentNode !== document.body) document.body.appendChild(ddp); }
  // company deep-dive: copy the company's hidden panel into the overlay
  function openDeep(t) {
    const tpl = document.getElementById("dd-" + t), panel = document.getElementById("ddPanel");
    if (!tpl || !panel) return;
    const body = document.getElementById("ddBody");
    body.innerHTML = ""; body.appendChild(tpl.content.cloneNode(true));
    panel.dataset.t = t;   // which company is open, for the "Own window" button
    panel.hidden = false; document.body.style.overflow = "hidden";
    panel.querySelector(".dd-close").focus();
  }
  function closeDeep() {
    const panel = document.getElementById("ddPanel");
    if (panel && !panel.hidden) { panel.hidden = true; document.body.style.overflow = ""; }
  }
  // capture phase + stopPropagation: a company card's own click (the ticker filter) must not also fire
  document.addEventListener("click", ev => {
    const b = ev.target.closest(".co-deep, .fd-t, [data-deep]");
    if (b) { ev.preventDefault(); ev.stopPropagation(); openDeep(b.dataset.t || b.textContent.trim()); return; }
    if (ev.target.closest(".dd-close") || ev.target.id === "ddPanel") closeDeep();
  }, true);
  document.addEventListener("keydown", ev => { if (ev.key === "Escape") closeDeep(); });   // accession -> what the crawler reads for that filing
  const firstN = () => +(window.SETTINGS || {}).findFirst || 6;   // findings shown before "Show all" (a Settings choice)
  let fRule = "ALL", fAll = false, fStr = "ALL";   // kind of finding, show all, strength
  const moneyJs = v => { const a = Math.abs(v); return (v < 0 ? "-" : "") + (a >= 1e9 ? "$" + (a / 1e9).toFixed(1) + "B" : a >= 1e6 ? "$" + (a / 1e6).toFixed(1) + "M" : "$" + Math.round(a).toLocaleString()); };
  function filterFindings() {
    const inScope = el => sectorOk(el.dataset.s, el.dataset.t) && (t === "ALL" || !el.dataset.t || el.dataset.t === t);
    let shown = 0, match = 0;
    const FIRST = firstN();
    const n = { high: 0, medium: 0, low: 0 };
    $$(".fd").forEach(c => {
      const scoped = inScope(c), ok = scoped && (fRule === "ALL" || c.dataset.r === fRule) && (fStr === "ALL" || c.dataset.str === fStr);
      if (scoped) n[c.dataset.str]++;
      if (ok) match++;
      c.hidden = !(ok && (fAll || shown < FIRST));
      if (!c.hidden) shown++;
    });
    document.getElementById("ftAll").textContent = n.high + n.medium + n.low;
    ["high", "medium", "low"].forEach(s => document.getElementById("ft_" + s).textContent = n[s]);
    // insider tiles: add up the companies in the current filter
    let buys = 0, sales = 0;
    Object.entries(INSIDER_TOTALS).forEach(([tk, v]) => {
      const c = document.querySelector(`.co[data-t="${tk}"]`), s = c ? c.dataset.s : "";
      if (sectorOk(s, tk) && (t === "ALL" || tk === t)) { buys += v.buys; sales += v.sales; }
    });
    document.getElementById("ftBuys").textContent = buys;
    document.getElementById("ftSales").textContent = moneyJs(sales);
    document.getElementById("fEmpty").hidden = match > 0;
    const more = document.getElementById("fMore");
    more.hidden = match <= FIRST;
    more.textContent = fAll ? "Show fewer" : `Show all ${match} findings`;
    // charts: fade what's outside the filter instead of removing it, so the scale doesn't jump
    const bySector = sct !== "ALL" && sct !== "PINNED";
    $$(".vz .frow").forEach(r => r.classList.toggle("dim", bySector && r.dataset.s !== sct));
    $$(".vz .mk[data-t]").forEach(m => {
      const s = m.dataset.s || (m.closest(".frow") || {}).dataset?.s;
      m.classList.toggle("dim", !sectorOk(s, m.dataset.t) || (t !== "ALL" && m.dataset.t !== t));
    });
    $$(".vtable tr[data-s]").forEach(r => r.classList.toggle("dim", r.dataset.t ? !sectorOk(r.dataset.s, r.dataset.t) : bySector && r.dataset.s !== sct));
    if (window.filterTape) filterTape();   // the insider tape follows the same sector and company filters
  }
  window.setStrength = s => {
    fStr = s;
    $$(".fpick").forEach(x => { const on = x.dataset.str === s; x.classList.toggle("on", on); x.setAttribute("aria-pressed", on); });
    // say so next to the finding cards too, since the tiles may be scrolled out of view
    const off = document.getElementById("fStrOff");
    off.hidden = s === "ALL"; off.innerHTML = s[0].toUpperCase() + s.slice(1) + ' only <span aria-hidden="true">×</span>';
    off.setAttribute("aria-label", "Show all strengths");
    filterFindings();
  };
  document.getElementById("fStrOff").onclick = () => setStrength("ALL");
  $$(".fpick").forEach(b => b.onclick = () => setStrength(fStr === b.dataset.str ? "ALL" : b.dataset.str));
  $$(".rchip").forEach(c => c.onclick = () => { fRule = c.dataset.r; $$(".rchip").forEach(x => x.classList.toggle("on", x === c)); filterFindings(); });
  document.getElementById("fMore").onclick = () => { fAll = !fAll; filterFindings(); };

  // one tooltip for every chart: follows the mouse, or sits on the mark when you tab to it with the keyboard
  const vtip = document.createElement("div"); vtip.className = "vtip"; document.body.appendChild(vtip);
  const showTip = (el, x, y) => { vtip.textContent = el.dataset.tip; vtip.style.opacity = 1;
    vtip.style.left = Math.min(x + 14, innerWidth - vtip.offsetWidth - 8) + "px"; vtip.style.top = (y + 14) + "px"; };
  document.addEventListener("mousemove", ev => { const el = ev.target.closest && ev.target.closest("[data-tip]"); el ? showTip(el, ev.clientX, ev.clientY) : vtip.style.opacity = 0; });
  document.addEventListener("focusin", ev => { const el = ev.target.closest && ev.target.closest("[data-tip]"); if (el) { const r = el.getBoundingClientRect(); showTip(el, r.right, r.top); } });
  document.addEventListener("focusout", () => vtip.style.opacity = 0);

  // "Watch the crawler read it": put that finding's real filings next in line and jump to the crawler
  // A finding's own lines first: keep only the hits it rests on (and a couple of real lines around each), so the
  // spider goes straight to them. If none of them were found, it reads the whole filing and says so at the end.
  function focusItem(it, fd) {
    const x = { ...it, finding: fd };
    const words = (fd && fd.evidence) || [];
    if (!words.length || it.kind !== "doc") return x;
    const keep = new Set(it.hits.filter(h => words.includes(h.word)).map(h => h.k));
    x.asked = words.slice(); x.words = words.slice();
    x.missing = words.filter(w => !it.hits.some(h => h.word === w));
    if (!keep.size) return x;
    const near = new Set();
    it.view.forEach((v, i) => { if (v.type === "hit" && keep.has(v.h.k)) for (let j = i - 2; j <= i + 2; j++) near.add(j); });
    const view = []; let lastI = -2, page = null;
    it.view.forEach((v, i) => {
      if (v.type === "page") { page = v; return; }   // a page marker goes in only if a kept line follows it
      if (v.type === "gap" || !near.has(i)) return;
      if (page) { view.push(page); page = null; } else if (i !== lastI + 1 && view.length) view.push({ type: "gap" });
      // another hit nearby is just context here
      view.push(v.type === "hit" && !keep.has(v.h.k) ? { type: "ctx", text: (v.h.line || v.h.label || "").slice(0, 160) } : v);
      lastI = i;
    });
    x.view = view;
    x.hits = it.hits.filter(h => keep.has(h.k));
    x.observations = (it.observations || []).filter(o => keep.has(o.key));
    return x;
  }
  $$(".fd-watch").forEach(b => b.onclick = () => {
    const fd = b.dataset.fd ? JSON.parse(b.dataset.fd) : null;
    const items = JSON.parse(b.dataset.docs).map(a => FDOCS[a]).filter(Boolean).map(x => focusItem(x, fd));
    if (!items.length) return;
    STAGE.splice(idx + 1, 0, ...items);
    if (typeof showBlock === "function") showBlock("crawl");   // switched off in Settings? bring it back to watch
    document.getElementById("stageWrap").style.display = "";
    document.getElementById("stageWrap").scrollIntoView({ behavior: "smooth" });
    if (!started) start(); else { mode = "done"; doneAt = -99; }   // finish the current page now, then read these
  });
  filterFindings();
"""
