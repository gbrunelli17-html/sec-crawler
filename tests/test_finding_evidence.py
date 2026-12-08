"""
Each finding says how it was worked out (calc) and which lines of the filing it rests on (evidence), so the spider
can show them at the end of its reading. Made-up companies and numbers only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import accounting as fa
from tests.test_accounting import history, run

FLAT = [100] * 9


class FindingEvidenceTests(unittest.TestCase):
    def test_inventory_finding_points_at_inventory_and_revenue(self):
        found, _ = run(history(Revenue=FLAT, Inventory=[100, 100, 100, 100, 100, 120, 140, 160, 200]))
        f = next(x for x in found if x["rule"] == "inventory_vs_revenue")
        self.assertEqual(f["evidence"], ["Inventory", "Revenue"])
        self.assertTrue(any("Gap:" in c for c in f["calc"]))
        self.assertTrue(any("earlier filings" in c for c in f["calc"]))   # where the year-earlier numbers come from

    def test_share_count_calculation_is_written_out(self):
        found, _ = run(history(**{"Diluted shares": [100e6] * 5 + [105e6, 108e6, 110e6, 112e6]}))
        f = next(x for x in found if x["rule"] == "share_count")
        self.assertEqual(f["evidence"], ["Diluted shares"])
        self.assertIn("÷", f["calc"][0])

    def test_derived_fourth_quarter_is_mentioned(self):
        h = history(Revenue=FLAT, Inventory=[100, 100, 100, 100, 100, 120, 140, 160, 200])
        h["series"]["Revenue"][-1][2] = True   # the latest quarter worked out by subtraction
        found, _ = run(h)
        f = next(x for x in found if x["rule"] == "inventory_vs_revenue")
        self.assertTrue(any("4th quarter" in c for c in f["calc"]))


if __name__ == "__main__":
    unittest.main()
