"""
FRED's numbers must never be saved (the owner's rule, see docs/plan-next-stages.md stage H).
These tests use a made-up FRED answer and never touch the internet.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from findings import rules as fd
from sources import macro

FAKE_VALUE = "987.654"   # a number that can't turn up by chance anywhere else


class FakeAnswer:
    def raise_for_status(self):
        pass

    def json(self):
        return {"observations": [{"date": "2025-12-01", "value": "900.0"}, {"date": "2026-12-01", "value": FAKE_VALUE}]}


class FredNeverSavedTests(unittest.TestCase):
    def fetch_fake(self):
        with mock.patch.dict(os.environ, {"FRED_API_KEY": "x" * 32}), \
             mock.patch.object(macro.requests, "get", return_value=FakeAnswer()):
            return macro.fetch(say=lambda *_: None)

    def test_fetch_returns_numbers_in_memory(self):
        out = self.fetch_fake()
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["series"]["DFF"]["summary"]["value"], float(FAKE_VALUE))

    def test_fetch_writes_no_file(self):
        with tempfile.TemporaryDirectory() as d:
            here = os.getcwd()
            os.chdir(d)
            try:
                self.fetch_fake()
            finally:
                os.chdir(here)
            self.assertEqual(os.listdir(d), [])

    def test_the_key_is_not_in_the_result(self):
        self.assertNotIn("x" * 32, json.dumps(self.fetch_fake()))

    def test_findings_have_no_economy_slot(self):
        # stats are saved to findings.json, so build_findings mustn't take or keep FRED numbers
        with self.assertRaises(TypeError):
            fd.build_findings([], {}, set(), macro={"series": {}})
        _, stats = fd.build_findings([], {}, set())
        self.assertNotIn("macro", stats)

    def test_no_code_saves_fred_numbers(self):
        # the crawler, notes and dashboard code never mention a FRED cache file
        for path in ["sec_crawler.py", "page.py", "notes.py", *map(str, (ROOT / "dashboard").glob("*.py")),
                     *map(str, (ROOT / "findings").glob("*.py"))]:
            self.assertNotIn("macro.json", (ROOT / path).read_text(), path)

    def test_saved_page_has_only_the_empty_slot(self):
        from dashboard import view
        slot = view.economy_slot()
        self.assertIn('id="econ"', slot)
        self.assertNotIn(FAKE_VALUE, slot)


if __name__ == "__main__":
    unittest.main()
