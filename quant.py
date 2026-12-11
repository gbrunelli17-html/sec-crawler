"""
quant.py: the stats behind the Lab and the Company page (Stage 4 of docs/quant-plan.md).

Standard library only, so every step can be read and checked by hand. Each formula is written out in plain words,
with a five-day example you can redo on a calculator, in docs/quant-math.md; tests/test_quant.py uses the same
numbers.

Input is the saved price store (data/prices.json, from sources/prices.py and sources/tiingo_prices.py):
store["closes"][ticker][day] = {"c": close, "div": dividend paid that day, "split": split factor, ...}.
Prices are Tiingo's "Internal Use Only" data, so everything here is shown on the private page only.

Rules kept throughout:
  - returns are our own total returns, from the raw close plus dividends and splits (never Tiingo's adjClose,
    which is rewritten back in time each time a dividend is paid);
  - a number that can't be worked out honestly is None, never 0: too few days, no SPY, no shared days.
"""
import math
from statistics import mean, stdev

TRADING_DAYS = 252       # trading days in a year, used to annualise daily numbers
BENCHMARK = "SPY"
MIN_CORR_DAYS = 120      # fewer shared days than this: the correlation is left blank
YEAR = 252               # beta and Sharpe look at the last year of shared days


def closes(store, ticker):
    """[(day, close, dividend, split), ...] oldest first, from the saved store."""
    days = (store.get("closes") or {}).get(ticker) or {}
    return [(d, v["c"], v.get("div") or 0.0, v.get("split") or 1.0) for d, v in sorted(days.items()) if v.get("c")]


def daily_returns(rows):
    """{day: return} between back-to-back saved days, as total returns:

        return = (close today + dividend today) x split today / close yesterday - 1

    The split factor puts today's close back on yesterday's share count (a 10-for-1 split makes the close 10 times
    smaller; times 10, it compares with yesterday's again). The dividend is added back, so paying one isn't a loss.
    A gap in the saved days (a missing day) makes the next return span it; sources/prices.coverage counts those."""
    out = {}
    for (d0, c0, _, _), (d1, c1, div, split) in zip(rows, rows[1:]):
        if c0 > 0:
            out[d1] = (c1 + div) * split / c0 - 1
    return out


def growth_index(returns):
    """[(day, value), ...]: what $1 grows to, day by day, from the returns (the first value is after day one)."""
    value, out = 1.0, []
    for d in sorted(returns):
        value *= 1 + returns[d]
        out.append((d, value))
    return out


def volatility(returns, days):
    """Annualised volatility over the last `days` returns: the standard deviation of the daily returns
    (sample, n - 1) times the square root of 252. None with fewer than `days` returns."""
    r = [returns[d] for d in sorted(returns)][-days:]
    if len(r) < days or days < 2:
        return None
    return stdev(r) * math.sqrt(TRADING_DAYS)


def aligned(a, b, last=None):
    """Two return lists on the days both have, oldest first (optionally only the newest `last` shared days)."""
    days = sorted(set(a) & set(b))
    if last:
        days = days[-last:]
    return [a[d] for d in days], [b[d] for d in days]


def covariance(x, y):
    mx, my = mean(x), mean(y)
    return sum((p - mx) * (q - my) for p, q in zip(x, y)) / (len(x) - 1)


def beta(returns, market, last=YEAR, min_days=60):
    """How much the stock moved with SPY: covariance(stock, SPY) / variance(SPY), over the newest `last` shared days.
    1 = moved like SPY, 2 = twice as much, 0.5 = half. None with fewer than min_days shared days."""
    x, m = aligned(returns, market, last)
    if len(x) < min_days:
        return None
    var = covariance(m, m)
    return covariance(x, m) / var if var else None


def correlation(a, b, min_days=MIN_CORR_DAYS, last=YEAR):
    """Pearson correlation of two return series on their shared days (newest `last`): +1 moved together,
    0 no link, -1 opposite. None (blank) with fewer than min_days shared days."""
    x, y = aligned(a, b, last)
    if len(x) < min_days:
        return None
    sx, sy = stdev(x), stdev(y)
    return covariance(x, y) / (sx * sy) if sx and sy else None


def max_drawdown(returns):
    """The biggest fall from a high to a later low in the growth index, with both dates:
    {"drawdown": -0.25, "peak": day, "trough": day}. None with fewer than two returns."""
    idx = growth_index(returns)
    if len(idx) < 2:
        return None
    peak_day, peak = None, 1.0   # the start ($1) counts as the first high
    worst = {"drawdown": 0.0, "peak": None, "trough": None}
    for d, v in idx:
        if v > peak:
            peak, peak_day = v, d
        fall = v / peak - 1
        if fall < worst["drawdown"]:
            worst = {"drawdown": fall, "peak": peak_day or "start", "trough": d}
    return worst


def sharpe(returns, rf_year=0.0, last=YEAR, min_days=60):
    """Return per unit of risk over the newest `last` days, annualised:
    (average daily return - risk-free rate / 252) / standard deviation of daily returns x square root of 252.
    rf_year is the 3-month T-bill rate as a fraction (0.04 = 4%). FRED numbers are never saved, so the caller
    passes the rate in and shows it next to the result. None with fewer than min_days returns."""
    r = [returns[d] for d in sorted(returns)][-last:]
    if len(r) < min_days:
        return None
    sd = stdev(r)
    return (mean(r) - rf_year / TRADING_DAYS) / sd * math.sqrt(TRADING_DAYS) if sd else None


def total_return(returns, last):
    """Growth over the newest `last` returns, as a fraction (0.12 = +12%). None if there aren't that many."""
    r = [returns[d] for d in sorted(returns)][-last:]
    if len(r) < last:
        return None
    value = 1.0
    for x in r:
        value *= 1 + x
    return value - 1


def stats_for(store, ticker, rf_year=0.0):
    """Every number the Company page shows for one ticker. Values that can't be worked out are None."""
    rows = closes(store, ticker)
    r = daily_returns(rows)
    spy = daily_returns(closes(store, BENCHMARK))
    dd = max_drawdown({d: x for d, x in r.items() if d >= (sorted(r)[-YEAR] if len(r) >= YEAR else "")})
    return {
        "ticker": ticker, "days": len(rows), "first": rows[0][0] if rows else None, "last": rows[-1][0] if rows else None,
        "close": rows[-1][1] if rows else None,
        "return_1y": total_return(r, YEAR), "spy_1y": total_return(spy, YEAR),
        "vol_30": volatility(r, 30), "vol_90": volatility(r, 90),
        "beta": beta(r, spy), "sharpe": sharpe(r, rf_year), "rf_year": rf_year,
        "drawdown_1y": dd, "drawdown_all": max_drawdown(r),
    }


def correlation_matrix(store, tickers):
    """{(a, b): correlation} for every pair (a before b in the list). Blank pairs (too few days) are None."""
    rets = {t: daily_returns(closes(store, t)) for t in tickers}
    return {(a, b): correlation(rets[a], rets[b]) for i, a in enumerate(tickers) for b in tickers[i + 1:]}
