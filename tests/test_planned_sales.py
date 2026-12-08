"""
Tests for planned sales (Form 144) and matching them to the Form 4 that reports the sale. Made-up data only.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules as fd

SECTOR = {"ACME": "Tech"}


def form144(acc, filed, shares, value, approx, plan_dates=()):
    return {"form": "144", "ticker": "ACME", "accession": acc, "date": filed, "link": f"https://example.test/{acc}",
            "planned": {"seller": "DOE JANE", "relationship": "Officer", "shares": shares, "value": value,
                        "approx_date": approx, "notice_date": filed, "plan_dates": list(plan_dates), "sold_3m": []}}


def form4(acc, day, shares, price):
    return {"form": "4", "ticker": "ACME", "accession": acc, "date": day, "link": f"https://example.test/{acc}",
            "insider": {"owner": "Jane Doe", "role": "CFO", "plan_10b5_1": None,
                        "txs": [{"code": "S", "date": day, "shares": shares, "price": price, "value": shares * price,
                                 "kind": "sale", "label": "Sale", "owned_after": None, "direct": "D"}]}}


# five ordinary saved sales of about $100k each, so the median is $100k
ORDINARY = [form4(f"old{i}", f"2026-0{i + 1}-15", 1000, 100.0) for i in range(5)]


class MatchingTests(unittest.TestCase):
    def test_sale_with_same_shares_in_the_window_matches(self):
        p = form144("p1", "2026-11-20", 5000, 500_000, "2026-11-20")
        sale = form4("s1", "2026-11-21", 5000, 101.0)
        self.assertIs(fd.match_planned_sales([p, sale])["p1"], sale)

    def test_one_day_of_a_two_day_form4_matches(self):
        p = form144("p1", "2026-11-20", 5000, 500_000, "2026-11-20")
        sale = form4("s1", "2026-11-20", 5000, 101.0)
        sale["insider"]["txs"].append({**sale["insider"]["txs"][0], "date": "2026-11-22"})   # a second, separate sale
        self.assertIs(fd.match_planned_sales([p, sale])["p1"], sale)

    def test_different_share_count_does_not_match(self):
        p = form144("p1", "2026-11-20", 5000, 500_000, "2026-11-20")
        self.assertIsNone(fd.match_planned_sales([p, form4("s1", "2026-11-21", 4000, 101.0)])["p1"])

    def test_sale_long_after_the_planned_date_does_not_match(self):
        p = form144("p1", "2026-11-20", 5000, 500_000, "2026-11-20")
        self.assertIsNone(fd.match_planned_sales([p, form4("s1", "2026-12-30", 5000, 101.0)])["p1"])


class PlannedSaleFindingTests(unittest.TestCase):
    today = date(2026, 11, 25)

    def test_big_unmatched_notice_is_high(self):
        p = form144("p1", "2026-11-20", 30_000, 3_000_000, "2026-11-20")   # 30x the $100k median
        (f,) = fd.planned_sales(ORDINARY + [p], SECTOR, self.today)
        self.assertEqual(f["strength"], "high")
        self.assertIn("filed notice to sell 30,000 ACME shares", f["text"])

    def test_trading_plan_lowers_it(self):
        p = form144("p1", "2026-11-20", 30_000, 3_000_000, "2026-11-20", plan_dates=["2026-05-01"])
        (f,) = fd.planned_sales(ORDINARY + [p], SECTOR, self.today)
        self.assertEqual(f["strength"], "medium")

    def test_matched_notice_is_not_a_finding(self):
        p = form144("p1", "2026-11-20", 30_000, 3_000_000, "2026-11-20")
        self.assertEqual(fd.planned_sales(ORDINARY + [p, form4("s1", "2026-11-20", 30_000, 100.0)], SECTOR, self.today), [])

    def test_old_notice_is_not_a_finding(self):
        p = form144("p1", "2026-09-01", 30_000, 3_000_000, "2026-09-01")
        self.assertEqual(fd.planned_sales(ORDINARY + [p], SECTOR, self.today), [])

    def test_usual_size_is_not_a_finding(self):
        p = form144("p1", "2026-11-20", 1000, 100_000, "2026-11-20")   # 1x the median
        self.assertEqual(fd.planned_sales(ORDINARY + [p], SECTOR, self.today), [])

    def test_same_notice_twice_counts_once(self):
        a = form144("p1", "2026-11-20", 30_000, 3_000_000, "2026-11-20")
        b = form144("p2", "2026-11-20", 30_000, 3_000_000, "2026-11-20")
        self.assertEqual(len(fd.planned_sales(ORDINARY + [a, b], SECTOR, self.today)), 1)

    def test_too_few_sales_to_compare_needs_a_big_notice(self):
        small = form144("p1", "2026-11-20", 30_000, 3_000_000, "2026-11-20")
        big = form144("p2", "2026-11-21", 300_000, 30_000_000, "2026-11-21")
        (f,) = fd.planned_sales(ORDINARY[:2] + [small, big], SECTOR, self.today)
        self.assertEqual((f["strength"], f["docs"]), ("low", ["p2"]))

    def test_only_sales_before_the_notice_are_compared(self):
        # two ordinary sales before the notice, three after: too few earlier ones, and it isn't $10M+, so no finding
        before = ORDINARY[:2]
        after = [form4(f"late{i}", f"2026-11-2{i + 2}", 1000, 100.0) for i in range(3)]
        p = form144("p1", "2026-11-20", 30_000, 3_000_000, "2026-11-20")
        self.assertEqual(fd.planned_sales(before + after + [p], SECTOR, self.today), [])


if __name__ == "__main__":
    unittest.main()
