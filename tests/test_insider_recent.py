"""
Old insider trades stay useful as history to compare with, but only recent ones become findings, so years of bulk
history can't flood the page with old news. Made-up trades only.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules as fd
from tests.test_findings import SECTORS, form4

TODAY = date(2026, 12, 1)


class InsiderRecentTests(unittest.TestCase):
    def test_old_cluster_is_not_a_finding(self):
        fs = [form4("AAA", "a1", "Ann", [("2024-03-01", "P", 1000, 50)]), form4("AAA", "a2", "Bob", [("2024-03-05", "P", 1000, 50)])]
        self.assertEqual(fd.insider_clusters(fs, SECTORS, today=TODAY), [])

    def test_recent_cluster_still_is(self):
        fs = [form4("AAA", "a1", "Ann", [("2026-11-01", "P", 1000, 50)]), form4("AAA", "a2", "Bob", [("2026-11-05", "P", 1000, 50)])]
        self.assertEqual(len(fd.insider_clusters(fs, SECTORS, today=TODAY)), 1)

    def test_old_large_sale_is_history_not_a_finding(self):
        normal = [form4("BBB", f"n{i}", "Ann", [(f"2024-0{i}-10", "S", 1000, 100)]) for i in range(1, 6)]
        big_old = form4("BBB", "big", "Bob", [("2024-08-01", "S", 1000 * fd.SALE_HIGH_X, 100)])
        self.assertEqual(fd.large_sales(normal + [big_old], SECTORS, today=TODAY), [])
        # the old sales still count as the comparison for a recent one
        big_new = form4("BBB", "big2", "Bob", [("2026-11-20", "S", 1000 * fd.SALE_HIGH_X, 100)])
        out = fd.large_sales(normal + [big_new], SECTORS, today=TODAY)
        self.assertEqual([f["docs"] for f in out], [["big2"]])

    def test_old_first_buy_is_not_a_finding(self):
        fs = [form4("CCC", f"g{i}", "Cat", [(f"2024-0{i}-01", "A", 100, 0)]) for i in range(1, 4)]
        fs.append(form4("CCC", "buy", "Cat", [("2024-06-01", "P", 1000, 50)]))
        self.assertEqual(fd.first_buys(fs, SECTORS, today=TODAY), [])


if __name__ == "__main__":
    unittest.main()
