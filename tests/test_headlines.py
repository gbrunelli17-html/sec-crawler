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
                   h("New made-up story", "https://a.example/new", published="2026-12-01T00:00:00+00:00")])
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
                mock.patch("builtins.print"):
            sec_crawler.refresh_headlines()
            saved = json.loads((Path(d) / "h.json").read_text())
        self.assertEqual(saved["sources"]["Fed RSS"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
