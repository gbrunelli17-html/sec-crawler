"""Tests for sources/prices.py, predictions.py and the private panel. Made-up prices and findings only."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import predictions as pr
from dashboard import predictions_view
from sources import prices
from sources.prices import NY


def ny(y, m, d, h, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=NY)


def finding(ticker, rule, day, strength="high", numbers=()):
    return {"ticker": ticker, "rule": rule, "date": day, "strength": strength, "numbers": list(numbers), "link": "https://sec.gov/x"}


class FakeResponse:
    def __init__(self, status, body=None):
        self.status_code, self.body = status, body

    def json(self):
        return self.body


class PricesTest(unittest.TestCase):
    T_DEC4_CLOSE = int(ny(2026, 12, 4, 16, 0).timestamp())   # a Friday, at the close

    def test_close_saved_after_the_session(self):
        store = {}
        day = prices.record(store, "AAPL", {"c": 101.0, "pc": 100.0, "o": 99.5, "h": 102.0, "l": 99.0, "t": self.T_DEC4_CLOSE},
                            ny(2026, 12, 7, 6, 30))
        self.assertEqual(day, ("2026-12-04", "added"))
        self.assertEqual(store["closes"]["AAPL"]["2026-12-04"],
                         {"c": 101.0, "pc": 100.0, "o": 99.5, "h": 102.0, "l": 99.0, "src": "finnhub"})

    def test_first_saved_value_stays(self):
        store = {}
        self.assertEqual(prices.merge_day(store, "AAPL", "2026-12-04", {"c": 100.0, "pc": None, "src": "tiingo"}), "added")
        self.assertEqual(prices.merge_day(store, "AAPL", "2026-12-04", {"c": 100.5, "pc": None, "src": "finnhub"}), "differs")
        self.assertEqual(store["closes"]["AAPL"]["2026-12-04"]["c"], 100.0)
        self.assertEqual(store["closes"]["AAPL"]["2026-12-04"]["src"], "tiingo")

    def test_same_close_fills_missing_fields_only(self):
        """Days saved before open/high/low/src were kept get them from a matching report; the close never changes."""
        store = {"closes": {"AAPL": {"2026-12-08": {"c": 354.05, "pc": 349.46}}}}
        r = prices.merge_day(store, "AAPL", "2026-12-08", {"c": 354.05, "pc": 349.0, "o": 350.0, "h": 355.0, "l": 349.0, "src": "tiingo"})
        self.assertEqual(r, "same")
        self.assertEqual(store["closes"]["AAPL"]["2026-12-08"],
                         {"c": 354.05, "pc": 349.46, "o": 350.0, "h": 355.0, "l": 349.0, "src": "tiingo"})

    def test_within_a_cent_is_same(self):
        store = {}
        prices.merge_day(store, "AAPL", "2026-12-04", {"c": 100.0, "pc": None, "src": "tiingo"})
        self.assertEqual(prices.merge_day(store, "AAPL", "2026-12-04", {"c": 100.004, "pc": None, "src": "finnhub"}), "same")

    def test_refresh_counts_only_new_days_and_says_differs(self):
        said = []
        store = {"closes": {"AAPL": {"2026-12-04": {"c": 100.0, "pc": 99.0, "src": "tiingo"}},
                            "MSFT": {"2026-12-04": {"c": 10.0, "pc": 9.0, "src": "tiingo"}}}}
        answers = [FakeResponse(200, {"c": 100.5, "pc": 99.0, "t": self.T_DEC4_CLOSE}),    # differs from Tiingo's
                   FakeResponse(200, {"c": 10.0, "pc": 9.0, "t": self.T_DEC4_CLOSE})]       # the same again
        got = prices.refresh(store, ["AAPL", "MSFT"], key="k", get=lambda p: answers.pop(0), sleep=lambda s: None,
                             now=ny(2026, 12, 7, 6, 30), say=said.append)
        self.assertEqual(got, 0)
        self.assertTrue(any("AAPL" in s and "differs" in s for s in said))

    def test_quote_during_trading_is_not_a_close(self):
        t = int(ny(2026, 12, 4, 11, 0).timestamp())
        self.assertIsNone(prices.record({}, "AAPL", {"c": 101.0, "pc": 100.0, "t": t}, ny(2026, 12, 4, 11, 5)))

    def test_unknown_symbol_zeros_are_skipped(self):
        self.assertIsNone(prices.record({}, "ZZZZ", {"c": 0, "pc": 0, "t": 0}, ny(2026, 12, 7, 6, 30)))

    def test_no_key_says_so(self):
        store = {}
        with self.assertRaises(KeyError):
            prices.refresh(store, ["AAPL"], key="")
        self.assertEqual(store["status"]["status"], "key missing")

    def test_refresh_and_429_midway(self):
        answers = [FakeResponse(200, {"c": 10.0, "pc": 9.0, "t": self.T_DEC4_CLOSE}), FakeResponse(429)]
        store = {}
        got = prices.refresh(store, ["AAPL", "BRK-B"], key="k", get=lambda p: answers.pop(0), sleep=lambda s: None,
                             now=ny(2026, 12, 7, 6, 30), say=lambda s: None)
        self.assertEqual(got, 1)
        self.assertEqual(store["status"]["status"], "partly")


class CallTest(unittest.TestCase):
    def test_one_way_findings_make_the_call(self):
        call, why = pr.call_for("BA", [finding("BA", "insider_cluster", "2026-12-03")], "2026-12-04")
        self.assertEqual(call, "up")
        self.assertEqual(why[0]["rule"], "insider_cluster")

    def test_both_ways_or_none_is_no_clear_signal(self):
        found = [finding("BA", "insider_cluster", "2026-12-03"), finding("BA", "large_sale", "2026-12-02")]
        self.assertEqual(pr.call_for("BA", found, "2026-12-04")[0], "no clear signal")
        self.assertEqual(pr.call_for("BA", [], "2026-12-04")[0], "no clear signal")

    def test_only_high_and_recent_and_directional_findings_count(self):
        found = [finding("BA", "large_sale", "2026-12-03", "medium"),        # not high
                 finding("BA", "large_sale", "2026-11-01"),                   # too old
                 finding("BA", "large_sale", "2026-12-05"),                   # after the close it's made on
                 finding("BA", "risk_factor_changes", "2026-12-03"),          # no direction in the table
                 finding("MU", "large_sale", "2026-12-03")]                   # another company
        self.assertEqual(pr.call_for("BA", found, "2026-12-04")[0], "no clear signal")

    def test_sign_rules(self):
        self.assertEqual(pr.direction(finding("X", "fund_count", "", numbers=[["Change", "+41.4%"]])), "up")
        self.assertEqual(pr.direction(finding("X", "sector_outlier", "", numbers=[["Difference", "-41 points"]])), "down")
        self.assertEqual(pr.direction(finding("X", "share_count", "", numbers=[["Change", "-13.6%"]])), "up")
        self.assertEqual(pr.direction(finding("X", "market_extreme", "", numbers=[["Place", "bottom 1.0%"]])), "down")
        self.assertIsNone(pr.direction(finding("X", "fund_count", "", numbers=[])))   # missing number: no direction


class LogAndScoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.log = Path(self.dir.name) / "p.jsonl"
        # made-up closes: Fri Dec 4, then Mon Dec 7 .. Fri Dec 11, each day's pc the day before's c
        closes, prev = {}, 99.0
        for d, c in [("2026-12-04", 100.0), ("2026-12-07", 101.0), ("2026-12-08", 99.0), ("2026-12-09", 102.0),
                     ("2026-12-10", 103.0), ("2026-12-11", 104.0)]:
            closes[d] = {"c": c, "pc": prev}
            prev = c
        self.full = {"closes": {"BA": closes}}

    def tearDown(self):
        self.dir.cleanup()

    def test_logged_once_and_only_before_the_open(self):
        p = {"closes": {"BA": {"2026-12-04": {"c": 100.0, "pc": 99.0}}}}
        found = [finding("BA", "insider_cluster", "2026-12-03")]
        self.assertEqual(pr.make(p, found, ["BA"], self.log, now=ny(2026, 12, 7, 6, 30)), 1)
        self.assertEqual(pr.make(p, found, ["BA"], self.log, now=ny(2026, 12, 7, 7, 0)), 0)   # already logged
        self.log.unlink()
        self.assertEqual(pr.make(p, found, ["BA"], self.log, now=ny(2026, 12, 7, 9, 31)), 0)  # Monday's session has opened
        self.assertFalse(self.log.exists())

    def test_log_is_only_added_to(self):
        p = {"closes": {"BA": {"2026-12-04": {"c": 100.0, "pc": 99.0}}, "MU": {"2026-12-04": {"c": 50.0, "pc": 51.0}}}}
        pr.make(p, [], ["BA"], self.log, now=ny(2026, 12, 7, 6, 30))
        first = self.log.read_text()
        pr.make(p, [], ["BA", "MU"], self.log, now=ny(2026, 12, 7, 6, 31))
        self.assertTrue(self.log.read_text().startswith(first))
        rows = pr.read_log(self.log)
        self.assertEqual([r["ticker"] for r in rows], ["BA", "MU"])
        self.assertEqual(rows[0]["last_move"], "up")
        self.assertEqual(rows[1]["last_move"], "down")

    def test_scoring_against_baselines(self):
        rows = [{"ticker": "BA", "basis_day": "2026-12-04", "basis_close": 100.0, "last_move": "up", "call": "down",
                 "horizons": [1, 5], "reasons": []}]
        s = pr.score(rows, self.full)
        # 1 day: 100 -> 101 (up): "down" wrong, always up right, repeat the last move (up) right
        self.assertEqual((s[1]["scored"], s[1]["rule"], s[1]["always_up"], s[1]["repeat"]), (1, 0, 1, 1))
        # 5 days: 100 -> 104 on Dec 11
        self.assertEqual((s[5]["scored"], s[5]["rule"]), (1, 0))

    def test_waiting_and_missing_day(self):
        rows = [{"ticker": "BA", "basis_day": "2026-12-04", "basis_close": 100.0, "last_move": "up", "call": "up", "horizons": [1, 5], "reasons": []}]
        short = {"closes": {"BA": {d: v for d, v in self.full["closes"]["BA"].items() if d <= "2026-12-08"}}}
        self.assertEqual(pr.score(rows, short)[5]["waiting"], 1)
        gap = {"closes": {"BA": {d: v for d, v in self.full["closes"]["BA"].items() if d != "2026-12-08"}}}
        self.assertEqual(pr.outcome(rows[0], gap, 5), "missing day")   # Dec 9's pc isn't Dec 7's close: a day is missing
        self.assertEqual(pr.outcome(rows[0], gap, 1), "right")

    def test_no_clear_signal_isnt_scored(self):
        rows = [{"ticker": "BA", "basis_day": "2026-12-04", "basis_close": 100.0, "last_move": "up", "call": "no clear signal", "horizons": [1, 5], "reasons": []}]
        s = pr.score(rows, self.full)
        self.assertEqual((s[1]["scored"], s[1]["no_signal"]), (0, 1))


class PanelTest(unittest.TestCase):
    def test_counts_without_percent_until_enough(self):
        self.assertEqual(predictions_view.share(3, 5), "3 of 5")
        self.assertIn("%", predictions_view.share(20, pr.MIN_SCORED))

    def test_no_advice_words(self):
        rows = [{"ticker": "BA", "basis_day": "2026-12-04", "basis_close": 100.0, "last_move": "up", "call": "up",
                 "horizons": [1, 5], "reasons": [{"rule": "fund_count", "date": "2026-12-03", "way": "up", "link": ""}]}]
        out = predictions_view.render(rows, {"closes": {"BA": {"2026-12-04": {"c": 100.0, "pc": 99.0}}}}).lower()
        for word in ("should", "recommend", "target price", "confidence", "you buy", "to buy", "to sell"):   # finding names may say "buy"
            self.assertNotIn(word, out)

    def test_key_missing_message(self):
        out = predictions_view.render([], {"status": {"status": "key missing"}})
        self.assertIn("FINNHUB_API_KEY", out)


class PublicCopyTest(unittest.TestCase):
    def test_never_list_covers_the_panel(self):
        import sec_crawler
        self.assertIn("paper-predictions", sec_crawler.PUBLIC_NEVER)

    def test_never_lists_cover_tiingo(self):
        import re
        import check_public
        import sec_crawler
        self.assertIn("tiingo", sec_crawler.PUBLIC_NEVER)
        self.assertTrue(any(re.search(p, "price data from tiingo", re.I) for p, _ in check_public.NEVER))


if __name__ == "__main__":
    unittest.main()
