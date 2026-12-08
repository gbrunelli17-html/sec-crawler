"""
Which filings a check reads: the latest few of each form, plus everything filed since the company's last successful
check, so a long break (a holiday, a sleeping Mac) never leaves a gap. Made-up filings only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler


def f4(n, date):
    return {"form": "4", "accession": f"f{n}", "date": date}


class PickFilingsTests(unittest.TestCase):
    def setUp(self):
        # 40 Form 4s, newest first, one a day in November and October
        self.filings = [f4(i, f"2026-{11 - i // 30:02d}-{30 - i % 30:02d}") for i in range(40)]

    def test_without_a_last_check_only_the_cap_is_kept(self):
        keep = sec_crawler.pick_filings(self.filings, None)
        self.assertEqual(len(keep), sec_crawler.KEEP_PER_COMPANY)

    def test_everything_since_the_last_check_is_kept_past_the_cap(self):
        since = self.filings[29]["date"]   # the last check was 30 filings ago
        keep = sec_crawler.pick_filings(self.filings, since)
        self.assertEqual(len(keep), 30)
        self.assertEqual(len({f["accession"] for f in keep}), 30)   # nothing twice

    def test_a_recent_last_check_adds_nothing(self):
        keep = sec_crawler.pick_filings(self.filings, self.filings[0]["date"])
        self.assertEqual(len(keep), sec_crawler.KEEP_PER_COMPANY)

    def test_forms_not_watched_are_left_out(self):
        keep = sec_crawler.pick_filings([{"form": "S-8", "accession": "s", "date": "2026-11-30"}], "2026-01-01")
        self.assertEqual(keep, [])

    def test_newest_first(self):
        keep = sec_crawler.pick_filings(self.filings, self.filings[29]["date"])
        self.assertEqual([f["date"] for f in keep], sorted((f["date"] for f in keep), reverse=True))

    def test_gap_warning_when_the_list_does_not_reach_back(self):
        self.assertTrue(sec_crawler.list_misses_some(self.filings, "2026-01-01", full_list=True))
        self.assertFalse(sec_crawler.list_misses_some(self.filings, "2026-11-01", full_list=True))
        self.assertFalse(sec_crawler.list_misses_some(self.filings, "2026-01-01", full_list=False))


if __name__ == "__main__":
    unittest.main()
