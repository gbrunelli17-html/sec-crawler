"""
Tests for FINRA short interest (sources/short_interest.py). Made-up files and numbers only; nothing is fetched.
"""

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings.rules import make
from findings import convergence
from sources import short_interest as si

HEADER = ("accountingYearMonthNumber|symbolCode|issueName|issuerServicesGroupExchangeCode|marketClassCode|"
          "currentShortPositionQuantity|previousShortPositionQuantity|stockSplitFlag|averageDailyVolumeQuantity|"
          "daysToCoverQuantity|revisionFlag|changePercent|changePreviousNumber|settlementDate")


def line(sym, now, before, avg=1000, dtc=2.5, revised=""):
    return f'"20261113"|"{sym}"|"Made Up Inc"|"A"|"NYSE"|"{now}"|"{before}"||"{avg}"|"{dtc}"|"{revised}"|"0"|"0"|"2026-11-13"'


class ShortInterestTests(unittest.TestCase):
    def test_reads_only_watched_rows_and_share_classes(self):
        text = "\n".join([HEADER, line("AAA", 150, 100), line("ZZZ", 5, 1), line("BRKB", 70, 60, revised="R")])
        rows = si.parse(text, ["AAA", "BRK-B"])
        self.assertEqual(set(rows), {"AAA", "BRK-B"})          # ZZZ isn't watched, so it isn't kept
        self.assertEqual(rows["AAA"]["short"], 150)
        self.assertEqual(rows["AAA"]["before"], 100)
        self.assertTrue(rows["BRK-B"]["revised"])

    def test_settlement_dates_skip_weekends_and_wait_for_publication(self):
        days = si.candidate_dates(date(2026, 12, 7), n=3)
        # Nov 30 2026 is a Monday, but only 7 days old: not published yet
        self.assertEqual(days, [date(2026, 11, 13), date(2026, 10, 30), date(2026, 10, 15)])
        self.assertTrue(all(d.weekday() < 5 for d in si.candidate_dates(date(2026, 12, 7), n=12)))

    def test_a_big_change_is_a_finding_with_its_strength(self):
        cache = {"dates": {"2026-10-30": {"AAA": {"short": 100, "before": 90, "avg_volume": 1000, "days_to_cover": 1.0, "revised": False}},
                           "2026-11-13": {"AAA": {"short": 260, "before": 100, "avg_volume": 1000, "days_to_cover": 2.6, "revised": False},
                                          "BBB": {"short": 110, "before": 100, "avg_volume": 1000, "days_to_cover": 1.1, "revised": False}}}}
        found = si.findings(cache, {"AAA": "Tech", "BBB": "Tech"}, make)
        self.assertEqual([f["ticker"] for f in found], ["AAA"])   # +10% is ordinary, +160% isn't
        f = found[0]
        self.assertEqual((f["rule"], f["strength"], f["date"]), ("short_interest", "high", "2026-11-13"))
        self.assertIn("rose 160%", f["text"])
        self.assertIn("shrt20261113.csv", f["link"])
        self.assertEqual([p[1] for p in f["chart"]["points"]], [100, 260])

    def test_a_missing_file_is_tried_a_day_earlier_and_never_raises(self):
        def fake_get(url, **kw):
            ok = "20261112" in url   # pretend the 13th was a holiday
            return mock.Mock(status_code=200 if ok else 404, content=("\n".join([HEADER, line("AAA", 5, 4)])).encode(),
                             raise_for_status=lambda: None)
        cache, said = {}, []
        with mock.patch.object(si.requests, "get", side_effect=fake_get), \
             mock.patch.object(si, "candidate_dates", return_value=[date(2026, 11, 13)]):
            got = si.refresh(cache, ["AAA"], today=date(2026, 12, 7), say=said.append)
        self.assertEqual((got, list(cache["dates"])), (1, ["2026-11-12"]))
        with mock.patch.object(si.requests, "get", side_effect=OSError("offline")), \
             mock.patch.object(si, "candidate_dates", return_value=[date(2026, 10, 30)]):
            self.assertEqual(si.refresh(cache, ["AAA"], say=said.append), 0)
        self.assertTrue(any("not fetched" in s for s in said))

    def test_short_volume_and_short_interest_count_as_one_kind(self):
        self.assertEqual(convergence.KIND["short_volume"], convergence.KIND["short_interest"])


if __name__ == "__main__":
    unittest.main()
