"""dashboard/site_data.py: the numbers the site's pages draw from (made-up data only)."""
import unittest

from dashboard import site_data


class QuartersTest(unittest.TestCase):
    def test_last_twelve_quarters_with_derived_marked(self):
        pts = [[f"2023-{m:02d}-28", m * 1e9, m == 12] for m in range(1, 13)] + [["2024-03-31", 13e9, False], ["2024-06-30", 14e9, False]]
        out = site_data.quarters({"AAA": {"history": {"series": {"Revenue": pts}, "link": "L", "filed": "2024-08-01"}},
                                  "BBB": {"history": {}}})
        self.assertEqual(list(out), ["AAA"])                     # no history: left out, never made up
        rev = out["AAA"]["s"]["Revenue"]
        self.assertEqual(len(rev), 12)                           # the newest twelve
        self.assertEqual(rev[-1], ["2024-06-30", 14e9, 0])
        self.assertIn(["2023-12-28", 12e9, 1], rev)              # year minus nine months is marked


class PlacementTest(unittest.TestCase):
    def test_no_frames_means_no_placement(self):
        self.assertIsNone(site_data.placement({}, {"AAA": {"cik": "1"}}))


class EventsTest(unittest.TestCase):
    def test_filings_and_open_market_trades_since_a_date(self):
        filings = [
            {"ticker": "AAA", "form": "10-Q", "date": "2026-05-01"},
            {"ticker": "AAA", "form": "8-K/A", "date": "2026-06-01"},
            {"ticker": "AAA", "form": "144", "date": "2026-06-02"},                     # notices aren't marked
            {"ticker": "AAA", "form": "10-K", "date": "2024-01-01"},                    # before the window
            {"ticker": "AAA", "form": "4", "date": "2026-07-03", "insider": {"txs": [
                {"code": "S", "date": "2026-07-01"}, {"code": "S", "date": "2026-07-01"},  # one mark per day and kind
                {"code": "P", "date": "2026-07-02"}, {"code": "A", "date": "2026-07-02"}]}},  # grants aren't trades
        ]
        self.assertEqual(site_data.events(filings, "2025-12-01"),
                         {"AAA": [["2026-05-01", "filing", "10-Q"], ["2026-06-01", "filing", "8-K/A"],
                                  ["2026-07-01", "sell", "2 sales"], ["2026-07-02", "buy", "1 buy"]]})


if __name__ == "__main__":
    unittest.main()
