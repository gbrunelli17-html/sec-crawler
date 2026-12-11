"""Tests for sources/tiingo_prices.py: past daily prices from Tiingo. Made-up prices only, no internet."""
import unittest
from datetime import date

from sources import prices, tiingo_prices as tp


def row(day, close, split=1.0):
    return {"date": f"{day}T00:00:00.000Z", "open": close - 1, "high": close + 1, "low": close - 2, "close": close,
            "splitFactor": split}


class FakeResponse:
    def __init__(self, status, body=None):
        self.status_code, self.body = status, body

    def json(self):
        return self.body


class FakeGet:
    """Answers in order, and remembers what it was asked."""
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, params, headers):
        self.calls.append((url, params, headers))
        return self.answers.pop(0) if self.answers else FakeResponse(200, [])


class ToDaysTest(unittest.TestCase):
    def test_rows_to_days_links_previous_close(self):
        days = tp.to_days([row("2026-12-02", 10.0), row("2026-12-03", 11.0), row("2026-12-04", 12.0)])
        self.assertEqual([d for d, _ in days], ["2026-12-02", "2026-12-03", "2026-12-04"])
        self.assertEqual([v["pc"] for _, v in days], [None, 10.0, 11.0])
        self.assertEqual(days[0][1]["src"], "tiingo")
        self.assertEqual((days[0][1]["o"], days[0][1]["h"], days[0][1]["l"]), (9.0, 11.0, 8.0))

    def test_split_marked_only_when_not_one(self):
        days = dict(tp.to_days([row("2026-12-03", 10.0), row("2026-12-04", 5.0, split=2.0)]))
        self.assertNotIn("split", days["2026-12-03"])
        self.assertEqual(days["2026-12-04"]["split"], 2.0)

    def test_rows_without_close_skipped(self):
        days = tp.to_days([{"date": "2026-12-03T00:00:00.000Z", "close": None}, row("2026-12-04", 5.0)])
        self.assertEqual([d for d, _ in days], ["2026-12-04"])


class WantedTest(unittest.TestCase):
    def store(self, *days, past_done=True):
        s = {"closes": {"AAPL": {d: {"c": 1.0, "pc": 1.0, "src": "finnhub"} for d in days}}}
        if past_done:   # the company's past year was already asked for once
            s["tiingo_full"] = {"AAPL": tp.PAST_DAYS}
        return s

    def test_wanted_new_company_asks_five_years(self):
        self.assertEqual(tp.wanted({}, ["AAPL"], date(2026, 12, 9))[0][:2], ("AAPL", "2021-12-05"))

    def test_wanted_ignores_weekends(self):
        self.assertEqual(tp.wanted(self.store("2026-12-04", "2026-12-07"), ["AAPL"], date(2026, 12, 8)), [])

    def test_wanted_finds_a_gap(self):
        self.assertEqual(tp.wanted(self.store("2026-11-02", "2026-11-20"), ["AAPL"], date(2026, 11, 23)),
                         [("AAPL", "2026-11-03", "2026-11-19")])

    def test_wanted_one_day_only_saved_asks_for_the_past(self):
        """Tonight's state: one Finnhub close each. The year before it is missing, so it's asked for."""
        self.assertEqual(tp.wanted(self.store("2026-12-08", past_done=False), ["AAPL"], date(2026, 12, 9)),
                         [("AAPL", "2021-12-05", "2026-12-08")])


