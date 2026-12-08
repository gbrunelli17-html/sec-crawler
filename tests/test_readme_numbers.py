"""
Tests for readme_numbers.py (the README's "What it found" numbers). Made-up filings and findings only.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import readme_numbers as rn


def form4(rows_ok, rows_bad=0, missing=0):
    hits = [{"checkable": True, "verified": True}] * rows_ok + [{"checkable": True, "verified": False}] * rows_bad
    return {"form": "4", "ticker": "AAA", "doc_read": {"hits": hits + [{"checkable": False}], "missing": ["x"] * missing}}


class ReadmeNumbersTests(unittest.TestCase):
    def test_counts_come_from_the_saved_data(self):
        filings = [form4(3), form4(2), {"form": "144", "ticker": "BBB"}, {"form": "13D", "ticker": "BBB"}]
        found = [{"strength": "high", "rule": "large_sale", "ticker": "AAA"},
                 {"strength": "low", "rule": "convergence", "ticker": "AAA"},
                 {"strength": "low", "rule": "convergence", "ticker": "AAA"}]
        block = rn.numbers_block(filings, found, date(2026, 12, 7))
        self.assertIn("**December 7, 2026**, with 4 saved filings from 2 companies (including 1 Form 144s", block)
        self.assertIn("**3 findings** stood out: 1 high, 0 medium and 2 low", block)
        self.assertIn("In **1 companies**", block)
        self.assertIn("documents for 2 saved filings", block)
        self.assertIn("**5 trade rows, and every one matched**", block)

    def test_rows_that_did_not_match_are_said_plainly(self):
        self.assertEqual(rn.form4_rows([form4(4, rows_bad=1, missing=1)]), (6, 4))
        self.assertIn("other 2 are marked", rn.numbers_block([form4(4, 1, 1)], [], date(2026, 12, 7)))

    def test_only_the_marked_part_changes(self):
        text = f"top\n{rn.START}\nold numbers\n{rn.END}\nbottom, written by hand\n"
        self.assertEqual(rn.replace_block(text, "new"), f"top\n{rn.START}\nnew\n{rn.END}\nbottom, written by hand\n")
        with self.assertRaises(ValueError):
            rn.replace_block("no markers here", "new")

    def test_test_counts_are_kept_current(self):
        text = ("python3 -m unittest discover tests -v   # run the tests (229 of them, all on made-up data)\n"
                "├── tests/                     # 230 tests, all on made-up data\n")
        new = rn.replace_test_counts(text, 241)
        self.assertIn("(241 of them, all on made-up data)", new)
        self.assertIn("# 241 tests, all on made-up data", new)
        self.assertNotIn("229", new)
        self.assertNotIn("230", new)

    def test_counting_tests_finds_this_one(self):
        self.assertGreater(rn.count_tests(), 3)


if __name__ == "__main__":
    unittest.main()
