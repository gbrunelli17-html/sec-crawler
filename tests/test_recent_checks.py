"""Tests for Big picture's "Recent checks" panel (made-up log rows only)."""
import unittest

from dashboard import big_picture
from findings import log as flog

SECTOR_OF = {"AAA": "Big tech", "BBB": "Banks"}


def finding(day, ticker, strength, why):
    return {"type": "finding", "first_seen": day, "ticker": ticker, "strength": strength, "why_logged": why, "rule": "made_up"}


ROWS = [
    {"type": "check", "date": "2026-01-05"}, {"type": "check", "date": "2026-01-05"}, {"type": "check", "date": "2026-01-06"},
    finding("2026-01-05", "AAA", "high", flog.NEW),
    finding("2026-01-05", "BBB", "low", flog.NEW),
    finding("2026-01-05", "BBB", "medium", flog.RULE_CHANGED),       # counted apart
    finding("2026-01-06", "AAA", "high", flog.STRENGTH_CHANGED),
    finding("2026-01-06", "ZZZ", "high", flog.NEW),                  # no longer watched: left out
    finding("2026-01-04", "AAA", "low", flog.ALREADY_THERE),         # no check that day: not shown
]


class RecentChecksTests(unittest.TestCase):
    def test_counts_per_day(self):
        html = big_picture.recent_checks(ROWS, SECTOR_OF)
        day5 = html[html.index("Jan 5"):html.index("Jan 6")] if html.index("Jan 5") < html.index("Jan 6") else html[html.index("Jan 5"):]
        self.assertIn("2 checks", day5)
        self.assertIn("<td>2</td>", day5)                 # two new findings
        self.assertIn("1 from a rule change", day5)
        self.assertNotIn("ZZZ", html)                     # not watched any more
        self.assertIn("1 changed strength", html)

    def test_newest_day_first_and_empty_log(self):
        html = big_picture.recent_checks(ROWS, SECTOR_OF)
        self.assertLess(html.index("Jan 6"), html.index("Jan 5"))
        self.assertIn("No checks logged yet", big_picture.recent_checks([], SECTOR_OF))

    def test_left_off_when_no_log_is_given(self):
        # the public copy passes no log at all
        html = big_picture.render([], {}, [], SECTOR_OF, ["Big tech", "Banks"], None)
        self.assertNotIn("bp-recent", html)
        self.assertIn("bp-recent", big_picture.render([], {}, [], SECTOR_OF, ["Big tech", "Banks"], ROWS))


if __name__ == "__main__":
    unittest.main()
