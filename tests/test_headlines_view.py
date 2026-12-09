"""Tests for dashboard/headlines_view.py: the oil-and-gas tiles and the headline list on Big picture.
Made-up headlines and numbers only."""
import unittest
from datetime import datetime, timezone

from dashboard import headlines_view as hv

NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)


def head(title, feed="gdelt", published="2026-12-07T10:00:00+00:00", link=None, **tags):
    return {"title": title, "source": "example.com", "link": link or f"https://example.com/{abs(hash(title))}",
            "published": published, "feed": feed, "tickers": tags.get("tickers", []),
            "commodities": tags.get("commodities", []), "topics": tags.get("topics", []), "also": tags.get("also", [])}


class EnergyTest(unittest.TestCase):
    def series(self, points, sid="PET.RWTC.D", units="$/BBL"):
        return {"status": {"status": "ok"}, "series": {"wti": {"id": sid, "what": "WTI", "units": units, "points": points}}}

    def test_key_missing_says_so_and_shows_no_numbers(self):
        out = hv.energy_panel({"status": {"status": "key missing", "detail": "x"}})
        self.assertIn("EIA_API_KEY", out)
        self.assertNotIn("hl-tile", out)

    def test_nothing_saved(self):
        self.assertIn("aren&#39;t saved yet", hv.energy_panel({}))

    def test_change_over_a_week_and_a_year(self):
        pts = [["2026-12-04", 60.0], ["2026-12-01", 61.0], ["2026-11-27", 50.0], ["2025-12-01", 40.0]]
        self.assertEqual(hv.change_since(pts, 7)[:2], (10.0, 20.0))   # Nov 27 is the first point 7+ days back
        self.assertEqual(hv.change_since(pts, 365)[0], 20.0)
        self.assertIsNone(hv.change_since(pts[:2], 7))   # no point far enough back: no made-up change

    def test_tile_shows_latest_and_credits_eia(self):
        out = hv.energy_panel(self.series([["2026-12-04", 62.5], ["2026-12-03", 62.0], ["2026-11-20", 60.0]]))
        self.assertIn("62.50", out)
        self.assertIn("Dec 4, 2026", out)
        self.assertIn("U.S. Energy Information Administration", out)
        self.assertIn("not enough history saved", out)   # no point a year back
        self.assertIn("<svg", out)

    def test_weekly_stocks_as_whole_numbers(self):
        out = hv.energy_panel(self.series([["2026-12-04", 430123.0], ["2026-11-27", 431000.0]], "PET.WCESTUS1.W", "MBBL"))
        self.assertIn("430,123", out)
        self.assertIn("Week of Dec 4, 2026", out)

    def test_never_says_why(self):
        out = hv.energy_panel(self.series([["2026-12-04", 62.5], ["2026-11-20", 60.0]]))
        for word in ("because", "due to", "driven by", "will "):
            self.assertNotIn(word, out.lower())


class HeadlinesTest(unittest.TestCase):
    def store(self):
        return {"items": {
            "a": head("Fed holds rates", feed="fed_rss", topics=["Federal Reserve", "Press release"]),
            "b": head("Oil climbs on supply worries", commodities=["crude oil"], published="2026-12-08T09:00:00+00:00"),
            "c": head("AAPL launches thing", feed="finnhub", link="https://finnhub.io/api/news?id=1", tickers=["AAPL"]),
            "d": head("Old story", published="2026-10-01T00:00:00+00:00"),
            "e": head("Markets mixed", tickers=["MSFT"], also=[{"source": "fh", "link": "https://finnhub.io/api/news?id=2"},
                                                               {"source": "other.com", "link": "https://other.com/x"}]),
        }, "sources": {"Fed RSS": {"status": "ok"}, "Finnhub": {"status": "key missing", "detail": "add the key"}}}

    def test_newest_first_and_old_ones_left_out(self):
        titles = [h["title"] for _, h in hv.pick(self.store(), now=NOW)]
        self.assertEqual(titles[0], "Oil climbs on supply worries")
        self.assertNotIn("Old story", titles)

    def test_filter_buttons_and_kinds(self):
        out = hv.headlines_panel(self.store(), now=NOW)
        self.assertIn('data-f="fed"', out)
        self.assertIn('data-f="oil"', out)
        self.assertNotIn('data-f="gas"', out)   # no gas headlines, so no empty button
        self.assertIn('data-k="oil"', out)
        self.assertIn('data-deep data-t="AAPL"', out)   # company tags open the deep dive

    def test_public_copy_has_no_finnhub_anything(self):
        out = hv.headlines_panel(self.store(), public=True, now=NOW)
        self.assertNotIn("finnhub", out.lower())
        self.assertNotIn("AAPL launches", out)
        self.assertNotIn("data-deep", out)   # company tags come only from Finnhub
        self.assertIn("other.com", out)      # the other copy of a story stays

    def test_private_copy_shows_source_status(self):
        out = hv.headlines_panel(self.store(), now=NOW)
        self.assertIn("Finnhub: key missing", out)

    def test_empty_store_says_not_fetched_not_no_news(self):
        out = hv.headlines_panel({}, now=NOW)
        self.assertIn("fill in over several checks", out)

    def test_titles_are_escaped_and_tidied(self):
        for raw, shown in [("rises by 15 % to USD 120 . 3 billion", "rises by 15% to USD 120.3 billion"),
                           ("Canadian and U . S . stock markets in late - morning trading", "Canadian and U.S. stock markets in late-morning trading"),
                           ("Hits 2 - Year Low ?", "Hits 2-Year Low?"), ("Oil rises - Reuters", "Oil rises - Reuters")]:
            self.assertEqual(hv.tidy(raw), shown)
        s = {"items": {"x": head("<b>Oil</b> , gas up", commodities=["crude oil"])}}
        out = hv.headlines_panel(s, now=NOW)
        self.assertIn("&lt;b&gt;Oil&lt;/b&gt;, gas up", out)


if __name__ == "__main__":
    unittest.main()
