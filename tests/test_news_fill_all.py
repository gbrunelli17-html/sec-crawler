"""Tests for "Fill in all news" (sources/news.fill_all). No internet: refresh() is a made-up stand-in."""
import unittest
from unittest import mock

from sources import news

TICKERS = [t for t in list(news.TERMS)[:3]]   # three companies news knows how to search for


class FillAllTests(unittest.TestCase):
    def test_rounds_until_every_company_has_counts(self):
        saved, rounds, slept = {}, [], []

        def fake_refresh(store, tickers, budget_minutes, say, save):
            rounds.append(list(tickers))
            store[tickers[0]] = {"status": "ok"}   # GDELT lets one through, then refuses
            return 1, len(tickers) - 1

        with mock.patch.object(news, "refresh", fake_refresh):
            left = news.fill_all(saved, TICKERS, say=lambda *_: None, sleep=slept.append)
        self.assertEqual(left, 0)
        self.assertEqual(len(rounds), 3)
        self.assertEqual(rounds[1], TICKERS[1:])          # each round only asks for the ones still missing
        self.assertEqual(slept, [20 * 60, 20 * 60])        # a pause between rounds, none after the last

    def test_gives_up_after_the_time_limit(self):
        now, rounds = [0.0], []
        def fake_refresh(*a, **k):
            rounds.append(1)
            return 0, 3
        def fake_sleep(s):
            now[0] += s   # waiting moves the made-up clock on
        with mock.patch.object(news, "refresh", fake_refresh):
            left = news.fill_all({}, TICKERS, max_hours=1, pause_minutes=20, say=lambda *_: None,
                                 sleep=fake_sleep, clock=lambda: now[0])
        self.assertEqual(left, len(TICKERS))
        self.assertEqual(len(rounds), 3)   # rounds at 0, 20 and 40 minutes; a 4th would pass the hour

    def test_nothing_to_do(self):
        done = {t: {"status": "ok"} for t in TICKERS}
        with mock.patch.object(news, "refresh", side_effect=AssertionError("shouldn't ask GDELT")):
            self.assertEqual(news.fill_all(done, TICKERS, say=lambda *_: None), 0)


class DroppedConnectionTests(unittest.TestCase):
    def test_a_dropped_connection_ends_the_round(self):
        import requests
        asked = []
        def fake_fetch(ticker, say=print):
            asked.append(ticker)
            raise requests.ConnectionError("made-up: connection reset by peer")
        with mock.patch.object(news, "fetch", fake_fetch), mock.patch.object(news.time, "sleep", lambda s: None):
            done, failed = news.refresh({}, TICKERS, say=lambda *_: None)
        self.assertEqual(asked, TICKERS[:1])   # stops after the first instead of trying every company
        self.assertEqual((done, failed), (0, 1))

if __name__ == "__main__":
    unittest.main()
