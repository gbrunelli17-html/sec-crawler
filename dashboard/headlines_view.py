"""
dashboard/headlines_view.py: two Big picture panels built from saved data.

  1. Oil and gas (EIA): the latest WTI, Brent and Henry Hub prices and the weekly crude and gas stocks, each with a
     small line chart and its change over a week and a year. Public-domain data, credited to the EIA.
  2. Headlines: the newest stories from the headline store (data/headlines.json): Fed press releases and
     speeches, GDELT's oil / gas / economy / world searches, and Finnhub's company headlines. Titles and links
     only. Buttons above the list show one kind at a time.

Finnhub's terms allow personal use only, so public=True leaves out every Finnhub headline, every copy that
links to Finnhub, all company tags (only Finnhub sets them) and Finnhub's name.
Nothing here says why a price moved or what will happen next: the numbers and headlines are shown side by side,
never joined up.
"""
import html
import re
from datetime import date, datetime, timedelta, timezone

from dashboard.view import HL, OTHER, mark, scale, svg, text
from sources import headlines   # is_finnhub: Finnhub copies stay off the public copy

e = html.escape
SHOW = 60          # newest headlines put on the page from EACH source (Finnhub alone sends ~1,000 a day)
DAYS = 21          # ...from the last this many days
CHART_POINTS = {"D": 90, "W": 52}   # daily prices: about 4 months; weekly stocks: a year
CW, CH = 300, 92   # small chart size in SVG units

# order on the page; the names match sources/eia.py's SERIES
ENERGY_ORDER = ["wti", "brent", "henry_hub", "crude_stocks", "gas_storage"]
ENERGY_NAMES = {"wti": "WTI crude", "brent": "Brent crude", "henry_hub": "Henry Hub gas",
                "crude_stocks": "U.S. crude stocks", "gas_storage": "Gas in storage"}
UNIT_WORDS = {"$/BBL": "$ a barrel", "$/MMBTU": "$ per million Btu", "MBBL": "thousand barrels", "BCF": "billion cubic feet"}

# headline filter buttons: key -> (label, test on a saved headline)
KINDS = {
    "fed": ("Federal Reserve", lambda h: h.get("feed") == "fed_rss"),
    "oil": ("Oil", lambda h: "crude oil" in h.get("commodities", [])),
    "gas": ("Natural gas", lambda h: "natural gas" in h.get("commodities", [])),
    "economy": ("Economy", lambda h: "Economy" in h.get("topics", [])),
    "world": ("World", lambda h: "World" in h.get("topics", [])),
    "companies": ("Watched companies", lambda h: bool(h.get("tickers"))),
}


def parse_period(p):
    """EIA periods are '2026-12-04' (daily or weekly) or '2026-12' (monthly) -> a date, or None."""
    try:
        return date.fromisoformat(p if len(p) == 10 else p + "-01")
    except (TypeError, ValueError):
        return None


def nice(d):
    return f"{d:%b} {d.day}, {d.year}"


def number(v, units):
    """Prices with cents, stocks as whole numbers with commas."""
    return f"{v:,.2f}" if units.startswith("$") else f"{v:,.0f}"


def change_since(points, days):
    """points: [[period, value], ...] newest first. The change from the newest point back to the newest point
    at least `days` days older. Returns (change, percent, that point's date) or None if there's no such point."""
    if not points:
        return None
    d0, v0 = parse_period(points[0][0]), points[0][1]
    for p, v in points[1:]:
        d = parse_period(p)
        if d and d0 and (d0 - d).days >= days:
            return v0 - v, (v0 - v) / v * 100 if v else None, d
    return None


def change_text(ch, units, words):
    if not ch:
        return f'<span class="hl-na">{e(words)}: not enough history saved</span>'
    diff, pct, d = ch
    sign = "+" if diff > 0 else "−" if diff < 0 else "±"
    pct_s = f" ({sign}{abs(pct):.1f}%)" if pct is not None else ""
    arrow = "▲" if diff > 0 else "▼" if diff < 0 else "■"
    return (f'<span title="Compared with {nice(d)}"><i class="hl-ar {"up" if diff > 0 else "down" if diff < 0 else ""}"'
            f' aria-hidden="true">{arrow}</i> {sign}{number(abs(diff), units)}{pct_s} {e(words)}</span>')


