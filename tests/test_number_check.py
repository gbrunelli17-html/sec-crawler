"""
Matching a number printed in a filing against the number the company tagged in XBRL (sources/sec_documents.py).
The document's stated scale decides what "the same" means; only rounding that scale explains is allowed; a loss is
not a profit. Made-up lines only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sources import sec_documents as sd

M, K, B = 1e6, 1e3, 1e9


class CheckNumberTests(unittest.TestCase):
    def test_exact_in_millions(self):
        self.assertEqual(sd.check_number("11,630", 11_630_000_000, "USD", M)[0], "match")

    def test_rounding_the_scale_explains(self):
        # 11,630 (in millions) stands for anything from 11,629.5M to 11,630.5M
        self.assertEqual(sd.check_number("11,630", 11_630_400_000, "USD", M)[0], "match")
        self.assertEqual(sd.check_number("11,630", 11_629_500_001, "USD", M)[0], "match")

    def test_a_near_miss_is_not_a_match_any_more(self):
        # within the old 0.5% allowance, but not something rounding to millions explains
        self.assertEqual(sd.check_number("11,600", 11_630_000_000, "USD", M)[0], "no")

    def test_decimals_shown_set_the_rounding(self):
        self.assertEqual(sd.check_number("65.3", 65_300_000_000, "USD", B)[0], "match")
        self.assertEqual(sd.check_number("65.3", 65_340_000_000, "USD", B)[0], "match")
        self.assertEqual(sd.check_number("65.3", 65_400_000_000, "USD", B)[0], "no")

    def test_wrong_scale_does_not_match(self):
        self.assertEqual(sd.check_number("11,630", 11_630_000_000, "USD", K)[0], "no")

    def test_loss_is_not_a_profit(self):
        # the document shows a profit of 432, the company tagged a loss of 432M
        status, why = sd.check_number("432", -432_000_000, "USD", M)
        self.assertEqual(status, "double-check")
        self.assertIn("loss", why)
        self.assertEqual(sd.check_number("(432)", -432_000_000, "USD", M)[0], "match")
        self.assertEqual(sd.check_number("$(432)", -432_000_000, "USD", M)[0], "match")
        # a row labelled "loss" shows the loss as a plain number; that is a loss, not a profit
        self.assertEqual(sd.check_number("432", -432_000_000, "USD", M, line="Net loss 432 300")[0], "match")
        # "Net income (loss)" names both, so the label says nothing about the sign
        self.assertEqual(sd.check_number("3,320", 3_320_000_000, "USD", M, line="Net income (loss) 3,320 4,063")[0], "match")
        # and a reported profit printed in brackets is not a match either
        self.assertEqual(sd.check_number("(432)", 432_000_000, "USD", M)[0], "double-check")

    def test_unknown_scale_says_double_check(self):
        status, why = sd.check_number("11,630", 11_630_000_000, "USD", None)
        self.assertEqual(status, "double-check")
        self.assertIn("scale", why)
        self.assertEqual(sd.check_number("11,999", 11_630_000_000, "USD", None)[0], "no")

    def test_per_share_numbers_have_no_scale(self):
        self.assertEqual(sd.check_number("$2.47", 2.47, "USD/shares", M)[0], "match")
        self.assertEqual(sd.check_number("$2.47", 2.474, "USD/shares", None)[0], "match")
        self.assertEqual(sd.check_number("$2.47", 2.49, "USD/shares", M)[0], "no")
        self.assertEqual(sd.check_number("(0.12)", -0.12, "USD/shares", None)[0], "match")

    def test_unreadable_or_missing(self):
        self.assertEqual(sd.check_number("n/a", 5, "USD", M)[0], "no")
        self.assertEqual(sd.check_number("5", None, "USD", M)[0], "no")


class StatedScaleTests(unittest.TestCase):
    def lines(self, *texts):
        return [(t, 1) for t in texts]

    def test_heading_above_the_table(self):
        lines = self.lines("CONDENSED STATEMENTS", "(In millions, except per share amounts)", "Revenues", "Total revenues 11,630 10,259")
        self.assertEqual(sd.stated_scale(lines, 3, "11,630"), M)

    def test_thousands_and_billions(self):
        self.assertEqual(sd.stated_scale(self.lines("(in thousands)", "Net income 5,000"), 1, "5,000"), K)
        self.assertEqual(sd.stated_scale(self.lines("($ in billions)", "Cash 5.1"), 1, "5.1"), B)

    def test_word_right_after_the_number_wins(self):
        lines = self.lines("(In millions)", "Remaining performance obligation was $65.3 billion")
        self.assertEqual(sd.stated_scale(lines, 1, "$65.3"), B)

    def test_nearest_heading_wins(self):
        lines = self.lines("(in thousands)", "Other table 1", "(in millions)", "Revenue 100")
        self.assertEqual(sd.stated_scale(lines, 3, "100"), M)

    def test_heading_shapes_seen_in_real_filings(self):
        for heading in ("(Millions of dollars, except per-share amounts)", "Millions of Dollars",
                        "(MILLIONS, EXCEPT PER SHARE DATA) September 27,", "(Tabular dollars in millions, except per share)",
                        "($ in millions)"):
            self.assertEqual(sd.stated_scale(self.lines(heading, "Revenue 100"), 1, "100"), M, heading)

    def test_units_that_are_not_money_scales(self):
        lines = self.lines("million barrels of oil equivalent", "Revenue 100")
        self.assertIsNone(sd.stated_scale(lines, 1, "100"))

    def test_one_scale_for_the_whole_document_is_used_when_the_heading_is_far_away(self):
        lines = self.lines("(in millions)", *["Some text"] * (sd.SCALE_LOOKBACK + 5), "Revenue 100")
        self.assertEqual(sd.stated_scale(lines, len(lines) - 1, "100"), M)

    def test_two_different_scales_far_away_stay_unknown(self):
        lines = self.lines("(in millions)", "(in thousands)", *["Some text"] * (sd.SCALE_LOOKBACK + 5), "Revenue 100")
        self.assertIsNone(sd.stated_scale(lines, len(lines) - 1, "100"))

    def test_nothing_stated(self):
        self.assertIsNone(sd.stated_scale(self.lines("Revenue 100"), 0, "100"))


class FindHitsTests(unittest.TestCase):
    def test_hit_records_the_check_and_its_reason(self):
        lines = [("(In millions)", 1), ("Total revenue 11,630 10,259", 1), ("Net income 432 300", 1)]
        wanted = [("Revenue", ["total revenue"], 11_630_000_000, "USD"), ("Net income", ["net income"], -432_000_000, "USD")]
        out = sd.find_hits(lines, 1, wanted, "10-Q")
        rev = next(h for h in out["hits"] if h["word"] == "Revenue")
        ni = next(h for h in out["hits"] if h["word"] == "Net income")
        self.assertTrue(rev["verified"])
        self.assertEqual(rev["check"], "match")
        self.assertFalse(ni["verified"])
        self.assertEqual(ni["check"], "double-check")
        self.assertTrue(ni["check_note"])


class EvidenceLinesTests(unittest.TestCase):
    def test_inventory_line_is_found_and_checked(self):
        from unittest import mock
        html = ("<html><body><p>(In millions)</p><p>Total net sales 102,466 94,930</p>"
                "<p>Inventories 5,718 7,286</p></body></html>")

        class Reply:
            text = html
        f = {"form": "10-Q", "link": "https://www.sec.gov/r.htm",
             "numbers": [{"label": "Revenue", "now": 102_466_000_000, "unit": "USD"}],
             "evidence_numbers": [{"label": "Inventory", "now": 5_718_000_000, "unit": "USD"}]}
        with mock.patch.object(sd, "get_document", return_value=Reply()):
            out = sd.read_document(f)
        inv = next(h for h in out["hits"] if h["word"] == "Inventory")
        self.assertTrue(inv["verified"])
        self.assertIn("Inventory", out["asked"])


if __name__ == "__main__":
    unittest.main()
