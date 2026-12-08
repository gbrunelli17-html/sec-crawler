"""
Tests for the newer charts in dashboard/view.py: the insider-trade calendar, the sector margin panels,
and the two company-panel blocks (5%+ owners, place among all large companies). Made-up data only.
"""

import html
import re
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dashboard import view
from tests.test_findings import form4
from tests.test_ownership import sched

TODAY = date(2026, 12, 7)   # a Monday
SECTOR_OF = {"ACME": "Tech", "BOLT": "Tech", "CORE": "Energy"}
ORDER = ["Tech", "Energy"]
BUY, SALE, HL = "#2bb3a3", "#f0703c", "#f0b45a"


def tooltips(svg):
    """The hover text of every mark, which says what each one shows."""
    return [html.unescape(t) for t in re.findall(r'data-tip="([^"]*)"', svg)]


class CalendarTests(unittest.TestCase):
    def chart(self, filings):
        return view.overview_calendar(filings, SECTOR_OF, ORDER, today=TODAY)

    def test_no_trades_means_no_chart(self):
        self.assertEqual(self.chart([]), ("", ""))

    def test_a_week_of_more_selling_is_orange(self):
        svg, table = self.chart([form4("ACME", "a", "Jo Bloggs", [("2026-12-01", "S", 1000, 50.0)]),
                                 form4("BOLT", "b", "Al Smith", [("2026-12-02", "P", 100, 10.0)])])
        tip = next(t for t in tooltips(svg) if "Tech, week of" in t)
        self.assertIn("bought $1,000", tip)
        self.assertIn("sold $50,000", tip)
        self.assertIn("ACME, BOLT", tip)
        self.assertIn(f'fill="{SALE}"', svg)
        self.assertNotIn(f'fill="{BUY}" opacity', svg.split("more sold")[0])   # no buy-colored week
        self.assertIn("<td>Tech</td>", table)

    def test_sectors_without_trades_get_no_row(self):
        svg, _ = self.chart([form4("ACME", "a", "Jo Bloggs", [("2026-12-01", "P", 10, 5.0)])])
        self.assertIn('data-s="Tech"', svg)
        self.assertNotIn('data-s="Energy"', svg)

    def test_trades_older_than_a_year_are_left_out(self):
        self.assertEqual(self.chart([form4("ACME", "a", "Jo Bloggs", [("2025-11-01", "S", 10, 5.0)])]), ("", ""))

    def test_grants_and_other_codes_are_not_trades(self):
        self.assertEqual(self.chart([form4("ACME", "a", "Jo Bloggs", [("2026-12-01", "A", 10, 0.0)])]), ("", ""))


def placed(op_margin, pct, period="CY2026Q3", **others):
    measures = {"op_margin": {"value": op_margin, "pct": pct, "of": 700}}
    measures.update({k: {"value": v, "pct": 50.0, "of": 700} for k, v in others.items()})
    return {"period": period, "revenue": 2e9, "measures": measures}


class MarginPanelTests(unittest.TestCase):
    MARKET = {"ACME": placed(62.0, 99.5), "BOLT": placed(20.0, 60.0), "CORE": placed(8.0, 30.0)}
    MEDIANS = {"CY2026Q3|op_margin": 12.5}

    def test_one_panel_per_sector_and_the_median_in_tooltips(self):
        html, table = view.overview_margins(self.MARKET, self.MEDIANS, [], SECTOR_OF, ORDER)
        self.assertEqual(html.count('class="smpanel"'), 2)
        self.assertTrue(any("all large companies' middle: 12.5%" in t for t in tooltips(html)))
        self.assertIn("<td>62.0%</td>", table)

    def test_only_top_or_bottom_two_percent_is_amber(self):
        html, _ = view.overview_margins(self.MARKET, self.MEDIANS, [], SECTOR_OF, ORDER)
        self.assertEqual(html.count(f'fill="{HL}"'), 1)   # ACME, at the 99.5th percentile

    def test_amber_ignores_findings_on_other_measures(self):
        # a growth finding mustn't color the operating-margin bar
        found = [{"rule": "market_extreme", "ticker": "BOLT"}]
        html, _ = view.overview_margins(self.MARKET, self.MEDIANS, found, SECTOR_OF, ORDER)
        self.assertEqual(html.count(f'fill="{HL}"'), 1)

    def test_nothing_placed_means_no_chart(self):
        self.assertEqual(view.overview_margins({}, {}, [], SECTOR_OF, ORDER), ("", ""))


class OwnersBlockTests(unittest.TestCase):
    def test_latest_stake_with_the_one_before(self):
        filings = [sched("a", "ACME", "13G", "2026-02-01", "Big Fund LLC", 6.0),
                   sched("b", "ACME", "13G", "2026-11-01", "Big Fund LLC", 7.5)]
        html = view.owners_block("ACME", filings)
        tip = next(t for t in tooltips(html) if "Big Fund" in t)
        self.assertIn("7.5% as of", tip)
        self.assertIn("6% in the filing before", tip)
        self.assertIn(f'fill="{BUY}"', html)   # went up

    def test_a_lower_stake_is_orange(self):
        filings = [sched("a", "ACME", "13G", "2026-02-01", "Big Fund LLC", 9.0),
                   sched("b", "ACME", "13G", "2026-11-01", "Big Fund LLC", 5.5)]
        self.assertIn(f'fill="{SALE}"', view.owners_block("ACME", filings))

    def test_no_filings_says_so(self):
        self.assertIn("No 13G or 13D filings", view.owners_block("ACME", []))

    def test_other_companies_filings_are_ignored(self):
        self.assertIn("No 13G or 13D filings", view.owners_block("ACME", [sched("a", "BOLT", "13G", "2026-02-01", "X", 6.0)]))


class MarketBlockTests(unittest.TestCase):
    def test_each_measure_placed_with_its_value(self):
        html = view.market_block("ACME", {"ACME": placed(62.0, 99.5, growth=12.0)}, {})
        tips = tooltips(html)
        self.assertIn("ACME operating margin: 62.0%, above 99.5% of 700 large companies", tips)
        self.assertIn("+12.0%", html)        # growth gets a sign
        self.assertIn("July-September 2026", html)

    def test_near_the_ends_it_never_says_100_percent(self):
        self.assertEqual([view.share_words(p) for p in (99.5, 99.94, 100, 50.4, 0.3, 0)], ["99.5%", "99.9%", "100%", "50%", "0.3%", "0%"])

    def test_not_placed_says_why(self):
        self.assertIn("Not placed", view.market_block("BANK", {}, {}))


if __name__ == "__main__":
    unittest.main()