def small_chart(name, s):
    """One series as a thin gray line, its newest point in amber. Every point has a hover/tab tooltip."""
    weekly = s.get("id", "").endswith(".W")
    pts = [(parse_period(p), v) for p, v in s["points"][:CHART_POINTS["W" if weekly else "D"]]]
    pts = [p for p in pts if p[0]][::-1]   # oldest first, left to right
    if len(pts) < 2:
        return ""
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    pad = (hi - lo) * 0.1 or abs(hi) * 0.05 or 1
    lo, hi = lo - pad, hi + pad
    L, R, T, B = 4, CW - 4, 6, CH - 18
    X = lambda i: scale(i, 0, len(pts) - 1, L, R)
    Y = lambda v: scale(v, lo, hi, B, T)
    units = s.get("units", "")
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(v):.1f}" for i, (_, v) in enumerate(pts))
    out = [f'<line x1="{L}" x2="{R}" y1="{B}" y2="{B}" class="grid"/>',
           f'<path d="{path}" fill="none" stroke="{OTHER}" stroke-width="2" stroke-linejoin="round"/>']
    # invisible strips, one per point, so hovering anywhere above a day shows that day's number
    step = (R - L) / (len(pts) - 1)
    for i, (d, v) in enumerate(pts):
        last = i == len(pts) - 1
        dot = (f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="4" fill="{HL}" stroke="var(--card)" stroke-width="2"/>' if last else
               f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="3" class="hl-dot"/>')
        out.append(mark(f'<rect x="{X(i) - step / 2:.1f}" y="{T}" width="{step:.1f}" height="{B - T}" fill="transparent"/>{dot}',
                        f"{name}, {('week of ' if weekly else '')}{nice(d)}: {number(v, units)} {UNIT_WORDS.get(units, units)}"))
    out.append(text(L, CH - 4, f"{pts[0][0]:%b %-d, %Y}", "dimtxt"))
    out.append(text(R, CH - 4, f"{pts[-1][0]:%b %-d, %Y}", "dimtxt", "end"))
    return svg(CW, CH, f"{name}, {'weekly' if weekly else 'daily'}, {nice(pts[0][0])} to {nice(pts[-1][0])}", out)


def energy_panel(energy):
    """The oil and gas tiles. Missing key or a failed fetch: say so, never show old numbers as new."""
    status = (energy or {}).get("status") or {}
    series = (energy or {}).get("series") or {}
    if not series:
        if status.get("status") == "key missing":
            return ('<p class="muted">No EIA key yet: add <code>EIA_API_KEY</code> to <code>.env</code> '
                    '(free from eia.gov/opendata), then run a check.</p>')
        last = f" Last try: {e(status['detail'])}" if status.get("detail") else ""
        return f'<p class="muted">Oil and gas numbers aren&#39;t saved yet. Run a check to fetch them.{last}</p>'
    tiles = []
    for k in ENERGY_ORDER:
        s = series.get(k)
        if not s or not s.get("points"):
            continue
        name, units = ENERGY_NAMES[k], s.get("units", "")
        newest_d = parse_period(s["points"][0][0])
        weekly = s.get("id", "").endswith(".W")
        tiles.append(f'''<figure class="hl-tile">
          <figcaption><b>{e(name)}</b><span>{e(s.get("what", ""))}</span></figcaption>
          <p class="hl-big"><b>{number(s["points"][0][1], units)}</b> <small>{e(UNIT_WORDS.get(units, units))}</small></p>
          <p class="hl-when">{"Week of " if weekly else ""}{nice(newest_d) if newest_d else e(s["points"][0][0])}</p>
          <p class="hl-ch">{change_text(change_since(s["points"], 7), units, "on a week")}<br>{change_text(change_since(s["points"], 365), units, "on a year")}</p>
          {small_chart(name, s)}
        </figure>''')
    note = ""
    if status.get("status") in ("partly", "failed"):
        note = f'<p class="bp-more">Last try: {e(status.get("detail", ""))}. The numbers shown are the newest saved.</p>'
    return (f'<div class="hl-tiles">{"".join(tiles)}</div>{note}'
            '<p class="bp-more">Source: U.S. Energy Information Administration (EIA). Spot prices are daily, stocks weekly; '
            'EIA publishes with a delay of a few days. Prices and stocks are shown as reported, with no reason given for any move.</p>')


def published(h):
    try:
        return datetime.fromisoformat(h["published"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return None


def public_safe(h):
    """The public copy's version of a headline: no Finnhub items, copies or company tags. None = leave it out."""
    if h.get("feed") == "finnhub" or "finnhub" in h.get("link", "").lower():
        return None
    return {**h, "tickers": [], "also": [a for a in h.get("also", []) if not headlines.is_finnhub(a)]}


def pick(store, public=False, now=None):
    """The newest SHOW headlines of each source (feed) from the last DAYS days, all together newest first,
    so a busy source doesn't push the Fed's few releases off the list."""
    now = now or datetime.now(timezone.utc)
    cut = now - timedelta(days=DAYS)
    out = []
    for h in (store or {}).get("items", {}).values():
        if public:
            h = public_safe(h)
            if not h:
                continue
        t = published(h)
        if t and t >= cut:
            out.append((t, h))
    out.sort(key=lambda x: x[0], reverse=True)
    per_feed, kept = {}, []
    for t, h in out:
        per_feed[h.get("feed")] = per_feed.get(h.get("feed"), 0) + 1
        if per_feed[h.get("feed")] <= SHOW:
            kept.append((t, h))
    return kept


def tidy(title):
    """GDELT returns titles split into words and marks ('U . S . stocks', '120 . 3 billion', 'two - day',
    'China , Hong Kong'); this puts them back together for showing. Only spacing changes, never a word."""
    t = re.sub(r"(\d) \. (\d)", r"\1.\2", title)                           # 120 . 3 -> 120.3
    t = re.sub(r"(?<![A-Za-z])([A-Z]) \. ([A-Z]) \.", r"\1.\2.", t)         # U . S . -> U.S.
    t = re.sub(r"(\w) - (?=[a-z])|(\d) - (?=\w)", lambda m: (m.group(1) or m.group(2)) + "-", t)   # two - day, 2 - Year
    t = re.sub(r"\s+([,.;:!?%])(?=\s|$)", r"\1", t)                        # China , Hong Kong
    return re.sub(r"\s{2,}", " ", t).strip()


def row(t, h):
    kinds = " ".join(k for k, (_, test) in KINDS.items() if test(h))
    also = h.get("also", [])
    when_note = " (when GDELT first saw it)" if h.get("published_note") else ""
    tags = "".join(f'<button class="bp-tk hl-t" data-deep data-t="{e(x)}">{e(x)}</button>' for x in h.get("tickers", []))
    tags += "".join(f'<span class="hl-tag">{e(x)}</span>' for x in h.get("commodities", []) + [x for x in h.get("topics", []) if x in ("Economy", "World")])
    more = ""
    if also:
        links = ", ".join(f'<a href="{e(a["link"])}" target="_blank" rel="noopener">{e(a.get("source") or "link")}</a>' for a in also[:8])
        more = f'<details class="hl-also"><summary>+{len(also)} other {"site" if len(also) == 1 else "sites"}</summary>{links}{" …" if len(also) > 8 else ""}</details>'
    return (f'<li data-k="{kinds}"><time datetime="{e(h["published"])}" title="{e(t.strftime("%b %-d, %Y %H:%M UTC") + when_note)}">{t:%b %-d}</time>'
            f'<span class="hl-src">{e(h.get("source", ""))}</span>'
            f'<span class="hl-ti"><a href="{e(h["link"])}" target="_blank" rel="noopener">{e(tidy(h["title"]) if h.get("feed") == "gdelt" else h["title"])}</a>{more}</span>'
            f'<span class="hl-tags">{tags}</span></li>')


def source_line(store, public):
    """How each source did on its last try, so 'no headlines' is never mistaken for 'not fetched'."""
    bits = []
    for name, s in sorted((store or {}).get("sources", {}).items()):
        if public and "finnhub" in name.lower():
            continue
        st = s.get("status", "")
        bits.append(f'{e(name)}: {e(st)}' + (f' ({e(s.get("detail", ""))})' if st not in ("ok",) and s.get("detail") else ""))
    return f'<p class="bp-more">Last check, by source: {"; ".join(bits)}.</p>' if bits else ""


def headlines_panel(store, public=False, now=None):
    rows = pick(store, public, now)
    if not rows:
        return ('<p class="muted">No headlines from the last three weeks are saved yet. Each check adds the newest; '
                'GDELT often turns requests away, so they fill in over several checks.</p>' + source_line(store, public))
    counts = {k: sum(1 for _, h in rows if test(h)) for k, (_, test) in KINDS.items()}
    buttons = [f'<button class="hl-f on" data-f="" aria-pressed="true">All <small>{len(rows)}</small></button>']
    buttons += [f'<button class="hl-f" data-f="{k}" aria-pressed="false">{e(label)} <small>{counts[k]}</small></button>'
                for k, (label, _) in KINDS.items() if counts[k] and not (public and k == "companies")]
    return (f'<div class="hl-fs" role="group" aria-label="Show one kind of headline">{"".join(buttons)}</div>'
            f'<ol class="hl-list">{"".join(row(t, h) for t, h in rows)}</ol>'
            '<p class="bp-more">Titles and links only; the stories are on the publishers\' sites. The same story on several sites '
            'is listed once. A headline is tagged oil or gas only when its title names it.</p>' + source_line(store, public))


CSS = r"""
  /* ---- Big picture: oil and gas, headlines (dashboard/headlines_view.py) ---- */
  .hl-tiles { display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:12px; }
  .hl-tile { margin:0; background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:12px 14px 8px; display:flex; flex-direction:column; gap:4px; }
  .hl-tile figcaption { display:flex; flex-direction:column; gap:2px; }
  .hl-tile figcaption b { font-size:14px; }
  .hl-tile figcaption span { color:var(--faint); font-size:12px; line-height:1.3; }
  .hl-big { margin:4px 0 0; font-variant-numeric:tabular-nums; }
  .hl-big b { font-size:24px; letter-spacing:-.02em; }
  .hl-big small { color:var(--dim); font-size:12px; }
  .hl-when { margin:0; color:var(--faint); font-size:12px; }
  .hl-ch { margin:2px 0 4px; font-size:12.5px; color:var(--dim); line-height:1.6; font-variant-numeric:tabular-nums; }
  .hl-ar { font-style:normal; font-size:10px; color:var(--faint); }
  .hl-ar.up { color:var(--up); } .hl-ar.down { color:var(--down); }
  .hl-na { color:var(--faint); }
  .hl-dot { fill:transparent; }
  .hl-tile .mk:hover .hl-dot, .hl-tile .mk:focus .hl-dot { fill:#6e7681; stroke:var(--card); stroke-width:2; }
  .hl-fs { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:10px; }
  .hl-f { background:none; border:1px solid var(--line); color:var(--dim); border-radius:999px; padding:3px 11px; font:600 12.5px var(--sans); cursor:pointer; }
  .hl-f small { color:var(--faint); font-weight:500; margin-left:3px; font-variant-numeric:tabular-nums; }
  .hl-f.on { border-color:var(--text); color:var(--text); }
  .hl-list { list-style:none; margin:0; padding:0; border:1px solid var(--line); border-radius:var(--r); overflow:hidden; }
  .hl-list li { display:grid; grid-template-columns:56px 150px 1fr auto; gap:12px; align-items:baseline; padding:9px 14px; border-top:1px solid var(--line); font-size:14px; }
  .hl-list li:first-child { border-top:0; }
  .hl-list li[hidden] { display:none; }
  .hl-list time { color:var(--faint); font-size:12.5px; font-variant-numeric:tabular-nums; }
  .hl-src { color:var(--faint); font-size:12.5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .hl-ti a { color:var(--text); text-decoration:none; }
  .hl-ti a:hover { text-decoration:underline; }
  .hl-also { display:inline; margin-left:8px; font-size:12px; color:var(--faint); }
  .hl-also summary { display:inline; cursor:pointer; list-style:none; }
  .hl-also[open] { display:block; margin:4px 0 0; }
  .hl-also a { color:var(--dim); }
  .hl-tags { display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end; }
  .hl-tag { font-size:11.5px; color:var(--dim); border:1px solid var(--line); border-radius:999px; padding:0 7px; }
  .hl-t { font-size:12.5px; }
  @media (max-width:760px) { .hl-list li { grid-template-columns:56px 1fr; } .hl-src { display:none; } .hl-tags { grid-column:2; justify-content:flex-start; } }
"""

# the filter buttons: show only the headlines of one kind
JS = r"""
  document.querySelectorAll(".hl-fs").forEach(group => group.addEventListener("click", ev => {
    const b = ev.target.closest(".hl-f"); if (!b) return;
    group.querySelectorAll(".hl-f").forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); });
    const f = b.dataset.f, list = group.nextElementSibling;
    list.querySelectorAll("li").forEach(li => li.hidden = !!f && !li.dataset.k.split(" ").includes(f));
  }));
"""
