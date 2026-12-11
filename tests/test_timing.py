"""Tests for timing.py: nothing can be filled before a finding was public. Made-up dates only."""
import unittest

import timing

# Mon Dec 7 2026 .. Fri Dec 11, then Mon Dec 14 (a weekend in between)
DAYS = ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14"]


class TimingTest(unittest.TestCase):
    def test_form4_accepted_wednesday_evening_fills_thursday(self):
        """A trade on Monday, its Form 4 accepted Wednesday 17:10 New York: Thursday's open at the earliest."""
        p = timing.public_at([{"date": "2026-12-09", "accepted": "2026-12-09T22:10:00.000Z"}])   # 17:10 New York
        self.assertEqual(timing.earliest_fill(p, DAYS), "2026-12-10")

    def test_accepted_wednesday_morning_still_fills_thursday(self):
        """Accepted 09:00 Wednesday: Thursday's open, never Wednesday's open or close."""
        p = timing.public_at([{"date": "2026-12-09", "accepted": "2026-12-09T14:00:00.000Z"}])   # 09:00 New York
        self.assertEqual(timing.earliest_fill(p, DAYS), "2026-12-10")

    def test_friday_filing_fills_monday(self):
        self.assertEqual(timing.earliest_fill(timing.public_at([{"date": "2026-12-11"}]), DAYS), "2026-12-14")

    def test_data_set_filing_without_time_is_end_of_day(self):
        p = timing.public_at([{"date": "2026-12-08"}])
        self.assertEqual((p.hour, p.minute), (23, 59))
        self.assertEqual(timing.earliest_fill(p, DAYS), "2026-12-09")

    def test_newest_filing_counts(self):
        p = timing.public_at([{"date": "2026-12-07"}, {"date": "2026-12-09"}])
        self.assertEqual(timing.earliest_fill(p, DAYS), "2026-12-10")

    def test_no_saved_day_after_is_none(self):
        self.assertIsNone(timing.earliest_fill(timing.public_at([{"date": "2026-12-14"}]), DAYS))
        self.assertIsNone(timing.earliest_fill(None, DAYS))

    def test_window_before_fill_raises(self):
        with self.assertRaises(timing.LookAhead):
            timing.check_window("2026-12-10", ["2026-12-09", "2026-12-10"])
        timing.check_window("2026-12-10", ["2026-12-10", "2026-12-11"])   # fine: no error


if __name__ == "__main__":
    unittest.main()
