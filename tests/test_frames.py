"""
Tests for placing companies among all large companies (sources/frames.py). Made-up frames only.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules as fd
from sources import frames

REV = "RevenueFromContractWithCustomerExcludingAssessedTax"


def cache_with(n=200, star_margin=50.0):
    """n large companies with operating margins 0..19.9%, plus company 999 with star_margin."""
    rev_now = {str(i): 2e9 for i in range(n)} | {"999": 2e9, "5": 5e8}   # company 5 is too small to count
    rev_before = {k: 1.8e9 for k in rev_now}
    op = {str(i): 2e9 * (i % 200) / 1000 for i in range(n)} | {"999": 2e9 * star_margin / 100}
    return {"fetched": "2026-12-07", "quarters": ["CY2026Q3"],
            "frames": {f"{REV}|CY2026Q3": rev_now, f"{REV}|CY2025Q3": rev_before, f"OperatingIncomeLoss|CY2026Q3": op}}


class FramesTests(unittest.TestCase):
    def test_recent_quarters_skip_ones_too_new_to_be_filed(self):
        self.assertEqual(frames.recent_quarters(date(2026, 12, 7)), [(2026, 3), (2026, 2)])
        self.assertEqual(frames.recent_quarters(date(2026, 11, 1)), [(2026, 2), (2026, 1)])   # Q3 ended 32 days ago

    def test_small_companies_are_left_out(self):
        self.assertNotIn("5", frames.measures(cache_with(), "CY2026Q3"))

    def test_growth_uses_the_same_tag_both_years(self):
        self.assertAlmostEqual(frames.measures(cache_with(), "CY2026Q3")["999"]["growth"], 11.11, places=1)

    def test_top_company_is_placed_at_the_top(self):
        place, _ = frames.placement(cache_with(), {"STAR": "0000000999"})
        self.assertGreater(place["STAR"]["measures"]["op_margin"]["pct"], 99)

    def test_extreme_margin_is_a_finding_and_ordinary_is_not(self):
        found = frames.market_findings(cache_with(), {"STAR": "999", "MID": "100"}, {}, fd.make)
        self.assertEqual({(f["ticker"], f["strength"]) for f in found}, {("STAR", "medium")})
        self.assertIn("the highest of the 200", found[0]["text"])

    def test_bank_revenue_is_used_only_when_the_usual_tags_are_missing(self):
        cache = cache_with()
        cache["frames"]["RevenuesNetOfInterestExpense|CY2026Q3"] = {"777": 4e9, "999": 9e9}
        cache["frames"]["RevenuesNetOfInterestExpense|CY2025Q3"] = {"777": 3.2e9}
        cache["frames"]["NetIncomeLoss|CY2026Q3"] = {"777": 1e9}
        place, _ = frames.placement(cache, {"BANK": "777", "STAR": "999"})
        self.assertAlmostEqual(place["BANK"]["measures"]["growth"]["value"], 25.0)
        self.assertEqual(place["BANK"]["revenue"], 4e9)
        self.assertNotIn("op_margin", place["BANK"]["measures"])   # no operating income tagged
        self.assertEqual(place["STAR"]["revenue"], 2e9)            # its usual revenue tag still wins

    def test_reason_for_not_being_placed(self):
        self.assertIn("under the $1B", frames.why_not_placed(cache_with(), "5"))
        self.assertIn("no quarterly revenue", frames.why_not_placed(cache_with(), "123456"))

    def test_company_missing_from_the_frames_is_not_placed(self):
        place, _ = frames.placement(cache_with(), {"GONE": "123456"})
        self.assertEqual(place, {})


if __name__ == "__main__":
    unittest.main()
