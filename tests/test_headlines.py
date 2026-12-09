"""The headline store (merging copies of one story) and the Fed RSS parser. Made-up headlines only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sources import fed_rss, headlines as hl


def h(title, link, published="2026-12-01T12:00:00+00:00", source="Made-up Wire", **tags):
    return {"title": title, "link": link, "published": published, "source": source, "feed": "test", **tags}


class StoreTests(unittest.TestCase):
    def test_publisher_tail_and_small_words_ignored(self):
        self.assertEqual(hl.words("The Made-Up Co. Cuts Jobs - Example News"), {"made", "up", "co", "cuts", "jobs"})

    def test_one_story_on_many_sites_counts_once(self):
        s = {}
        got = hl.add(s, [h("Made Up Corp agrees to buy Other Co", "https://a.example/1", tickers=["MADE"]),
                         h("Made Up Corp agrees to buy Other Co - B Paper", "https://b.example/2", source="B Paper",
                           published="2026-12-01T09:00:00+00:00", commodities=["oil"]),
                         h("Made Up Corp agrees to buy Other Co", "https://c.example/3", published="2026-12-05T12:00:00+00:00"),
                         h("Rain expected across the made-up valley", "https://d.example/4")], seen_at="2026-12-01T13:00:00+00:00")
        self.assertEqual(got, (3, 1))   # the 4-days-later copy is outside DUP_HOURS: its own story
        story = next(i for i in s["items"].values() if i["link"] == "https://a.example/1")
        self.assertEqual([a["source"] for a in story["also"]], ["B Paper"])
        self.assertEqual(story["published"], "2026-12-01T09:00:00+00:00")   # earliest copy
        self.assertEqual((story["tickers"], story["commodities"], story["first_seen"]), (["MADE"], ["oil"], "2026-12-01T13:00:00+00:00"))
        self.assertEqual(hl.add(s, [h("Anything", "https://b.example/2")]), (0, 0))   # a link already saved is skipped

    def test_prune_drops_old(self):
        s = {}
        hl.add(s, [h("Old made-up story", "https://a.example/old", published="2026-01-01T00:00:00+00:00"),
                   h("New made-up story", "https://a.example/new", published="2026-12-01T00:00:00+00:00")],
               today=hl.when("2026-02-01T00:00:00+00:00"))
        hl.prune(s, today=hl.when("2026-12-08T00:00:00+00:00"))
        self.assertEqual([i["title"] for i in s["items"].values()], ["New made-up story"])


FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Made-up</title>
<item><title>Made-up Board announces something</title><link>https://www.federalreserve.gov/x.htm</link>
<category>Monetary Policy</category><pubDate>Tue, 24 Nov 2026 19:00:00 GMT</pubDate></item>
<item><title></title><link>https://www.federalreserve.gov/empty.htm</link><pubDate>Tue, 24 Nov 2026 19:00:00 GMT</pubDate></item>
</channel></rss>"""


