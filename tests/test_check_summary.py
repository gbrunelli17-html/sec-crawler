"""
The lines printed at the end of every check: requests, documents read, retries, failures, and what's still waiting.
Made-up numbers only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler


class CheckSummaryTests(unittest.TestCase):
    def test_counts_and_waiting(self):
        stats = {"requests": 120, "retries": 3, "failures": 1, "documents": 14}
        filings = [{"read": False}, {"read": True, "doc_status": "failed", "doc_fails": 1},
                   {"read": True, "doc_status": "failed", "doc_fails": sec_crawler.DOC_MAX_TRIES}, {"read": True}]
        text = sec_crawler.check_summary(stats, filings, checked=60, failed=["XYZ"])
        self.assertIn("120 SEC requests", text)
        self.assertIn("14 documents read", text)
        self.assertIn("3 retries", text)
        self.assertIn("1 failed", text)
        self.assertIn("1 filing not read yet", text)
        self.assertIn("1 document to try again", text)
        self.assertIn("1 document given up on", text)
        self.assertIn("XYZ", text)
        self.assertIn("60 companies", text)

    def test_nothing_waiting_says_so(self):
        text = sec_crawler.check_summary({"requests": 61, "retries": 0, "failures": 0, "documents": 0}, [{"read": True}],
                                         checked=61, failed=[])
        self.assertIn("Nothing waiting", text)


if __name__ == "__main__":
    unittest.main()
