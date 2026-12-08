"""
sec_crawler.get(): the one doorway for SEC requests. Retries with growing waits, respects Retry-After, never retries
a 403, and pauses all SEC requests for 30 minutes after a refusal. No internet: requests.get is replaced.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler


class Reply:
    def __init__(self, status=200, headers=None):
        self.status_code, self.headers, self.text = status, headers or {}, "ok"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error", response=self)


class GetTests(unittest.TestCase):
    def setUp(self):
        self.waits = []
        patches = [mock.patch.object(sec_crawler, "USER_AGENT", "Test test@example.com"),
                   mock.patch.object(sec_crawler, "pause", side_effect=self.waits.append),
                   mock.patch.dict(sec_crawler.STATS, {"requests": 0, "retries": 0, "failures": 0}),
                   mock.patch.object(sec_crawler, "SEC_PAUSED", {"until": 0.0})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def answers(self, *replies):
        """requests.get gives these answers in turn (an exception class or instance is raised instead)."""
        return mock.patch.object(sec_crawler.requests, "get", side_effect=list(replies))

    def retry_waits(self):
        return [w for w in self.waits if w != sec_crawler.REQUEST_GAP]   # the 0.15 s gap before every request isn't a retry

    def test_ok_answer_is_returned_once(self):
        with self.answers(Reply(200)) as g:
            self.assertEqual(sec_crawler.get("https://www.sec.gov/x").status_code, 200)
        self.assertEqual(g.call_count, 1)
        self.assertEqual(sec_crawler.STATS["requests"], 1)
        self.assertEqual(self.retry_waits(), [])

    def test_timeout_then_ok_is_retried_with_a_wait(self):
        with self.answers(requests.Timeout("slow"), Reply(200)) as g:
            sec_crawler.get("https://www.sec.gov/x")
        self.assertEqual(g.call_count, 2)
        self.assertEqual(self.retry_waits(), [sec_crawler.RETRY_WAITS[0]])
        self.assertEqual(sec_crawler.STATS["retries"], 1)

    def test_server_errors_wait_longer_each_time(self):
        with self.answers(Reply(503), Reply(502), Reply(200)):
            sec_crawler.get("https://www.sec.gov/x")
        waits = self.retry_waits()
        self.assertEqual(waits, sec_crawler.RETRY_WAITS[:2])
        self.assertLess(waits[0], waits[1])

    def test_retry_after_is_respected(self):
        with self.answers(Reply(429, {"Retry-After": "7"}), Reply(200)):
            sec_crawler.get("https://www.sec.gov/x")
        self.assertEqual(self.retry_waits(), [7])

    def test_a_huge_retry_after_is_capped(self):
        with self.answers(Reply(429, {"Retry-After": "99999"}), Reply(200)):
            sec_crawler.get("https://www.sec.gov/x")
        self.assertEqual(self.retry_waits(), [sec_crawler.MAX_RETRY_AFTER])

    def test_403_is_never_retried_and_pauses_the_sec(self):
        with self.answers(Reply(403), Reply(200)) as g:
            with self.assertRaises(sec_crawler.SecRefused):
                sec_crawler.get("https://www.sec.gov/x")
        self.assertEqual(g.call_count, 1)
        self.assertGreater(sec_crawler.SEC_PAUSED["until"], 0)
        # while paused, nothing is sent at all
        with self.answers(Reply(200)) as g:
            with self.assertRaises(sec_crawler.SecRefused):
                sec_crawler.get("https://www.sec.gov/y")
        self.assertEqual(g.call_count, 0)

    def test_404_is_not_retried(self):
        with self.answers(Reply(404), Reply(200)) as g:
            with self.assertRaises(requests.HTTPError):
                sec_crawler.get("https://www.sec.gov/x")
        self.assertEqual(g.call_count, 1)
        self.assertEqual(sec_crawler.STATS["failures"], 1)

    def test_gives_up_after_the_last_try(self):
        replies = [Reply(500)] * (len(sec_crawler.RETRY_WAITS) + 1)
        with self.answers(*replies) as g:
            with self.assertRaises(requests.HTTPError):
                sec_crawler.get("https://www.sec.gov/x")
        self.assertEqual(g.call_count, len(sec_crawler.RETRY_WAITS) + 1)
        self.assertEqual(sec_crawler.STATS["failures"], 1)
        self.assertEqual(sec_crawler.SEC_PAUSED["until"], 0)   # server errors aren't a refusal

    def test_repeated_429s_pause_the_sec(self):
        replies = [Reply(429)] * (len(sec_crawler.RETRY_WAITS) + 1)
        with self.answers(*replies):
            with self.assertRaises(requests.HTTPError):
                sec_crawler.get("https://www.sec.gov/x")
        self.assertGreater(sec_crawler.SEC_PAUSED["until"], 0)

    def test_retry_after_as_a_date_or_nonsense(self):
        self.assertEqual(sec_crawler.retry_after_seconds(Reply(429, {"Retry-After": "12"})), 12)
        self.assertIsNone(sec_crawler.retry_after_seconds(Reply(429, {"Retry-After": "soon"})))
        self.assertIsNone(sec_crawler.retry_after_seconds(Reply(429)))
        self.assertEqual(sec_crawler.retry_after_seconds(Reply(429, {"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"})), 0)


if __name__ == "__main__":
    unittest.main()
