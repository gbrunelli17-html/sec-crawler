"""
research/event_study.py: how each kind of finding's stock did against SPY after it became public.
Every choice here was frozen first in docs/event-study-rules.md; this file only carries it out.

Run from the project folder (no internet; saved data only):
    python3 research/event_study.py              # development years (entries before 2026)
    python3 research/event_study.py --held-out   # + the held-out year (2026): run once, after the write-up

Reads data/findings.json (live), data/replay_findings.json (research/replay.py) and data/prices.json.
Writes data/event_study.json for the Research page (private: prices are Tiingo's, Internal Use Only).
"""
import argparse
import json
import random
import statistics
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import quant   # noqa: E402
import sec_crawler   # noqa: E402
import timing   # noqa: E402

WINDOWS = (1, 5, 20)       # trading days, the entry day counting as day 1
MIN_EVENTS = 30            # under this: "sample too small"
DRAWS, SEED = 2000, 2026   # the company-clustered bootstrap, as in research/rule_test.py
HELD_OUT_FROM = "2026-01-01"
OUT = sec_crawler.DATA / "event_study.json"
REPLAY = sec_crawler.DATA / "replay_findings.json"


def key(f):
    return (f["rule"], f["ticker"], tuple(sorted(f.get("docs") or [])) or f.get("link", ""))


def merge(live, replayed):
    """One list, each finding once: a finding that is both live and replayed counts once, as live."""
    out, seen = [], set()
    for f in live:
        out.append({**f, "source": "live"})
        seen.add(key(f))
    out += [f for f in replayed if key(f) not in seen]
    return out


def window_return(rows, start, days):
    """Total return from the open of rows[start] to the close of rows[start + days - 1]:
    the first day from its own open (open and close are on the same share basis, so no split factor), the
    rest close to close with dividends and splits (quant.daily_returns). None if a day lacks an open or close.
    rows: [(day, open, close, dividend, split), ...] oldest first."""
    if start + days > len(rows):
        return None
    d0, o, c, div, _ = rows[start]
    if not o or not c:
        return None
    value = (c + div) / o
    for i in range(start + 1, start + days):
        prev, (_, _, c1, div1, split1) = rows[i - 1][2], rows[i]
        if not prev or not c1:
            return None
        value *= (c1 + div1) * split1 / prev
    return value - 1


def price_rows(store, ticker):
    days = (store.get("closes") or {}).get(ticker) or {}
    return [(d, v.get("o"), v["c"], v.get("div") or 0.0, v.get("split") or 1.0) for d, v in sorted(days.items()) if v.get("c")]


def measure(events, store):
    """[{event..., "entry": day, "excess": {1: x, 5: x, 20: x}}, ...]. Every window is checked against the
    entry (timing.check_window): a price from before the finding was public stops the study."""
    spy = price_rows(store, quant.BENCHMARK)
    spy_days = [r[0] for r in spy]
    spy_at = {d: i for i, d in enumerate(spy_days)}
    cache, out = {}, []
    for f in events:
        rows = cache.setdefault(f["ticker"], price_rows(store, f["ticker"]))
        at = {r[0]: i for i, r in enumerate(rows)}
        entry = timing.earliest_fill(timing.to_ny(f.get("public_at")), spy_days)
        res = {**f, "entry": entry, "excess": {}, "missing": []}
        for w in WINDOWS:
            if entry is None or entry not in at or entry not in spy_at:
                res["missing"].append(w)
                continue
            i, j = at[entry], spy_at[entry]
            window = [r[0] for r in rows[i:i + w]]
            if window != spy_days[j:j + w]:   # the company's saved days must be SPY's trading days, none missing
                res["missing"].append(w)
                continue
            timing.check_window(entry, window)
            stock, bench = window_return(rows, i, w), window_return(spy, j, w)
            if stock is None or bench is None:
                res["missing"].append(w)
                continue
            res["excess"][w] = stock - bench
        out.append(res)
    return out


def drop_overlaps(rows, w, trading_days):
    """Within one kind and company, an event whose entry falls inside the window of the event kept before it is
    dropped, so a stretch of prices is counted once."""
    pos = {d: i for i, d in enumerate(trading_days)}
    kept, last = [], {}
    for r in sorted(rows, key=lambda r: r["entry"]):
        k = (r["rule"], r["ticker"])
        if k in last and pos[r["entry"]] < pos[last[k]] + w:
            continue
        last[k] = r["entry"]
        kept.append(r)
    return kept


def bootstrap(rows, w):
    """95% range for the average excess return, drawing companies with replacement (all of each one's events)."""
    by_co = {}
    for r in rows:
        by_co.setdefault(r["ticker"], []).append(r["excess"][w])
    names, rnd, means = sorted(by_co), random.Random(SEED), []
    for _ in range(DRAWS):
        xs = [x for t in (rnd.choice(names) for _ in names) for x in by_co[t]]
        if xs:
            means.append(statistics.mean(xs))
    means.sort()
    return (means[int(0.025 * len(means))], means[int(0.975 * len(means)) - 1]) if len(means) >= 100 else None


