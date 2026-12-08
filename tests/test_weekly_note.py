"""Tests for the weekly note's "from the findings log" part (notes.week_from_log). Made-up rows only."""
import unittest

import notes
from findings import log as flog


def f(fid, day, ticker, strength, why):
    return {"type": "finding", "id": fid, "first_seen": day, "ticker": ticker, "strength": strength,
            "why_logged": why, "rule": "made_up"}


ROWS = [
    {"type": "check", "date": "2026-01-01"},
    f("a", "2026-01-01", "AAA", "medium", flog.NEW),               # last week
    {"type": "check", "date": "2026-01-05"},                       # Monday
    f("b", "2026-01-05", "AAA", "high", flog.NEW),
    f("c", "2026-01-05", "BBB", "low", flog.NEW),
    f("d", "2026-01-05", "AAA", "low", flog.NEW),
    f("a", "2026-01-06", "AAA", "high", flog.STRENGTH_CHANGED),    # medium last week -> high now
    f("e", "2026-01-06", "BBB", "medium", flog.RULE_CHANGED),
    f("z", "2026-01-06", "ZZZ", "high", flog.NEW),                 # not watched any more
]
WATCHED = {"AAA", "BBB"}


class WeeklyNoteTests(unittest.TestCase):
    def test_this_weeks_counts_companies_and_changes(self):
        text = "\n".join(notes.week_from_log(ROWS, "2026-01-05", WATCHED))
        self.assertIn("First seen this week: 3**", text)
        self.assertIn("(1 high, 0 medium, 2 low)", text)
        self.assertIn("1 more only because a rule was changed", text)
        self.assertIn("[[AAA]] (2), [[BBB]] (1)", text)
        self.assertIn("medium → high (2026-01-06)", text)
        self.assertNotIn("ZZZ", text)

    def test_no_check_this_week(self):
        self.assertIn("No checks logged this week yet", notes.week_from_log(ROWS, "2026-02-02", WATCHED)[0])


if __name__ == "__main__":
    unittest.main()
