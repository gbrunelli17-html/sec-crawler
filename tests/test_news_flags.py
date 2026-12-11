"""Tests for findings/news_flags.py (the news finder). Made-up headlines and filings only."""
import unittest
from datetime import date

from findings import news_flags as nf
from findings.rules import make

SECTOR = {"X": "Tech"}


def news(articles, days, status="ok"):
    return {"X": {"status": status, "articles": articles, "daily": {d: 0 for d in days}}}


DAYS = [f"2026-12-{d:02d}" for d in range(1, 11)]


def eight_k(day="2026-12-05", items="8.01"):
    return {"ticker": "X", "form": "8-K", "date": day, "accession": "a1", "items": items, "link": "L"}


class NewsFlagsTest(unittest.TestCase):
    def test_copies_merge_into_one_story_with_every_outlet(self):
        n = news([{"title": "Acme wins big contract with army", "domain": "a.com", "url": "u1", "date": "2026-12-05"},
                  {"title": "Acme wins big army contract", "domain": "b.com", "url": "u2", "date": "2026-12-05"},
                  {"title": "Acme chief steps down", "domain": "c.com", "url": "u3", "date": "2026-12-05"}], DAYS)
        s = nf.stories("X", n, {})
        self.assertEqual(len(s), 2)
        big = next(x for x in s if len(x["links"]) == 2)
        self.assertEqual(big["outlets"], ["a.com", "b.com"])

    def test_finnhub_only_on_the_private_page(self):
        store = {"items": {"k": {"title": "Acme news", "source": "Finnhub source", "link": "f1", "published": "2026-12-05T10:00:00+00:00",
                                 "feed": "finnhub", "tickers": ["X"], "also": []}}}
        self.assertEqual(nf.stories("X", {}, store, private=False), [])
        self.assertEqual(len(nf.stories("X", {}, store, private=True)), 1)

    def test_a_finnhub_copy_of_a_gdelt_story_stays_private(self):
        # the store merges copies across feeds: a GDELT story can carry a Finnhub copy (older copies have no feed, only the link)
        store = {"items": {"k": {"title": "Acme news", "source": "Reuters", "link": "https://reuters.example/a", "published": "2026-12-05T10:00:00+00:00",
                                 "feed": "gdelt", "tickers": ["X"],
                                 "also": [{"source": "Yahoo", "link": "https://finnhub.io/api/news?id=1", "published": "2026-12-05T11:00:00+00:00"}]}}}
        public = nf.stories("X", {}, store, private=False)
        self.assertEqual(public[0]["links"], ["https://reuters.example/a"])
        self.assertEqual(len(nf.stories("X", {}, store, private=True)[0]["links"]), 2)

    def test_8k_with_no_story_is_flagged_when_coverage_is_known(self):
        found = nf.eight_k_without_coverage([eight_k()], news([], DAYS), {}, SECTOR, make, today=date(2026, 12, 11))
        self.assertEqual([f["rule"] for f in found], ["8k_no_coverage"])
        self.assertEqual(found[0]["strength"], "low")

    def test_unknown_coverage_says_nothing(self):
        self.assertEqual(nf.eight_k_without_coverage([eight_k()], news([], DAYS[5:]), {}, SECTOR, make, today=date(2026, 12, 11)), [])
        self.assertEqual(nf.eight_k_without_coverage([eight_k()], news([], DAYS, status="not fetched"), {}, SECTOR, make, today=date(2026, 12, 11)), [])
        self.assertEqual(nf.eight_k_without_coverage([eight_k("2026-12-09")], news([], DAYS), {}, SECTOR, make, today=date(2026, 12, 11)), [])

    def test_a_story_in_the_window_means_no_finding(self):
        n = news([{"title": "Acme files", "domain": "a.com", "url": "u", "date": "2026-12-06"}], DAYS)
        self.assertEqual(nf.eight_k_without_coverage([eight_k()], n, {}, SECTOR, make, today=date(2026, 12, 11)), [])

    def test_flagged_items_raise_to_medium(self):
        found = nf.eight_k_without_coverage([eight_k(items="2.05")], news([], DAYS), {}, SECTOR, make,
                                            today=date(2026, 12, 11), flagged_items={"2.05": "Layoffs"})
        self.assertEqual(found[0]["strength"], "medium")

    def test_spike_without_8k(self):
        daily = {d: 1 for d in DAYS[:7]} | {d: 20 for d in DAYS[7:]}
        n = {"X": {"status": "ok", "articles": [], "daily": daily}}
        self.assertEqual([f["rule"] for f in nf.spike_without_8k([], n, SECTOR, make)], ["coverage_no_8k"])
        self.assertEqual(nf.spike_without_8k([eight_k("2026-12-06")], n, SECTOR, make), [])

    def test_story_labels_nearby_filings(self):
        story = {"first": "2026-12-06"}
        labels = nf.near_filings(story, [eight_k("2026-12-05"), eight_k("2026-12-01")], "X")
        self.assertEqual([l["date"] for l in labels], ["2026-12-05"])


if __name__ == "__main__":
    unittest.main()
