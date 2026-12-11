"""Tests for quant.py, on the made-up five-day example worked by hand in docs/quant-math.md."""
import unittest

import quant

# docs/quant-math.md's example: closes 100, 102, 100.98, 104.0094, 101.929212 (returns +2%, -1%, +3%, -2%)
CLOSES = [100.0, 102.0, 100.98, 104.0094, 101.929212]
SPY = [0.01, -0.005, 0.012, -0.01]
DAYS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]


def store(closes=CLOSES, extra=None):
    days = {d: {"c": c} for d, c in zip(DAYS, closes)}
    for d, more in (extra or {}).items():
        days[d].update(more)
    return {"closes": {"X": days}}


class QuantTest(unittest.TestCase):
    def setUp(self):
        self.r = quant.daily_returns(quant.closes(store(), "X"))
        self.m = dict(zip(DAYS[1:], SPY))

    def test_daily_returns(self):
        self.assertEqual([round(self.r[d], 6) for d in DAYS[1:]], [0.02, -0.01, 0.03, -0.02])

    def test_dividend_is_not_a_loss(self):
        r = quant.daily_returns(quant.closes(store([100.0, 99.0] + CLOSES[2:], {DAYS[1]: {"div": 1.0}}), "X"))
        self.assertAlmostEqual(r[DAYS[1]], 0.0)

    def test_split_is_not_a_crash(self):
        r = quant.daily_returns(quant.closes(store([100.0, 10.0] + CLOSES[2:], {DAYS[1]: {"split": 10.0}}), "X"))
        self.assertAlmostEqual(r[DAYS[1]], 0.0)

    def test_total_return(self):
        self.assertAlmostEqual(quant.total_return(self.r, 4), 0.01929212)
        self.assertIsNone(quant.total_return(self.r, 5))   # not that many days: blank, not 0

    def test_volatility(self):
        self.assertAlmostEqual(quant.volatility(self.r, 4), 0.023805 * 252 ** 0.5, places=4)   # 2.38% a day, 37.8% a year
        self.assertIsNone(quant.volatility(self.r, 30))

    def test_beta(self):
        self.assertAlmostEqual(quant.beta(self.r, self.m, min_days=2), 2.17, places=2)
        self.assertIsNone(quant.beta(self.r, self.m))   # under 60 shared days

    def test_correlation(self):
        self.assertAlmostEqual(quant.correlation(self.r, self.m, min_days=2), 0.995, places=3)
        self.assertIsNone(quant.correlation(self.r, self.m))   # under 120 shared days: blank

    def test_max_drawdown(self):
        dd = quant.max_drawdown(self.r)
        self.assertAlmostEqual(dd["drawdown"], -0.02)
        self.assertEqual((dd["peak"], dd["trough"]), (DAYS[3], DAYS[4]))

    def test_sharpe(self):
        self.assertAlmostEqual(quant.sharpe(self.r, 0.0, min_days=2), 3.33, places=2)
        self.assertLess(quant.sharpe(self.r, 0.04, min_days=2), quant.sharpe(self.r, 0.0, min_days=2))

    def test_stats_for_missing_ticker_is_all_blank(self):
        s = quant.stats_for({"closes": {}}, "ZZZ")
        self.assertEqual(s["days"], 0)
        self.assertIsNone(s["beta"])
        self.assertIsNone(s["vol_30"])

    def test_correlation_matrix_blank_when_short(self):
        st = {"closes": {"A": store()["closes"]["X"], "B": store()["closes"]["X"]}}
        self.assertEqual(quant.correlation_matrix(st, ["A", "B"]), {("A", "B"): None})


if __name__ == "__main__":
    unittest.main()