class FedTests(unittest.TestCase):
    def test_parse(self):
        got = fed_rss.parse(FEED, "Press release")
        self.assertEqual(len(got), 1)   # the item without a title is skipped
        self.assertEqual(got[0]["published"], "2026-11-24T19:00:00+00:00")
        self.assertEqual(got[0]["topics"], ["Federal Reserve", "Press release", "Monetary Policy"])

    def test_a_down_source_is_noted_and_the_check_goes_on(self):
        import sec_crawler
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(sec_crawler, "HEADLINES_FILE", Path(d) / "h.json"), \
                mock.patch.object(sec_crawler.fed_rss, "fetch", side_effect=OSError("made-up outage")), \
                mock.patch.object(sec_crawler.gdelt_topics, "fetch", return_value=[]), \
                mock.patch.object(sec_crawler.finnhub_news, "fetch", side_effect=KeyError("key missing")), \
                mock.patch("builtins.print"):
            sec_crawler.refresh_headlines()
            saved = json.loads((Path(d) / "h.json").read_text())
        self.assertEqual(saved["sources"]["Fed RSS"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()


class GdeltTopicTests(unittest.TestCase):
    def test_seendate_kept_as_gdelt_time_and_stops_at_refusal(self):
        from sources import gdelt_topics, news
        calls = []

        def fake(q, span, n, say):
            calls.append(q)
            if len(calls) == 2:
                raise news.Refused("made-up 429")
            return [{"title": "Made-up oil story", "domain": "a.example", "url": "https://a.example/oil", "seendate": "20261208T153000Z"},
                    {"title": "No date", "domain": "a.example", "url": "https://a.example/x"}]
        got = gdelt_topics.fetch(say=lambda *_: None, sleep=lambda s: None, search=fake)
        self.assertEqual(len(calls), 2)   # stopped after the refusal
        self.assertEqual(got[0]["published"], "2026-12-08T15:30:00+00:00")
        self.assertEqual(got[0]["published_note"], "GDELT first saw it")
        self.assertEqual(got[0]["commodities"], ["crude oil"])
        self.assertEqual(len(got), 1)   # the article without a date is skipped

    def test_refused_with_nothing_raises(self):
        from sources import gdelt_topics, news
        def fake(*a):
            raise news.Refused("made-up 429")
        with self.assertRaises(news.Refused):
            gdelt_topics.fetch(say=lambda *_: None, sleep=lambda s: None, search=fake)


class TooOldTests(unittest.TestCase):
    def test_too_old_never_added(self):
        s = {}
        got = hl.add(s, [h("Old made-up story", "https://a.example/old", published="2026-01-01T00:00:00+00:00")],
                     today=hl.when("2026-12-08T00:00:00+00:00"))
        self.assertEqual(got, (0, 0))


class Reply:
    def __init__(self, code, payload=None):
        self.status_code, self.payload = code, payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(str(self.status_code))


class FinnhubTests(unittest.TestCase):
    ITEMS = [{"datetime": 1765200000, "headline": "Made Up Corp and Other Co sign deal", "source": "Made-up Wire",
              "url": "https://a.example/deal", "related": "MADE,OTHR,NOTWATCHED", "summary": "article text, never saved"},
             {"headline": "no time", "url": "https://a.example/x"}]

    def test_fields_tickers_and_no_summary(self):
        from sources import finnhub_news as fh
        got = fh.to_headlines(self.ITEMS, "MADE", ["MADE", "OTHR"])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["tickers"], ["MADE", "OTHR"])
        self.assertEqual(got[0]["published"], "2025-12-08T13:20:00+00:00")
        self.assertNotIn("summary", got[0])
        self.assertNotIn("article text", repr(got))

    def test_no_key_and_429(self):
        from sources import finnhub_news as fh
        with self.assertRaises(KeyError):
            fh.fetch(["MADE"], key="")
        with self.assertRaises(fh.Refused):
            fh.fetch(["MADE"], key="x", get=lambda p: Reply(429), sleep=lambda s: None)
        replies = iter([Reply(200, self.ITEMS), Reply(429)])
        got = fh.fetch(["MADE", "OTHR", "THIRD"], key="x", get=lambda p: next(replies), sleep=lambda s: None, say=lambda *_: None)
        self.assertEqual(len(got), 1)   # kept what came before the 429

    def test_public_check_catches_finnhub(self):
        import check_public
        self.assertTrue(any("Finnhub" in p for p in check_public.problems('<a data-feed="finnhub">', {})))


class GdeltTagTests(unittest.TestCase):
    def test_commodity_tag_only_when_the_title_names_it(self):
        from sources import gdelt_topics as gt
        arts = [{"title": "Made-up refiners buy more crude", "url": "https://a.example/1", "domain": "a.example", "seendate": "20261208T000000Z"},
                {"title": "Made-up stocks open higher", "url": "https://a.example/2", "domain": "a.example", "seendate": "20261208T000000Z"}]
        got = gt.to_headlines(arts, {"commodities": ["crude oil"]})
        self.assertEqual([g["commodities"] for g in got], [["crude oil"], []])


class FinnhubKeepTest(unittest.TestCase):
    """Finnhub sends ~1,000 headlines a day, so its are kept 14 days, others 60 (made-up headlines)."""
    def test_finnhub_dropped_after_14_days_others_kept(self):
        from datetime import datetime, timezone
        from sources import headlines as hs
        today = datetime(2026, 12, 20, tzinfo=timezone.utc)
        store = {"items": {
            "f": {"title": "Old company story", "link": "https://a/1", "published": "2026-12-01T00:00:00+00:00", "feed": "finnhub"},
            "g": {"title": "Old oil story", "link": "https://a/2", "published": "2026-12-01T00:00:00+00:00", "feed": "gdelt"}}}
        hs.prune(store, today)
        self.assertEqual(list(store["items"]), ["g"])
        added, _ = hs.add(store, [{"title": "Another old company story", "source": "x", "link": "https://a/3",
                                   "published": "2026-12-02T00:00:00+00:00", "feed": "finnhub"}], today=today)
        self.assertEqual(added, 0)   # prune() would only drop it again
