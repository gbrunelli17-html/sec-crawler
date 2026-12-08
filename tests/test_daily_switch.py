"""Tests for the "Check every day" switch. macOS's scheduler is never touched: launchctl and the settings file
are swapped for made-up stand-ins."""
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import schedule
import server


class DailySwitchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.plist = Path(folder.name) / "made-up.plist"
        self.calls = []
        fake = lambda *args: (self.calls.append(args), mock.Mock(returncode=0, stdout="last exit code = 0\n", stderr=""))[1]
        for p in (mock.patch.object(schedule, "PLIST", self.plist), mock.patch.object(schedule, "launchctl", fake),
                  mock.patch.object(schedule, "HERE", Path(folder.name)),
                  mock.patch.object(schedule, "LOG", Path(folder.name) / "logs" / "daily.log"),
                  mock.patch.object(sys, "platform", "darwin")):
            p.start()
            self.addCleanup(p.stop)

    def test_on_then_off(self):
        self.assertEqual(server.schedule_state(), {"on": False})
        ok, msg = server.set_schedule(True, "6:30")
        self.assertTrue(ok, msg)
        self.assertEqual(plistlib.loads(self.plist.read_bytes())["StartCalendarInterval"], {"Hour": 6, "Minute": 30})
        self.assertEqual(server.schedule_state(), {"on": True, "at": "6:30", "loaded": True, "last_exit": "0"})
        ok, _ = server.set_schedule(False, "")
        self.assertTrue(ok)
        self.assertFalse(self.plist.exists())

    def test_bad_time_is_refused(self):
        for bad in ("25:00", "7:75", "seven", ""):
            ok, _ = server.set_schedule(True, bad)
            self.assertFalse(ok, bad)
        self.assertFalse(self.plist.exists())

    def test_not_a_mac(self):
        with mock.patch.object(sys, "platform", "linux"):
            self.assertFalse(server.set_schedule(True, "7:00")[0])
            self.assertTrue(server.schedule_state()["unsupported"])


if __name__ == "__main__":
    unittest.main()
