"""
paper/weekly.py: one short Markdown summary per week of live paper trading, in data/paper/weekly/<Monday>.md.

SIMULATED RESEARCH ONLY (CLAUDE.md): fake money, no brokerage, no real orders. The summary stays in data/paper/
(git-ignored) and on the Paper page: never in the notes, the public copy or the README. It says what the strategy's
simulated positions did, never "buy" or "sell" anything.

Only the current week's file is rewritten (the week isn't over yet); a past week's file is left as it was.
"""
from datetime import date, timedelta


def monday(day):
    """The Monday of the week a day falls in (a date or an ISO string)."""
    d = date.fromisoformat(str(day)[:10])
    return d - timedelta(days=d.weekday())


def money(v):
    return f"${v:,.0f}"


def pct(v):
    return "–" if v is None else f"{v * 100:+.1f}%"


def week_text(week, trades, equity, state):
    """The Markdown for one week. trades/equity are the live logs' rows; state is state.json."""
    end = week + timedelta(days=6)
    inside = lambda d: d and week <= date.fromisoformat(str(d)[:10]) <= end
    days = [r for r in equity if inside(r["day"])]
    before = [r for r in equity if date.fromisoformat(r["day"]) < week]
    start_row = before[-1] if before else (days[0] if days else None)   # last week's close, or this week's first day
    lines = [f"# Paper trading (simulated), week of {week.isoformat()}", "",
             "Simulated research with fake money: no brokerage, no real orders. Not investment advice.", ""]
    if not days:
        lines.append("No trading days marked this week yet.")
    else:
        a, b = start_row, days[-1]
        er = b["equity"] / a["equity"] - 1 if a["equity"] else None
        sr = b["spy"] / a["spy"] - 1 if a.get("spy") and b.get("spy") else None
        lines += [f"- Simulated equity: {money(a['equity'])} on {a['day']} to {money(b['equity'])} on {b['day']} ({pct(er)})",
                  f"- SPY over the same days: {pct(sr)}",
                  f"- Since live paper started ({str(state.get('started', '?'))[:10]}): {pct((state.get('summary') or {}).get('return'))}"]
    week_trades = [t for t in trades if t.get("kind") in ("open", "close", "skipped") and inside(t.get("day"))]
    lines += ["", "## The strategy's simulated positions this week", ""]
    if not week_trades:
        lines.append("None opened or closed.")
    for t in week_trades:
        if t["kind"] == "open":
            lines.append(f"- {t['day']}: simulated position opened in {t['ticker']}, {t['shares']} shares at ${t['price']:.2f} ({t.get('why', '')})")
        elif t["kind"] == "close":
            lines.append(f"- {t['day']}: simulated position in {t['ticker']} closed at ${t['price']:.2f}, "
                         f"{'+' if t['pnl'] >= 0 else '−'}{money(abs(t['pnl']))} ({t.get('why', '')})")
        else:
            lines.append(f"- {t['day']}: {t['ticker']} skipped ({t.get('skip', '')})")
    held = state.get("positions") or {}
    lines += ["", f"Open simulated positions at the end of the run: {', '.join(sorted(held)) or 'none'}.", ""]
    return "\n".join(lines)


def write_week(folder, trades, equity, state, today=None):
    """Write (or rewrite) the current week's file. Returns its path."""
    week = monday(today or date.today())
    out = folder / "weekly"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{week.isoformat()}.md"
    path.write_text(week_text(week, trades, equity, state), encoding="utf-8")
    return path


def fill_lines(fills):
    """One plain line per new simulated fill or close, for a Mac notification."""
    out = []
    for t in fills:
        if t["kind"] == "open":
            out.append(f"Simulated position opened in {t['ticker']} ({t['shares']} shares at ${t['price']:.2f})")
        elif t["kind"] == "close":
            out.append(f"Simulated position in {t['ticker']} closed ({'+' if t['pnl'] >= 0 else '−'}{money(abs(t['pnl']))})")
    return out
