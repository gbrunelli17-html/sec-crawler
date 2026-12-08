"""
research/rule_test.py: numbers as first filed (no restatements leaking back), the flag, and the outcome.
Made-up facts; no internet.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import rule_test as rt   # noqa: E402


def f(start, end, val, filed, form="10-Q"):
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form}


def facts(inv_now=150.0, restated_revenue=None):
    rev = [f("2023-04-01", "2023-06-30", 100.0, "2023-08-01"), f("2024-04-01", "2024-06-30", 100.0, "2024-08-01"),
           f("2025-04-01", "2025-06-30", 100.0, "2025-08-01")]
    if restated_revenue:   # filed a year later: must not replace the first-filed number
        rev.append(f("2024-04-01", "2024-06-30", restated_revenue, "2025-08-01"))
    gp = [f("2024-04-01", "2024-06-30", 40.0, "2024-08-01"), f("2025-04-01", "2025-06-30", 35.0, "2025-08-01")]
    inv = [f(None, "2023-06-30", 100.0, "2023-08-01"), f(None, "2024-06-30", inv_now, "2024-08-01")]
    for x in inv:
        x.pop("start")
    return {"facts": {"us-gaap": {"Revenues": {"units": {"USD": rev}}, "GrossProfit": {"units": {"USD": gp}},
                                   "InventoryNet": {"units": {"USD": inv}}}}}


class RuleTestTests(unittest.TestCase):
    def test_first_filed_wins(self):
        got = rt.first_filed([f("a", "b", 1, "2025-01-01"), f("a", "b", 2, "2024-01-01"), f("a", "b", 3, "2026-01-01")])
        self.assertEqual(got[("a", "b")], (2, "2024-01-01"))

    def test_flag_and_outcome(self):
        rows = rt.company_rows("AAA", "Tech", facts())
        self.assertEqual(len(rows), 1)   # only 2024-06-30 has a year before and a year after
        r = rows[0]
        self.assertEqual((r["end"], r["inventory_growth"], r["revenue_growth"]), ("2024-06-30", 50.0, 0.0))
        self.assertTrue(r["flagged"])
        self.assertEqual((r["margin_now"], r["margin_next"]), (40.0, 35.0))
        self.assertTrue(r["margin_fell"])

    def test_below_the_threshold_is_not_flagged(self):
        self.assertFalse(rt.company_rows("AAA", "Tech", facts(inv_now=105.0))[0]["flagged"])

    def test_a_later_restatement_does_not_change_the_quarter(self):
        rows = rt.company_rows("AAA", "Tech", facts(restated_revenue=80.0))
        self.assertEqual(rows[0]["margin_now"], 40.0)   # 40 / 100 as first filed, not 40 / 80

    def test_summary_counts(self):
        rows = [{"ticker": t, "sector": "S", "year": 2015, "flagged": fl, "margin_fell": fell}
                for t, fl, fell in (("A", True, True), ("A", False, False), ("B", True, False), ("B", False, False))]
        s = rt.summarize(rows)
        self.assertEqual((s["flagged"], s["unflagged"], s["rate_flagged"], s["rate_unflagged"]), (2, 2, 0.5, 0.0))
        self.assertEqual(s["within_sector_year"], 0.5)


if __name__ == "__main__":
    unittest.main()
