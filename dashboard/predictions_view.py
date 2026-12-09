"""
dashboard/predictions_view.py: the "Paper predictions" panel on Big picture. Private page only: page.py never
calls this for the public copy, and "paper-predictions" is on the public page's never-list.

It shows the score next to the two baselines (with counts, and percentages only once enough are scored), the
newest up/down calls with their results, and the written rules. Words used: up, down, no clear signal; never
buy, sell or any advice.
"""
import html

import predictions as pr
from dashboard.view import DOWN, RULE_TITLES, UP

e = html.escape
NEWEST = 15   # newest up/down calls listed
TITLES = {**RULE_TITLES, "profit_vs_cash": "Profit outgrowing cash from operations"}


def nice(d):
    from datetime import date
    x = date.fromisoformat(d)
    return f"{x:%b} {x.day}, {x.year}"


def share(right, n):
    """'7 of 12' always; ' (58%)' added only once MIN_SCORED are scored."""
    if not n:
        return '<span class="muted">none scored yet</span>'
    pct = f" <small>({right / n * 100:.0f}%)</small>" if n >= pr.MIN_SCORED else ""
    return f"{right} of {n}{pct}"


def score_table(scores):
    rows = []
    for h, s in scores.items():
        rows.append(f'''<tr><th scope="row">{h} trading day{"s" if h > 1 else ""}</th>
          <td>{share(s["rule"], s["scored"])}</td><td>{share(s["always_up"], s["scored"])}</td>
          <td>{share(s["repeat"], s["repeat_n"])}</td>
          <td>{s["waiting"]}</td><td>{s["gaps"]}</td><td>{s["no_signal"]}</td></tr>''')
    return f'''<table class="pp-score"><thead><tr><th scope="col">Ahead</th><th scope="col">Rule calls right</th>
      <th scope="col">"Always up" right, same days</th><th scope="col">"Repeat the last move" right, same days</th>
      <th scope="col">Waiting</th><th scope="col">Can't score (a day missing)</th><th scope="col">No clear signal</th></tr></thead>
      <tbody>{"".join(rows)}</tbody></table>'''


def arrow(call):
    if call == "up":
        return f'<span class="pp-call"><i style="color:{UP}" aria-hidden="true">▲</i> up</span>'
    if call == "down":
        return f'<span class="pp-call"><i style="color:{DOWN}" aria-hidden="true">▼</i> down</span>'
    return '<span class="pp-call muted">no clear signal</span>'


def result(r, prices, h):
    o = pr.outcome(r, prices, h)
    return f'<span class="pp-r pp-{(o or "").replace(" ", "-")}">{e(o or "")}</span>'


def newest_calls(rows, prices):
    calls = [r for r in rows if r["call"] in ("up", "down")][-NEWEST:][::-1]
    if not calls:
        return '<p class="muted">No up or down calls logged yet. Most days most companies get "no clear signal".</p>'
    items = []
    for r in calls:
        why = "; ".join(f'{TITLES.get(x["rule"], x["rule"])} ({x["way"]}, {nice(x["date"])})' for x in r["reasons"])
        items.append(f'''<tr><td>{nice(r["basis_day"])}</td>
          <td><button class="bp-tk" data-deep data-t="{e(r["ticker"])}">{e(r["ticker"])}</button></td>
          <td>{arrow(r["call"])}</td><td class="pp-why">{e(why)}</td>
          <td>{result(r, prices, 1)}</td><td>{result(r, prices, 5)}</td></tr>''')
    return f'''<table class="pp-calls"><thead><tr><th scope="col">After the close of</th><th scope="col">Company</th>
      <th scope="col">Call</th><th scope="col">From</th><th scope="col">1 day</th><th scope="col">5 days</th></tr></thead>
      <tbody>{"".join(items)}</tbody></table>'''


def rules_list():
    lines = "".join(f"<li><b>{e(TITLES.get(k, k))}</b>: {e(text)}</li>" for k, (text, _) in pr.RULES.items())
    return f'''<details class="pp-rules"><summary>The written rules (version {pr.RULES_VERSION})</summary>
      <p>A company's high findings dated in the {pr.WINDOW_DAYS} calendar days up to a close each point one way by this
        table. All one way: that's the call. Both ways, or none: no clear signal. Other kinds of finding don't count.
        The table is a guess written down in advance, to be tested, not a claim that a finding moves a price.</p>
      <ul>{lines}</ul></details>'''


def render(rows, prices):
    status = (prices or {}).get("status") or {}
    have = bool((prices or {}).get("closes"))
    if not have:
        head = ('<p class="muted">No closing prices saved yet' +
                (': add <code>FINNHUB_API_KEY</code> to <code>.env</code> (free from finnhub.io), then run a check.' if status.get("status") == "key missing"
                 else ". Each check after the market closes saves one.") + "</p>")
    else:
        days = sorted({d for t in prices["closes"].values() for d in t})
        head = f'<p class="bp-more">{len(days)} trading day{"s" if len(days) != 1 else ""} of closes saved, {nice(days[0])} to {nice(days[-1])}. {len(rows)} call{"" if len(rows) == 1 else "s"} logged.</p>'
    return f'''<div class="paper-predictions">
      {head}
      {score_table(pr.score(rows, prices or {}))}
      <h4 class="pp-h">Newest up and down calls</h4>
      {newest_calls(rows, prices or {})}
      {rules_list()}
      <p class="bp-more">Paper research only: each call is logged before the next session opens and never changed.
        Not advice, and a right call doesn't show that a finding caused the move. Closes from Finnhub (personal use).</p>
    </div>'''


CSS = r"""
  /* ---- Big picture: paper predictions (dashboard/predictions_view.py), private page only ---- */
  .pp-score, .pp-calls { width:100%; border-collapse:collapse; font-size:13.5px; font-variant-numeric:tabular-nums; }
  .pp-score th, .pp-score td, .pp-calls th, .pp-calls td { text-align:left; padding:7px 10px; border-top:1px solid var(--line); vertical-align:baseline; }
  .pp-score thead th, .pp-calls thead th { color:var(--faint); font-weight:500; font-size:12.5px; border-top:0; }
  .pp-score small { color:var(--faint); }
  .pp-h { margin:18px 0 6px; font-size:15px; }
  .pp-call i { font-style:normal; font-size:11px; }
  .pp-why { color:var(--dim); font-size:12.5px; }
  .pp-r { font-size:12.5px; color:var(--dim); }
  .pp-right { color:var(--text); font-weight:600; }
  .pp-wrong { color:var(--dim); text-decoration:line-through; text-decoration-color:var(--faint); }
  .pp-rules { margin-top:14px; font-size:13.5px; color:var(--dim); }
  .pp-rules summary { cursor:pointer; color:var(--text); }
  .pp-rules li { margin:3px 0; }
"""
