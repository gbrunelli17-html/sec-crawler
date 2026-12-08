"""
Tests for the news counting and the news-spike rule (sources/news.py). Made-up headlines only; no internet.
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules as fd
from sources import news as ns

TODAY = date(2026, 12, 7)
SECTORS = {"FORD": "Autos"}


def art(title, day, domain="example.test", lang="English"):
    return {"title": title, "url": f"https://{domain}/{abs(hash((title, day)))}", "domain": domain,
            "language": lang, "seendate": day.strftime("%Y%m%dT120000Z")}


def news_for(per_day_normal, per_day_recent):
    """Ford headlines: `per_day_normal` a day for 11 days, then `per_day_recent` a day for the last 3 full days."""
    arts = []
    for back in range(1, ns.DAYS + 1):
        day = TODAY - timedelta(days=back)
        n = per_day_recent if back <= ns.RECENT_DAYS else per_day_normal
        arts += [art(f"Ford story {back}-{i}", day, f"site{i}.test") for i in range(n)]
    clean = ns.clean(arts, ["Ford"])
    return {"FORD": {"status": "ok", "articles": clean, "daily": ns.daily_counts(clean, False, TODAY), "capped": False}}


class Cleaning(unittest.TestCase):
    def test_headline_must_name_the_company(self):
        out = ns.clean([art("Ford recalls 50,000 trucks", TODAY), art("Car prices rise again", TODAY)], ["Ford"])
        self.assertEqual([a["title"] for a in out], ["Ford recalls 50,000 trucks"])

    def test_name_must_be_a_whole_word_with_matching_case(self):
        out = ns.clean([art("Affordable homes are scarce", TODAY), art("Stanford study on sleep", TODAY)], ["Ford"])
        self.assertEqual(out, [])

    def test_same_story_counts_once(self):
        a = [art("Ford cuts prices", TODAY, "a.test"), art("Ford cuts prices", TODAY, "b.test"), art("Ford cuts prices!", TODAY, "a.test")]
        self.assertEqual(len(ns.clean(a, ["Ford"])), 1)

    def test_other_languages_are_left_out(self):
        self.assertEqual(ns.clean([art("Ford baja precios", TODAY, lang="Spanish")], ["Ford"]), [])

    def test_never_the_bare_ticker_in_the_search(self):
        for t in ("T", "V", "F", "C", "GE"):
            self.assertNotIn(f'"{t}"', ns.query(t))


class Counting(unittest.TestCase):
    def test_today_is_left_out_because_it_is_not_over(self):
        counts = ns.daily_counts([{"date": TODAY.isoformat(), "title": "x"}], False, TODAY)
        self.assertNotIn(TODAY.isoformat(), counts)
        self.assertEqual(len(counts), ns.DAYS)

    def test_days_before_the_cap_are_unknown_not_zero(self):
        oldest = TODAY - timedelta(days=4)
        arts = [{"date": oldest.isoformat(), "title": "x"}, {"date": (TODAY - timedelta(days=1)).isoformat(), "title": "y"}]
        counts = ns.daily_counts(arts, True, TODAY)
        self.assertEqual(min(counts), (oldest + timedelta(days=1)).isoformat())   # the oldest, partial day is out too

    def test_too_little_normal_history_means_no_call(self):
        counts = {(TODAY - timedelta(days=i)).isoformat(): 5 for i in range(1, 6)}
        self.assertIsNone(ns.spike(counts))


class Spike(unittest.TestCase):
    def test_strength_follows_the_multiple(self):
        for normal, recent, want in ((2, 7, "low"), (2, 11, "medium"), (2, 21, "high")):
            found = ns.news_findings(news_for(normal, recent), SECTORS, fd.make)
            self.assertEqual(found[0]["strength"], want, (normal, recent))

    def test_a_busy_but_normal_company_is_not_a_finding(self):
        self.assertEqual(ns.news_findings(news_for(20, 22), SECTORS, fd.make), [])

    def test_needs_enough_articles(self):
        self.assertEqual(ns.news_findings(news_for(0, 3), SECTORS, fd.make), [])   # 9 articles, under 10

    def test_not_fetched_is_never_a_finding_or_no_news(self):
        self.assertEqual(ns.news_findings({"FORD": {"status": "not fetched"}}, SECTORS, fd.make), [])

    def test_finding_has_headlines_and_counts_keywords(self):
        n = news_for(1, 5)
        n["FORD"]["articles"][0]["title"] = "Ford faces lawsuit over recall"
        f = ns.news_findings(n, SECTORS, fd.make)[0]
        self.assertTrue(f["chart"]["headlines"])
        self.assertIn(["Headline words", "lawsuit 1, recall 1"], f["numbers"])


class RefreshOrder(unittest.TestCase):
    """Which companies get asked about, and when news stops for a check (no internet: fetch is replaced)."""

    def run_refresh(self, saved, answers):
        from unittest import mock
        asked = []

        def fake_fetch(t, say):
            asked.append(t)
            result = answers.get(t, [])
            if isinstance(result, Exception):
                raise result
            return result
        with mock.patch.object(ns, "fetch", fake_fetch), mock.patch.object(ns, "WAIT", 0):
            ns.refresh(saved, ["AAPL", "AMD", "MSFT"], say=lambda *_: None)
        return asked

    def test_a_company_that_just_failed_goes_last(self):
        saved = {"AMD": {"status": "not fetched", "tried": "2099-01-01T00:00:00+00:00"}}
        self.assertEqual(self.run_refresh(saved, {})[-1], "AMD")

    def test_one_failing_search_does_not_stop_the_others(self):
        asked = self.run_refresh({}, {"AAPL": RuntimeError("GDELT answered with text instead of data: too short")})
        self.assertEqual(asked, ["AAPL", "AMD", "MSFT"])

    def test_being_refused_stops_news_for_this_check(self):
        asked = self.run_refresh({}, {"AAPL": ns.Refused("GDELT kept refusing")})
        self.assertEqual(asked, ["AAPL"])

    def test_failure_keeps_the_reason_and_never_says_no_news(self):
        saved = {}
        self.run_refresh(saved, {"AAPL": RuntimeError("GDELT answered with text instead of data: too short")})
        self.assertEqual(saved["AAPL"]["status"], "not fetched")
        self.assertIn("too short", saved["AAPL"]["error"])



class RefreshProgress(unittest.TestCase):
    def test_says_each_company_and_saves_as_it_goes(self):
        from unittest import mock
        calls = {"n": 0}

        def fake_fetch(t, say):
            calls["n"] += 1
            if calls["n"] == 2:
                raise ns.Refused("GDELT kept refusing (HTTP 429, too many requests)")
            return []

        said, saves = [], []
        with mock.patch.object(ns, "fetch", fake_fetch), mock.patch.object(ns, "WAIT", 0):
            done, failed = ns.refresh({}, ["AAPL", "MSFT", "NVDA"], say=said.append, save=lambda: saves.append(1))
        self.assertEqual((done, failed), (1, 1))
        self.assertEqual(len(saves), 2)                 # saved after each company it tried, even the refused one
        self.assertTrue(any(line.startswith("  [1/3] ") and "0 articles" in line for line in said))
        self.assertTrue(any("not a bug" in line for line in said))   # stopped, and says why



if __name__ == "__main__":
    unittest.main()
