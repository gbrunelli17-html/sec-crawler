"""
A report's document is downloaded once per company in a check, even though two readers use it (the numbers check and
the text scan). Only kept in memory while that company is checked; nothing is saved. No internet.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler


class Reply:
    text = "<html><body><p>Item 1A. Risk Factors</p><p>Total revenue 1,000</p></body></html>"
    content = text.encode()


class DocumentOnceTests(unittest.TestCase):
    def setUp(self):
        sec_crawler.DOC_CACHE.clear()
        self.addCleanup(sec_crawler.DOC_CACHE.clear)

    def test_same_url_is_fetched_once(self):
        with mock.patch.object(sec_crawler, "get", return_value=Reply()) as g:
            sec_crawler.get_document("https://www.sec.gov/a.htm")
            sec_crawler.get_document("https://www.sec.gov/a.htm")
        self.assertEqual(g.call_count, 1)

    def test_cleared_cache_fetches_again(self):
        with mock.patch.object(sec_crawler, "get", return_value=Reply()) as g:
            sec_crawler.get_document("https://www.sec.gov/a.htm")
            sec_crawler.DOC_CACHE.clear()
            sec_crawler.get_document("https://www.sec.gov/a.htm")
        self.assertEqual(g.call_count, 2)

    def test_numbers_check_and_text_scan_share_one_download(self):
        f = {"ticker": "AAA", "form": "10-Q", "link": "https://www.sec.gov/r.htm", "numbers": [], "accession": "1"}
        with mock.patch.object(sec_crawler, "get", return_value=Reply()) as g:
            sec_crawler.read_document(f)
            sec_crawler.scan_report_text(f, None)
        self.assertEqual([c.args[0] for c in g.call_args_list], ["https://www.sec.gov/r.htm"])


if __name__ == "__main__":
    unittest.main()
