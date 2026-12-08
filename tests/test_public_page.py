"""
Tests for the public copy of the dashboard (python3 sec_crawler.py --public). Made-up data only.

FINRA's terms allow personal use only, and FRED's numbers are never saved, so the public copy must have neither.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dashboard import view
import sec_crawler

STATS = {"shorts": {"AAA": [[f"2026-12-0{i}", 30 + i] for i in range(1, 8)]},
         "short_interest": {"AAA": [("2026-11-13", 100, 1.5)]}}


def page_parts(public):
    stats = {**STATS, "public": public}
    return (view.deep_dive("AAA", {"name": "Made Up Inc"}, [], stats, [], {}, {"AAA": "Tech"})
            + view.render([], stats, [], {"AAA": "Tech"}, ["Tech"], set()))


class PublicPageTests(unittest.TestCase):
    def test_the_private_page_has_finra_and_the_economy_box(self):
        html = page_parts(public=False)
        self.assertIn("Short interest", html)
        self.assertIn('id="econ"', html)

    def test_the_public_page_has_neither(self):
        html = page_parts(public=True)
        self.assertEqual([m for m in sec_crawler.PUBLIC_NEVER if m in html], [])

    def test_the_public_build_never_loads_finra_files(self):
        with mock.patch.object(sec_crawler, "load_cache", return_value={"made": "up"}), \
             mock.patch.object(sec_crawler, "load_news", return_value={}):
            self.assertNotIn("shorts", sec_crawler.outside_data(public=True))
            self.assertNotIn("short_interest", sec_crawler.outside_data(public=True))
            self.assertIn("short_interest", sec_crawler.outside_data())


if __name__ == "__main__":
    unittest.main()
