"""
Tests for the daily schedule (schedule.py) and the lock that keeps two checks from asking the SEC at once.
Nothing is installed and nothing goes to the internet.
"""

import fcntl
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import schedule
import sec_crawler


class ScheduleTests(unittest.TestCase):
    def test_times(self):
        self.assertEqual(schedule.parse_time("7:00"), (7, 0))
        self.assertEqual(schedule.parse_time("18:45"), (18, 45))
        self.assertEqual(schedule.parse_time("6"), (6, 0))
        for bad in ("25:00", "7:60", "seven"):
            with self.assertRaises(ValueError):
                schedule.parse_time(bad)

    def test_runs_one_daily_check_from_this_folder(self):
        s = schedule.settings(7, 30)
        self.assertEqual(s["ProgramArguments"][1:], [str(schedule.HERE / "sec_crawler.py"), "--daily"])
        self.assertEqual(s["WorkingDirectory"], str(schedule.HERE))
        self.assertEqual(s["StartCalendarInterval"], {"Hour": 7, "Minute": 30})
        self.assertEqual(s["StandardOutPath"], str(schedule.LOG))


class LockTests(unittest.TestCase):
    def test_second_check_is_skipped_while_one_runs(self):
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(sec_crawler, "LOCK_FILE", Path(d) / "crawler.lock"), \
             mock.patch.object(sec_crawler, "run_check") as run:
            with open(Path(d) / "crawler.lock", "w") as held:   # pretend another check holds the lock
                fcntl.flock(held, fcntl.LOCK_EX)
                self.assertFalse(sec_crawler.check({}))
                run.assert_not_called()
            self.assertTrue(sec_crawler.check({}))   # free again: this one runs
            run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
