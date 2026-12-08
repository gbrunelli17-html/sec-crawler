"""
Tests for FINRA short volume (sources/shorts.py) and FRED parsing (sources/macro.py). Made-up numbers only.
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules as fd
from sources import macro, shorts

SECTORS = {"AAA": "Tools", "BRK-B": "Finance"}
FILE = """Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market
20261204|AAA|500.5|0|1000.25|B,Q,N
20261204|BRK/B|300|1|1200|Q,N
20261204|ZZZ|1|0|2|N
3"""


def cache_with(shares):
    """A saved cache where AAA's short share on consecutive weekdays is each value in `shares` (%)."""
    days, d = {}, date(2026, 10, 1)
    for sh in shares:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        days[d.isoformat()] = {"AAA": {"short": sh * 10, "total": 1000}}
        d += timedelta(days=1)
    return {"days": days}


class FinraFile(unittest.TestCase):
    def test_parses_decimals_and_brk_b(self):
        out = shorts.parse(FILE, ["AAA", "BRK-B"])
        self.assertEqual(out["AAA"], {"short": 500.5, "total": 1000.25})
        self.assertIn("BRK-B", out)
        self.assertNotIn("ZZZ", out)

    def test_trailer_line_is_ignored(self):
        self.assertEqual(len(shorts.parse(FILE, ["AAA", "BRK-B", "ZZZ"])), 3)

    def test_holidays_are_skipped_in_the_series(self):
        c = cache_with([40, 41])
        c["days"]["2026-09-07"] = None   # a holiday saved as "no file"
        self.assertEqual(len(shorts.series(c, "AAA")), 2)


class ShortRule(unittest.TestCase):
    def test_jump_above_own_average(self):
        for last, want in ((57, "low"), (62, "medium"), (72, "high")):
            found = shorts.short_findings(cache_with([40] * 20 + [last]), SECTORS, fd.make)
            self.assertEqual(found[0]["strength"], want, last)

    def test_always_says_short_volume_not_short_interest(self):
        f = shorts.short_findings(cache_with([40] * 20 + [80]), SECTORS, fd.make)[0]
        self.assertIn("not short interest", f["text"])

    def test_needs_enough_history(self):
        self.assertEqual(shorts.short_findings(cache_with([40] * 10 + [90]), SECTORS, fd.make), [])

    def test_steady_company_is_not_flagged(self):
        self.assertEqual(shorts.short_findings(cache_with([50] * 21), SECTORS, fd.make), [])


class Fred(unittest.TestCase):
    def test_missing_values_are_skipped(self):
        pts = macro.observations({"observations": [{"date": "2026-01-01", "value": "4.33"}, {"date": "2026-01-02", "value": "."}]})
        self.assertEqual(pts, [("2026-01-01", 4.33)])

    def test_year_ago_change(self):
        s = macro.summary([("2025-12-01", 4.0), ("2026-06-01", 4.2), ("2026-12-01", 4.5)])
        self.assertEqual((s["value"], s["year_ago"]), (4.5, 4.0))

    def test_no_year_ago_is_said_not_guessed(self):
        self.assertIsNone(macro.summary([("2026-11-01", 4.0), ("2026-12-01", 4.5)])["year_ago"])

    def test_year_ago_is_the_same_month_a_year_back(self):
        s = macro.summary([("2025-10-01", 300.0), ("2025-11-01", 301.0), ("2026-10-01", 330.0)])
        self.assertEqual((s["year_ago_date"], s["year_ago"]), ("2025-10-01", 300.0))

    def test_missing_month_gives_no_year_ago_value(self):
        s = macro.summary([("2025-09-01", 300.0), ("2025-11-01", 301.0), ("2026-09-01", 320.0), ("2026-10-01", 330.0)])
        self.assertIsNone(s["year_ago"])

    def test_daily_year_ago_is_the_nearest_day(self):
        pts = [("2025-12-03", 1.0), ("2025-12-04", 2.0), ("2025-12-10", 3.0), ("2026-12-03", 4.0), ("2026-12-04", 5.0)]
        self.assertEqual(macro.summary(pts)["year_ago_date"], "2025-12-04")

    def test_no_key_does_nothing(self):
        import os
        saved = os.environ.pop("FRED_API_KEY", None)
        try:
            self.assertEqual(macro.fetch(), {"status": "no key", "series": {}})
        finally:
            if saved is not None:
                os.environ["FRED_API_KEY"] = saved


if __name__ == "__main__":
    unittest.main()
