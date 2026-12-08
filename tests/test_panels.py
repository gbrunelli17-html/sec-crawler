"""
Tests for the insider tape, the findings heatmap and the data coverage table (dashboard/tape.py, heatmap.py,
coverage.py). Made-up filings and findings only.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dashboard import coverage, heatmap, tape


def form4(ticker, day, txs, owner="Pat Example", other=False):
    return {"form": "4", "ticker": ticker, "date": day, "link": f"https://example.test/{ticker}/{day}",
            "insider": {"owner": owner, "role": "Director", "txs": txs, "other_issuer": other, "plan_10b5_1": True}}


def tx(code, shares, price, day="2026-12-01", after=None):
    return {"code": code, "shares": shares, "price": price, "value": shares * price, "date": day,
            "direct": "D", "owned_after": after}


class TapeTests(unittest.TestCase):
    def test_one_row_per_filing_and_side_newest_first(self):
        filings = [form4("AAA", "2026-12-03", [tx("S", 100, 10, "2026-12-01", after=900), tx("S", 100, 12, "2026-12-02", after=800)]),
                   form4("BBB", "2026-12-05", [tx("P", 50, 20, "2026-12-04", after=50)]),
                   form4("CCC", "2026-12-05", [tx("A", 999, 1)]),                  # a grant: not an open-market trade
                   form4("BRK", "2026-12-05", [tx("S", 5, 5)], other=True)]       # a stake in another company
        rows = tape.tape_rows(filings, {"AAA": "Tech", "BBB": "Banks", "CCC": "Tech", "BRK": "Finance"})
        self.assertEqual([(r["ticker"], r["side"]) for r in rows], [("BBB", "Buy"), ("AAA", "Sale")])
        sale = rows[1]
        self.assertEqual((sale["shares"], sale["value"], sale["traded"]), (200, 2200, "2026-12-02"))
        self.assertAlmostEqual(sale["price"], 11.0)
        self.assertAlmostEqual(sale["stake"], 200 / 1000 * 100)   # sold 200 of the 1,000 held before
        self.assertAlmostEqual(rows[0]["stake"], 100.0)           # bought 50, now holds 50

    def test_bars_say_they_are_on_a_log_scale(self):
        html = tape.insider_tape([form4("AAA", "2026-12-03", [tx("S", 10, 5)])], {"AAA": "Tech"})
        self.assertIn("log scale", html)
        self.assertIn("not every trade", html)
        self.assertIn("No insider buys", tape.insider_tape([], {"AAA": "Tech"}))


class HeatmapTests(unittest.TestCase):
    def finding(self, t, day, strength, rule="large_sale"):
        return {"ticker": t, "date": day, "strength": strength, "rule": rule}

    def test_the_strongest_finding_sets_the_cell(self):
        found = [self.finding("AAA", "2026-12-01", "low"), self.finding("AAA", "2026-12-02", "high"),
                 self.finding("BBB", "2026-11-03", "medium"),
                 self.finding("AAA", "2026-12-02", "high", rule="convergence"),   # sums up the others: not counted again
                 self.finding("CCC", "2025-01-01", "high")]                       # older than 12 weeks
        svg, table = heatmap.findings_heatmap(found, {"AAA": "Tech", "BBB": "Banks", "CCC": "Tech"}, today=date(2026, 12, 7))
        self.assertIn(heatmap.HEAT_COLORS["high"], svg)
        self.assertIn("AAA, week of Nov 30: 2 findings, strongest high", svg)
        self.assertNotIn("CCC", svg)
        self.assertIn("<td>BBB</td><td>Nov 2</td><td>1</td><td>medium</td>", table)

    def test_nothing_recent_means_no_card(self):
        self.assertEqual(heatmap.findings_heatmap([], {"AAA": "Tech"}), ("", ""))


class CoverageTests(unittest.TestCase):
    FILINGS = [{"form": "4", "date": "2026-11-01"}, {"form": "4", "date": "2026-12-01"}, {"form": "10-Q", "date": "2026-10-30"}]
    COMPANIES = {"AAA": {"history": {"series": {"Revenue": [["2015-03-31", 1], ["2026-09-30", 2]]}}}}
    OUTSIDE = {"news": {"AAA": {"status": "ok", "daily": {"2026-12-05": 3}}},
               "shorts": {"days": {"2026-12-04": {}}}, "short_interest": {"dates": {"2026-11-13": {}}}, "frames": {}}

    def test_counts_and_spans(self):
        rows = {r["name"]: r for r in coverage.coverage_rows(self.FILINGS, self.COMPANIES, self.OUTSIDE, False, {"4": 15, "144": 10, "13": 12})}
        self.assertEqual(rows["Insider trades"]["n"], "2 filings")
        self.assertEqual(rows["Insider trades"]["span"], ("2026-11-01", "2026-12-01"))
        self.assertIn("not every trade", rows["Insider trades"]["note"])
        self.assertEqual(rows["News counts"]["n"], "1 of 1 companies")
        self.assertEqual(rows["Economy numbers"]["n"], "never saved")

    def test_public_copy_has_no_finra_or_fred_rows(self):
        names = [r["name"] for r in coverage.coverage_rows(self.FILINGS, self.COMPANIES, self.OUTSIDE, True, {"4": 15, "144": 10, "13": 12})]
        self.assertNotIn("Short volume", names)
        self.assertNotIn("Short interest", names)
        self.assertNotIn("Economy numbers", names)

    def test_an_old_start_is_marked_not_squashed(self):
        html = coverage.coverage(self.FILINGS, self.COMPANIES, self.OUTSIDE, today=date(2026, 12, 7))
        self.assertIn("◂ from 2015", html)


if __name__ == "__main__":
    unittest.main()
