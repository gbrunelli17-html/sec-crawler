"""
fetch_document(): reading a filing's actual document. "Download failed" and "found nothing" are kept apart, failures
are retried a limited number of times, and an old empty reading gets one more try. No internet: the readers are replaced.
"""

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler


def filing(form="8-K", **extra):
    return {"ticker": "AAA", "form": form, "accession": "0000000000-26-000001", "date": date.today().isoformat(),
            "link": "https://www.sec.gov/x", **extra}


class FetchDocumentTests(unittest.TestCase):
    def run_with(self, f, result=None, error=None):
        side = error if error else (lambda _f: result)
        with mock.patch.object(sec_crawler, "read_document", side_effect=side) as rd, \
             mock.patch.object(sec_crawler, "read_form4_document", side_effect=side) as r4, \
             mock.patch("builtins.print"):
            sec_crawler.fetch_document(f)
        return rd.call_count + r4.call_count

    def test_a_download_failure_is_not_marked_as_read(self):
        f = filing()
        self.run_with(f, error=requests.ConnectionError("dropped"))
        self.assertEqual(f["doc_status"], "failed")
        self.assertEqual(f["doc_fails"], 1)
        self.assertNotEqual(f.get("doc_read_v"), sec_crawler.DOC_VERSION)
        self.assertTrue(sec_crawler.doc_due(f))   # so the next check tries again

    def test_failures_are_retried_only_up_to_the_limit(self):
        f = filing()
        for _ in range(sec_crawler.DOC_MAX_TRIES):
            self.run_with(f, error=requests.Timeout("slow"))
        self.assertEqual(f["doc_fails"], sec_crawler.DOC_MAX_TRIES)
        self.assertFalse(sec_crawler.doc_due(f))
        self.assertEqual(self.run_with(f, result={"hits": [1]}), 0)

    def test_found_nothing_is_different_from_failed(self):
        f = filing()
        self.run_with(f, result=None)
        self.assertEqual(f["doc_status"], "nothing found")
        self.assertEqual(f["doc_read_v"], sec_crawler.DOC_VERSION)
        self.assertFalse(sec_crawler.doc_due(f))

    def test_a_success_clears_earlier_failures(self):
        f = filing()
        self.run_with(f, error=requests.Timeout("slow"))
        self.run_with(f, result={"hits": [1]})
        self.assertEqual(f["doc_status"], "read")
        self.assertNotIn("doc_fails", f)
        self.assertNotIn("doc_error", f)

    def test_old_empty_reading_gets_exactly_one_more_try(self):
        # saved before statuses existed: read version set, nothing saved, so it may have been a failed download
        f = filing(doc_read_v=sec_crawler.DOC_VERSION, doc_read=None)
        self.assertTrue(sec_crawler.doc_due(f))
        self.run_with(f, result=None)
        self.assertFalse(sec_crawler.doc_due(f))

    def test_a_good_old_reading_is_left_alone(self):
        f = filing(doc_read_v=sec_crawler.DOC_VERSION, doc_read={"hits": [1]})
        self.assertFalse(sec_crawler.doc_due(f))

    def test_a_failed_reread_keeps_the_earlier_reading(self):
        f = filing(doc_read_v=sec_crawler.DOC_VERSION - 1, doc_read={"hits": ["old"]})
        self.run_with(f, error=requests.Timeout("slow"))
        self.assertEqual(f["doc_read"], {"hits": ["old"]})

    def test_reports_are_read_again_once_for_the_newer_number_check(self):
        f = filing("10-Q", doc_read_v=sec_crawler.DOC_VERSION, doc_read={"hits": [1]}, doc_status="read")
        self.assertTrue(sec_crawler.doc_due(f))
        self.run_with(f, result={"hits": [2]})
        self.assertEqual(f["number_check_v"], sec_crawler.NUMBER_CHECK_V)
        self.assertFalse(sec_crawler.doc_due(f))

    def test_form4_without_trades_is_skipped(self):
        f = filing("4", insider={"txs": []})
        self.assertFalse(sec_crawler.doc_due(f))

    def test_too_old_is_skipped(self):
        self.assertFalse(sec_crawler.doc_due(filing(date="2000-01-01")))


if __name__ == "__main__":
    unittest.main()
