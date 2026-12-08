"""
The findings log (findings/log.py): an append-only record of when each finding was first seen.
Made-up findings only; the log goes to a temporary folder.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from findings import log


def finding(ticker="AAA", rule="large_sale", strength="high", text="AAA sold a lot.", link="https://www.sec.gov/x/1",
            numbers=None):
    return {"ticker": ticker, "rule": rule, "strength": strength, "text": text, "link": link, "date": "2026-12-01",
            "numbers": numbers or [["Sale value", "$1.0M"]], "strength_why": "why", "sector": "Tech"}


class FindingsLogTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "findings_log.jsonl"

    def tearDown(self):
        self.dir.cleanup()

    def rows(self, kind="finding"):
        return [r for r in log.read_log(self.path) if r["type"] == kind]

    def test_first_run_is_marked_already_there(self):
        log.update_log([finding()], self.path, today="2026-12-01")
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["why_logged"], log.ALREADY_THERE)
        for field in ("first_seen", "ticker", "rule", "rule_version", "strength", "sentence", "numbers", "link", "id"):
            self.assertIn(field, rows[0])

    def test_same_finding_again_is_not_logged_twice(self):
        log.update_log([finding()], self.path, today="2026-12-01")
        log.update_log([finding()], self.path, today="2026-12-02")
        self.assertEqual(len(self.rows()), 1)

    def test_new_wording_or_median_is_not_a_new_event(self):
        log.update_log([finding()], self.path, today="2026-12-01")
        changed = finding(text="AAA sold quite a lot.", numbers=[["Median of other sales", "$2.0M"]])
        self.assertEqual(log.update_log([changed], self.path, today="2026-12-02")["logged"], 0)
        self.assertEqual(len(self.rows()), 1)

    def test_strength_change_is_a_new_event(self):
        log.update_log([finding(strength="medium")], self.path, today="2026-12-01")
        log.update_log([finding(strength="high")], self.path, today="2026-12-02")
        rows = self.rows()
        self.assertEqual([r["strength"] for r in rows], ["medium", "high"])
        self.assertEqual(rows[1]["why_logged"], log.STRENGTH_CHANGED)
        self.assertEqual(rows[1]["first_seen"], "2026-12-02")

    def test_genuinely_new_finding_after_first_run(self):
        log.update_log([finding()], self.path, today="2026-12-01")
        log.update_log([finding(), finding(ticker="BBB", link="https://www.sec.gov/x/2")], self.path, today="2026-12-02")
        rows = self.rows()
        self.assertEqual(rows[-1]["ticker"], "BBB")
        self.assertEqual(rows[-1]["why_logged"], log.NEW)

    def test_finding_from_a_changed_rule_is_not_company_news(self):
        log.update_log([finding()], self.path, today="2026-12-01", versions={"large_sale": 1})
        new = finding(ticker="BBB", link="https://www.sec.gov/x/2")
        log.update_log([finding(), new], self.path, today="2026-12-02", versions={"large_sale": 2})
        last = self.rows()[-1]
        self.assertEqual(last["why_logged"], log.RULE_CHANGED)
        self.assertEqual(last["rule_version"], 2)

    def test_old_rows_are_never_rewritten(self):
        log.update_log([finding()], self.path, today="2026-12-01")
        before = self.path.read_text()
        log.update_log([finding(strength="low")], self.path, today="2026-12-02")
        self.assertTrue(self.path.read_text().startswith(before))

    def test_each_check_records_its_rule_versions(self):
        log.update_log([], self.path, today="2026-12-01", versions={"large_sale": 3})
        checks = self.rows("check")
        self.assertEqual(checks[-1]["rule_versions"], {"large_sale": 3})

    def test_a_broken_line_is_skipped_not_fatal(self):
        self.path.write_text('{"type": "check", "date": "2026-11-30", "rule_versions": {}}\nnot json\n')
        log.update_log([finding()], self.path, today="2026-12-01")
        self.assertEqual(len(self.rows()), 1)

    def test_stable_id_ignores_wording_and_strength(self):
        self.assertEqual(log.stable_id(finding()), log.stable_id(finding(text="other", strength="low")))
        self.assertNotEqual(log.stable_id(finding()), log.stable_id(finding(ticker="BBB")))


if __name__ == "__main__":
    unittest.main()
