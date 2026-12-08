"""
Tests for 5%+ owners (Schedule 13G / 13D). Made-up owners and filings only.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules as fd

TODAY = date(2026, 11, 30)


def sched(acc, ticker, form, filed, owner, pct, amend=True, event=None):
    return {"form": form, "ticker": ticker, "accession": acc, "date": filed, "link": f"https://example.test/{acc}",
            "stake": {"owners": [{"name": owner, "shares": 1_000_000, "pct": pct}], "class": "Common Stock",
                      "event_date": event or filed, "amend": amend}}


class OwnershipTests(unittest.TestCase):
    def rules(self, filings):
        return {(f["rule"], f["strength"]) for f in fd.ownership_findings(filings, {}, TODAY)}

    def test_first_13d_is_high(self):
        self.assertEqual(self.rules([sched("a", "ACME", "13D", "2026-11-01", "Big Fund", 6.2, amend=False)]),
                         {("activist_stake", "high")})

    def test_stake_moving_two_points_is_medium(self):
        old = sched("a", "ACME", "13G", "2026-02-01", "Index Co", 6.0)
        new = sched("b", "ACME", "13G", "2026-11-01", "Index Co", 8.5)
        (f,) = fd.ownership_findings([old, new], {}, TODAY)
        self.assertEqual((f["rule"], f["strength"]), ("stake_change", "medium"))
        self.assertIn("went from 6% to 8.5%", f["text"])

    def test_small_move_is_not_a_finding(self):
        old = sched("a", "ACME", "13G", "2026-02-01", "Index Co", 6.0)
        new = sched("b", "ACME", "13G", "2026-11-01", "Index Co", 6.4)
        self.assertEqual(self.rules([old, new]), set())

    def test_going_under_5_percent_is_low(self):
        old = sched("a", "ACME", "13G", "2026-02-01", "Index Co", 5.3)
        new = sched("b", "ACME", "13G", "2026-11-01", "Index Co", 4.6)
        self.assertEqual(self.rules([old, new]), {("stake_change", "low")})

    def test_same_owner_at_many_companies_is_set_aside(self):
        # one owner "exits" every watched company the same week: a reorganization on their side
        fs = [sched(f"x{i}", f"T{i}", "13G", "2026-11-0" + str(1 + i % 5), "Big Index Group", 0.0) for i in range(12)]
        events, wide = fd.ownership_events(fs, TODAY)
        self.assertEqual(events, [])
        self.assertEqual(wide, [("bigindexgroup", "exit")])

    def test_old_filings_are_not_findings(self):
        self.assertEqual(self.rules([sched("a", "ACME", "13D", "2026-03-01", "Big Fund", 6.2, amend=False)]), set())

    def test_a_banks_stake_in_another_company_is_ignored(self):
        f = sched("a", "BANK", "13D", "2026-11-01", "Bank", 9.0, amend=False)
        f["stake"] = {"other_issuer": "SOME FUND"}
        self.assertEqual(self.rules([f]), set())


if __name__ == "__main__":
    unittest.main()
