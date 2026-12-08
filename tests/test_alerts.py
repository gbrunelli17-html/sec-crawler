"""
Tests for the Mac alerts about new high-strength findings (findings/alerts.py). Made-up findings; nothing is shown.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import alerts


def finding(ticker, strength="high", rule="large_sale", day="2026-12-01", link=None, text="Something happened."):
    return {"rule": rule, "ticker": ticker, "strength": strength, "date": day,
            "link": link or f"https://example.test/{ticker}", "text": text}


class AlertTests(unittest.TestCase):
    def test_only_new_high_ones(self):
        old = [finding("AAPL")]
        found = [finding("AAPL"), finding("NVDA"), finding("BA", strength="medium")]
        self.assertEqual([f["ticker"] for f in alerts.new_strong(old, found)], ["NVDA"])

    def test_a_new_date_alone_is_not_new(self):
        # "far from all large companies" is re-dated every day; same rule, company and link = same finding
        old = [finding("MU", rule="market_extreme", day="2026-12-06")]
        self.assertEqual(alerts.new_strong(old, [finding("MU", rule="market_extreme", day="2026-12-07")]), [])

    def test_first_check_sends_nothing(self):
        self.assertEqual(alerts.new_strong(None, [finding("AAPL")]), [])

    def test_message_for_one_and_for_many(self):
        title, text = alerts.message([finding("NVDA", text="A director sold $410.8M of stock.")])
        self.assertEqual(title, "SEC Crawler: 1 new high-strength finding")
        self.assertEqual(text, "NVDA: A director sold $410.8M of stock.")
        title, text = alerts.message([finding(t) for t in ("A", "B", "C", "D", "E")])
        self.assertIn("5 new high-strength findings", title)
        self.assertEqual(text, "A, B, C and 2 more. Open the dashboard to see them.")

    def test_words_are_passed_as_arguments_not_code(self):
        run = mock.Mock(return_value=mock.Mock(returncode=0))
        with mock.patch.object(alerts.sys, "platform", "darwin"), mock.patch.dict(os.environ, {"ALERTS": ""}):
            self.assertTrue(alerts.notify('Title "quoted"', "Text", run=run))
        args = run.call_args[0][0]
        self.assertEqual(args[-2:], ['Title "quoted"', "Text"])
        self.assertNotIn('Title "quoted"', " ".join(args[:-2]))

    def test_can_be_turned_off(self):
        run = mock.Mock()
        with mock.patch.object(alerts.sys, "platform", "darwin"), mock.patch.dict(os.environ, {"ALERTS": "off"}):
            self.assertFalse(alerts.notify("t", "x", run=run))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
