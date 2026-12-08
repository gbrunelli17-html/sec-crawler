"""
dashboard/coverage.py: what each source has saved, as bars on one shared time axis, with counts and limits.
On the public copy, FINRA and FRED rows are left out (FINRA: personal use only; FRED: never saved).
"""

import html
from datetime import date, timedelta

from dashboard import view
from findings import rules as fd

e = html.escape


def long_day(d):
    return f"{d:%b} {d.day}, {d.year}"


def span(days):
    """(first, last) of a list of ISO dates, or None."""
    ds = sorted(d for d in days if d)
    return (ds[0], ds[-1]) if ds else None


def coverage_rows(filings, companies, outside, public, keep):
    """One row per source: name, what it is, how much is saved, (first, last) date, a note on limits."""
    by_form = {}
    for f in filings:
        by_form.setdefault(f["form"], []).append(f["date"])
    rows = []
    for forms, name, what, note in (
            (("10-Q", "10-K"), "Quarterly and yearly reports", "10-Q, 10-K", f"the latest {2} per company"),
            (("8-K",), "Event reports", "8-K", "the latest 6 per company"),
            (("4",), "Insider trades", "Form 4", f"the latest {keep['4']} per company: not every trade"),
            (("144",), "Planned insider sales", "Form 144", f"the latest {keep['144']} per company"),
            (("13G", "13D"), "5%+ owners", "Schedule 13G, 13D", f"the latest {keep['13']} per company")):
        ds = [d for form in forms for d in by_form.get(form, [])]
        rows.append({"name": name, "what": what, "n": f"{len(ds):,} filings", "span": span(ds), "note": note})
    # quarterly numbers: every period end in each company's history
    ends = [p[0] for c in companies.values() for s in ((c.get("history") or {}).get("series") or {}).values() for p in s]
    n_hist = sum(1 for c in companies.values() if (c.get("history") or {}).get("series"))
    rows.append({"name": "Quarterly numbers", "what": "SEC XBRL", "n": f"{n_hist} companies", "span": span(ends),
                 "note": "rebuilt when a new report comes in"})
    frames = outside.get("frames") or {}
    qs = frames.get("quarters") or []
    rows.append({"name": "All large companies", "what": "SEC frames", "n": f"{len(qs)} quarter{'s' if len(qs) != 1 else ''}",
                 "span": None, "note": f"latest: {', '.join(qs[:1]) or 'not fetched yet'}; refreshed daily"})
    news = outside.get("news") or {}
    ok = [t for t, v in news.items() if isinstance(v, dict) and v.get("status") == "ok"]
    ndays = [d for t in ok for d in (news[t].get("daily") or {})]
    rows.append({"name": "News counts", "what": "GDELT", "n": f"{len(ok)} of {len(companies)} companies", "span": span(ndays),
                 "note": "GDELT often turns requests away, so this fills in over several checks"})
    if not public:   # FINRA is personal use only; FRED is never saved. Neither goes on the public copy
        sh = (outside.get("shorts") or {}).get("days") or {}
        rows.append({"name": "Short volume", "what": "FINRA, daily", "n": f"{len(sh)} trading days", "span": span(list(sh)),
                     "note": "off-exchange trades only; personal use"})
        si = (outside.get("short_interest") or {}).get("dates") or {}
        rows.append({"name": "Short interest", "what": "FINRA, twice a month", "n": f"{len(si)} reports", "span": span(list(si)),
                     "note": "personal use"})
        rows.append({"name": "Economy numbers", "what": "FRED", "n": "never saved", "span": None,
                     "note": "fetched fresh each time the page is opened with --serve"})
    return rows


def coverage(filings, companies, outside, public=False, keep=None, today=None):
    """A table-like chart: one row per source; a gray bar from its first to its last saved date on a shared
    axis (the last two years; older starts are marked with an arrow and the year)."""
    today = today or date.today()
    keep = keep or {"4": 15, "144": 10, "13": 12}
    rows = coverage_rows(filings, companies, outside, public, keep)
    start = today - timedelta(days=730)
    # where a date sits on the shared axis, as a % of the bar's width (dates before the axis sit at its left edge)
    X = lambda d: (min(max(d, start), today) - start).days / (today - start).days * 100
    body = []
    for r in rows:
        if r["span"]:
            a, b = fd.to_date(r["span"][0]), fd.to_date(r["span"][1])
            x0, x1 = X(a), max(X(b), X(a) + 1)   # at least a short dash for a single day
            older = f'<span class="cov-old">◂ from {a.year}</span>' if a < start else ""
            bar = (f'<div class="cov-track" role="img" aria-label="{e(r["name"])}: {e(r["span"][0])} to {e(r["span"][1])}">'
                   f'<span class="cov-span" style="left:{x0:.1f}%;width:{x1 - x0:.1f}%">{older}</span></div>')
            when = f'{long_day(a)} – {long_day(b)}'
        else:
            bar, when = '<span class="cov-none">no dates to show</span>', "—"
        body.append(f'<tr><td><b>{e(r["name"])}</b><small>{e(r["what"])}</small></td><td class="num">{e(r["n"])}</td>'
                    f'<td class="cov-bar">{bar}</td><td class="num tp-dim">{e(when)}</td><td class="tp-dim">{e(r["note"])}</td></tr>')
    axis = f'{start:%b %Y} → today'
    return f'''<div class="tp-wrap"><table class="tape cov">
      <thead><tr><th>Source</th><th class="num">Saved</th><th class="cov-bar">{e(axis)}</th><th class="num">First – last</th><th>Limits</th></tr></thead>
      <tbody>{"".join(body)}</tbody></table></div>'''


CSS = """
  /* ---- data coverage (it borrows the tape's table styles) ---- */
  .cov td small { display:block; color:var(--faint); font-size:11.5px; }
  .cov .cov-bar { width:36%; min-width:200px; }
  .cov td:last-child { white-space:normal; min-width:200px; }
  .cov-track { position:relative; height:14px; border-bottom:1px solid var(--line); }
  .cov-span { position:absolute; top:1px; height:12px; border-radius:3px; background:#6e7681; min-width:3px; }
  .cov-old { position:absolute; left:6px; top:-1px; font-size:10.5px; font-weight:700; color:var(--bg); white-space:nowrap; }
  .cov-none { color:var(--faint); font-size:12px; }
"""