class RefreshTest(unittest.TestCase):
    TODAY = date(2026, 12, 9)

    def test_refresh_sends_key_in_header_not_url(self):
        get = FakeGet([FakeResponse(200, [row("2026-12-07", 10.0), row("2026-12-08", 11.0)])])
        tp.refresh({}, ["AAPL"], key="k", get=get, sleep=lambda s: None, today=self.TODAY, say=lambda s: None)
        url, params, headers = get.calls[0]
        self.assertEqual(headers["Authorization"], "Token k")
        self.assertNotIn("k", url.replace("tiingo", "").replace("daily", "").replace("api", ""))
        self.assertNotIn("token", {k.lower() for k in params})
        self.assertEqual(url, "https://api.tiingo.com/tiingo/daily/AAPL/prices")

    def test_unknown_ticker_and_429(self):
        said = []
        get = FakeGet([FakeResponse(404, {"detail": "Not found."}), FakeResponse(200, [row("2026-12-08", 11.0)]),
                       FakeResponse(429, {})])
        store = {}
        tp.refresh(store, ["ZZZZ", "AAPL", "MSFT"], key="k", get=get, sleep=lambda s: None, today=self.TODAY, say=said.append)
        self.assertEqual(list(store["closes"]), ["AAPL"])
        self.assertEqual(store["tiingo_status"]["status"], "partly")
        self.assertTrue(any("ZZZZ" in s for s in said))

    def test_existing_finnhub_day_not_overwritten(self):
        said = []
        store = {"closes": {"AAPL": {"2026-12-08": {"c": 100.0, "pc": 99.0, "src": "finnhub"}}}}
        get = FakeGet([FakeResponse(200, [row("2026-12-07", 99.0), row("2026-12-08", 100.5)])])
        tp.refresh(store, ["AAPL"], key="k", get=get, sleep=lambda s: None, today=self.TODAY, say=said.append)
        self.assertEqual(store["closes"]["AAPL"]["2026-12-08"]["c"], 100.0)
        self.assertEqual(store["closes"]["AAPL"]["2026-12-07"]["c"], 99.0)
        self.assertTrue(any("differs" in s for s in said))
        self.assertEqual(store["differs"]["AAPL"], ["2026-12-08"])   # flagged for the Data page, left alone

    def test_first_day_of_a_stretch_takes_pc_from_the_saved_day_before(self):
        store = {"closes": {"AAPL": {"2026-11-02": {"c": 50.0, "pc": 49.0, "src": "finnhub"},
                                     "2026-11-20": {"c": 60.0, "pc": 59.0, "src": "finnhub"}}},
                 "tiingo_full": {"AAPL": tp.PAST_DAYS}}
        get = FakeGet([FakeResponse(200, [row("2026-11-03", 51.0), row("2026-11-04", 52.0)])])
        tp.refresh(store, ["AAPL"], key="k", get=get, sleep=lambda s: None, today=date(2026, 11, 23), say=lambda s: None)
        self.assertEqual(store["closes"]["AAPL"]["2026-11-03"]["pc"], 50.0)

    def test_no_key_raises_and_says_so(self):
        store = {}
        with self.assertRaises(KeyError):
            tp.refresh(store, ["AAPL"], key="")
        self.assertEqual(store["tiingo_status"]["status"], "key missing")

    def test_budget_respected(self):
        get = FakeGet([])
        tickers = [f"T{i}" for i in range(50)]
        tp.refresh({}, tickers, key="k", get=get, sleep=lambda s: None, today=self.TODAY, say=lambda s: None, budget=40)
        self.assertEqual(len(get.calls), 40)

    def test_a_broken_answer_stops_without_crashing(self):
        class Broken(FakeResponse):
            def json(self):
                raise ValueError("not JSON")
        store = {}
        get = FakeGet([Broken(200)])
        tp.refresh(store, ["AAPL"], key="secret-key", get=get, sleep=lambda s: None, today=self.TODAY, say=lambda s: None)
        self.assertEqual(store["tiingo_status"]["status"], "failed")
        self.assertNotIn("secret-key", str(store))

    def test_past_asked_once_then_remembered(self):
        store = {}
        get = FakeGet([FakeResponse(200, [row("2026-12-08", 11.0)])])
        tp.refresh(store, ["AAPL"], key="k", get=get, sleep=lambda s: None, today=self.TODAY, say=lambda s: None)
        self.assertEqual(store["tiingo_full"]["AAPL"], tp.PAST_DAYS)
        self.assertEqual(tp.wanted(store, ["AAPL"], self.TODAY), [])

    def test_unfillable_gap_not_asked_again(self):
        store = {"closes": {"AAPL": {"2026-11-02": {"c": 50.0, "pc": 49.0, "src": "finnhub"},
                                     "2026-11-20": {"c": 60.0, "pc": 59.0, "src": "finnhub"}}},
                 "tiingo_full": {"AAPL": tp.PAST_DAYS}}
        get = FakeGet([FakeResponse(200, [])])   # Tiingo has nothing for that stretch
        tp.refresh(store, ["AAPL"], key="k", get=get, sleep=lambda s: None, today=date(2026, 11, 23), say=lambda s: None)
        get2 = FakeGet([])
        tp.refresh(store, ["AAPL"], key="k", get=get2, sleep=lambda s: None, today=date(2026, 11, 23), say=lambda s: None)
        self.assertEqual(get2.calls, [])

    def test_new_company_stops_before_today(self):
        """Today's row may still be corrected (until 8 PM New York): never asked for, since a saved day never changes."""
        self.assertEqual(tp.wanted({}, ["AAPL"], date(2026, 12, 9)), [("AAPL", "2021-12-05", "2026-12-08")])

    def test_double_row_for_a_new_company_does_not_crash(self):
        said = []
        store = {}
        get = FakeGet([FakeResponse(200, [row("2026-12-08", 11.0), row("2026-12-08", 12.0)])])
        tp.refresh(store, ["AAPL"], key="k", get=get, sleep=lambda s: None, today=self.TODAY, say=said.append)
        self.assertEqual(store["closes"]["AAPL"]["2026-12-08"]["c"], 11.0)
        self.assertTrue(any("differs" in s for s in said))

    def test_volume_dividend_and_adjclose_saved(self):
        r = {**row("2026-12-04", 10.0), "volume": 1200, "divCash": 0.25, "adjClose": 9.9}
        day = dict(tp.to_days([row("2026-12-03", 10.0), r]))
        self.assertEqual((day["2026-12-04"]["v"], day["2026-12-04"]["div"], day["2026-12-04"]["ac"]), (1200.0, 0.25, 9.9))
        self.assertNotIn("div", day["2026-12-03"])   # no dividend that day: not saved

    def test_saved_day_gets_volume_only_when_the_close_agrees(self):
        store = {"closes": {"AAPL": {"2026-12-07": {"c": 99.0, "pc": 98.0, "src": "finnhub"},
                                     "2026-12-08": {"c": 100.0, "pc": 99.0, "src": "finnhub"}}}}
        rows = [{**row("2026-12-07", 99.004), "volume": 10}, {**row("2026-12-08", 101.0), "volume": 20}]
        tp.refresh(store, ["AAPL"], key="k", get=FakeGet([FakeResponse(200, rows)]), sleep=lambda s: None,
                   today=self.TODAY, say=lambda s: None)
        self.assertEqual(store["closes"]["AAPL"]["2026-12-07"]["v"], 10.0)      # same close: volume added
        self.assertNotIn("v", store["closes"]["AAPL"]["2026-12-08"])            # differs: left alone
        self.assertEqual(store["closes"]["AAPL"]["2026-12-08"]["src"], "finnhub")

    def test_benchmark_asked_like_any_ticker(self):
        get = FakeGet([FakeResponse(200, [row("2026-12-08", 600.0)])])
        tp.refresh({}, ["SPY"], key="k", get=get, sleep=lambda s: None, today=self.TODAY, say=lambda s: None)
        self.assertEqual(get.calls[0][0], "https://api.tiingo.com/tiingo/daily/SPY/prices")

    def test_five_years_kept(self):
        self.assertGreaterEqual(prices.KEEP_DAYS, 252 * 5)

    def test_scrub(self):
        self.assertEqual(tp.scrub("Token abc123 failed", "abc123"), "Token *** failed")

    def test_merge_rule_is_the_shared_one(self):
        self.assertIs(tp.merge_day, prices.merge_day)


class CoverageTest(unittest.TestCase):
    def test_missing_counts_only_spy_trading_days(self):
        spy = {d: {"c": 1.0} for d in ("2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04")}   # a holiday has no SPY day
        store = {"closes": {"SPY": spy, "AAPL": {"2026-12-01": {"c": 1.0, "v": 5}, "2026-12-04": {"c": 1.0}}},
                 "differs": {"AAPL": ["2026-12-04"]}}
        rows = {r["ticker"]: r for r in prices.coverage(store, ["AAPL", "MSFT"])}
        self.assertEqual((rows["AAPL"]["days"], rows["AAPL"]["missing"], rows["AAPL"]["volume"], rows["AAPL"]["differs"]), (2, 2, 1, 1))
        self.assertEqual(rows["MSFT"]["days"], 0)
        self.assertIsNone(rows["MSFT"]["missing"])
        self.assertIn("SPY", rows)   # the benchmark gets a row too

    def test_without_spy_missing_is_unknown(self):
        rows = prices.coverage({"closes": {"AAPL": {"2026-12-01": {"c": 1.0}}}}, ["AAPL"])
        self.assertIsNone(rows[0]["missing"])


if __name__ == "__main__":
    unittest.main()
