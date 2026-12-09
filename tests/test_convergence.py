"""
Tests for the convergence layer (findings/convergence.py). Made-up findings only.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules as fd
from findings import convergence as fc

SECTORS = {"AAA": "Tools"}
TODAY = date(2026, 12, 7)


def f(rule, day, strength="medium", doc=None):
    return fd.make(rule, "", "AAA", SECTORS, day, f"{rule} happened", [], "https://example.test", strength,
                   f"{strength}: test", {"type": "none"}, docs=[doc or f"{rule}-{day}"])


class Convergence(unittest.TestCase):
    def test_two_kinds_within_the_window_is_medium(self):
        out, _ = fc.convergence([f("large_sale", "2026-11-01"), f("news_spike", "2026-11-20")], SECTORS, TODAY)
        self.assertEqual((len(out), out[0]["strength"]), (1, "medium"))
        self.assertIn("2 independent kinds", out[0]["text"])

    def test_three_kinds_is_high(self):
        fs = [f("large_sale", "2026-11-01"), f("news_spike", "2026-11-10"), f("short_volume", "2026-11-20")]
        self.assertEqual(fc.convergence(fs, SECTORS, TODAY)[0][0]["strength"], "high")

    def test_same_kind_counts_once(self):
        fs = [f("large_sale", "2026-11-01"), f("insider_cluster", "2026-11-05"), f("first_buy", "2026-11-09")]
        self.assertEqual(fc.convergence(fs, SECTORS, TODAY)[0], [])

    def test_same_filing_counts_once(self):
        fs = [f("risk_factor_changes", "2026-11-04", doc="10q"), f("sector_outlier", "2026-11-04", doc="10q")]
        out, scores = fc.convergence(fs, SECTORS, TODAY)
        self.assertEqual(out, [])
        self.assertEqual(scores["AAA"]["independent"], 1)

    def test_too_far_apart_is_not_lined_up(self):
        fs = [f("large_sale", "2026-09-01"), f("news_spike", "2026-11-20")]
        self.assertEqual(fc.convergence(fs, SECTORS, TODAY)[0], [])

    def test_old_alignment_is_not_now(self):
        fs = [f("large_sale", "2026-01-01"), f("news_spike", "2026-01-10")]
        out, scores = fc.convergence(fs, SECTORS, TODAY)
        self.assertEqual(out, [])
        self.assertEqual(scores["AAA"]["independent"], 2)   # still shown in the overview table

    def test_never_says_why(self):
        out, _ = fc.convergence([f("large_sale", "2026-11-01"), f("news_spike", "2026-11-20")], SECTORS, TODAY)
        for word in ("because", "caused", "will", "expect"):
            self.assertNotIn(word, out[0]["text"].lower())

    def test_every_rule_has_a_kind(self):
        from dashboard import view as findings_view
        for rule in findings_view.RULE_TITLES:
            if rule != "convergence" and rule not in fc.LEFT_OUT:
                self.assertIn(rule, fc.KIND, rule)


if __name__ == "__main__":
    unittest.main()