def summarize(measured, trading_days, held_out):
    """{rule: {window: {...}}} for the chosen years."""
    out = {}
    for rule in sorted({r["rule"] for r in measured}):
        mine = [r for r in measured if r["rule"] == rule and r["entry"]]
        mine = [r for r in mine if (r["entry"] >= HELD_OUT_FROM) == held_out]
        out[rule] = {}
        for w in WINDOWS:
            ok = drop_overlaps([r for r in mine if w in r["excess"]], w, trading_days)
            xs = [r["excess"][w] for r in ok]
            n = len(xs)
            out[rule][w] = {
                "n": n, "companies": len({r["ticker"] for r in ok}),
                "live": sum(1 for r in ok if r.get("source") == "live"),
                "not_complete": sum(1 for r in mine if w not in r["excess"]),
                "mean": statistics.mean(xs) if xs else None, "median": statistics.median(xs) if xs else None,
                "hit": sum(1 for x in xs if x > 0) / n if n else None,
                "range95": bootstrap(ok, w) if n >= 2 else None,
                "too_small": n < MIN_EVENTS,
            }
    return out


def pct(x):
    return "   -   " if x is None else f"{x * 100:+6.2f}%"


def show(title, summary):
    print(f"\n{title}")
    print(f"{'kind':24} {'win':>3} {'n':>5} {'cos':>4} {'average':>8} {'median':>8} {'beat SPY':>8}  95% range (company bootstrap)")
    for rule, by_w in summary.items():
        for w, s in by_w.items():
            rng = f"{pct(s['range95'][0])} to {pct(s['range95'][1])}" if s["range95"] else "-"
            note = "  sample too small" if s["too_small"] else ("  range includes 0" if s["range95"] and s["range95"][0] <= 0 <= s["range95"][1] else "")
            hit = f"{s['hit'] * 100:7.0f}%" if s["hit"] is not None else "      -"
            print(f"{rule:24} {w:>3} {s['n']:>5} {s['companies']:>4} {pct(s['mean']):>8} {pct(s['median']):>8} {hit:>8}  {rng}{note}")


def main():
    ap = argparse.ArgumentParser(description="Event study: excess returns after each kind of finding (docs/event-study-rules.md).")
    ap.add_argument("--held-out", action="store_true", help="add the held-out year (run once, after the development write-up)")
    args = ap.parse_args()
    live = (sec_crawler.load_cache(sec_crawler.FINDINGS_FILE) or {}).get("findings", [])
    if any("public_at" not in f for f in live):   # saved before findings carried public_at: work it out the same way
        from findings.rules import add_public_at
        from sources.insider_history import with_history
        saved = sec_crawler.load_cache(sec_crawler.DATA_FILE)
        add_public_at(live, with_history(saved.get("filings", []), sec_crawler.load_cache(sec_crawler.INSIDER_HISTORY_FILE)))
    replay = (json.loads(REPLAY.read_text()) if REPLAY.exists() else {}).get("findings", [])
    if not replay:
        print("No replayed findings yet: run python3 research/replay.py --accounting first.")
    store = sec_crawler.load_cache(sec_crawler.PRICES_FILE)
    spy_days = [r[0] for r in price_rows(store, quant.BENCHMARK)]
    if not spy_days:
        sys.exit("No SPY prices saved yet: the study measures against SPY, so it can't run.")
    measured = measure(merge(live, replay), store)
    dev = summarize(measured, spy_days, held_out=False)
    show(f"Development (entries before {HELD_OUT_FROM}), excess return vs SPY", dev)
    result = {"made": date.today().isoformat(), "windows": list(WINDOWS), "min_events": MIN_EVENTS,
              "prices_from": spy_days[0], "prices_to": spy_days[-1], "development": dev,
              "events": len(measured), "no_entry": sum(1 for r in measured if not r["entry"]),
              "sources": {"live": len(live), "replayed": len(replay)}}
    if args.held_out:
        held = summarize(measured, spy_days, held_out=True)
        show(f"Held-out (entries from {HELD_OUT_FROM}), excess return vs SPY", held)
        result["held_out"] = held
    elif OUT.exists():   # keep a held-out result already written down
        old = json.loads(OUT.read_text())
        if "held_out" in old:
            result["held_out"], result["held_out_made"] = old["held_out"], old.get("held_out_made", old.get("made"))
    if args.held_out:
        result["held_out_made"] = result["made"]
    OUT.write_text(json.dumps(result))
    print(f"\n{len(measured)} findings ({result['sources']['live']} live, {result['sources']['replayed']} replayed), "
          f"{result['no_entry']} with no saved trading day after they were public. Wrote {OUT.relative_to(sec_crawler.DATA.parent)}.")
    print("Says what happened after each kind of finding. A difference doesn't show the finding caused it. Not advice.")


if __name__ == "__main__":
    main()
