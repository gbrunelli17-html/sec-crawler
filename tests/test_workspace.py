"""Tests for dashboard/workspace.py: the data and markup of the Workspace view. Made-up companies, findings, prices."""
import json
import unittest

from dashboard import workspace as ws


def finding(t, rule, day, strength, text="Something happened."):
    return {"ticker": t, "sector": "Big tech", "rule": rule, "date": day, "strength": strength, "text": text,
            "numbers": [["Value", "$1.0M"]], "link": "https://www.sec.gov/x", "strength_why": "rule says so"}


COMPANIES = {"AAA": {"name": "Aaa Corp"}, "BBB": {"name": "Bbb Inc"}, "CCC": {"name": "Ccc Co"}, "DDD": {"name": "Ddd Ltd"}}
SECTOR_OF = {t: "Big tech" for t in COMPANIES}
FOUND = [finding("CCC", "large_sale", "2026-11-01", "high"), finding("CCC", "margins", "2026-11-20", "low"),
         finding("CCC", "first_buy", "2026-11-10", "high"), finding("BBB", "margins", "2026-10-01", "medium")]
PRICES = {"closes": {"CCC": {"2026-12-01": {"c": 10.0, "pc": 9.0, "o": 9.5, "h": 10.5, "l": 9.1, "src": "tiingo"},
                             "2026-12-03": {"c": 11.0, "pc": 10.5, "o": None, "h": None, "l": None, "src": "finnhub"},
                             "2026-11-30": {"c": 9.0, "pc": 8.0, "o": 8.5, "h": 9.2, "l": 8.4, "src": "tiingo", "split": 2.0}}}}


class PayloadTest(unittest.TestCase):
    def setUp(self):
        self.p = ws.payload(FOUND, {}, COMPANIES, SECTOR_OF, PRICES, public=False)

    def test_watchlist_order_ranked_then_rest(self):
        self.assertEqual([c["t"] for c in self.p["cos"]], ["CCC", "BBB", "AAA", "DDD"])
        ccc = self.p["cos"][0]
        self.assertEqual((ccc["name"], ccc["sector"], ccc["high"], ccc["low"]), ("Ccc Co", "Big tech", 2, 1))

    def test_findings_strongest_then_newest(self):
        self.assertEqual([(f["s"], f["d"]) for f in self.p["fd"]["CCC"]],
                         [("high", "2026-11-10"), ("high", "2026-11-01"), ("low", "2026-11-20")])
        f = self.p["fd"]["CCC"][0]
        self.assertEqual((f["rule"], f["link"], f["why"]), ("first_buy", "https://www.sec.gov/x", "rule says so"))
        self.assertTrue(f["title"])   # the plain name of the rule, for people

    def test_prices_oldest_first_with_gaps_kept(self):
        px = self.p["px"]["CCC"]
        self.assertEqual(px["d"], ["2026-11-30", "2026-12-01", "2026-12-03"])   # Dec 2 was never saved: not made up
        self.assertEqual(px["c"], [9.0, 10.0, 11.0])
        self.assertEqual(px["split"], {"2026-11-30": 2.0})

    def test_missing_ohl_is_null(self):
        px = self.p["px"]["CCC"]
        self.assertEqual((px["o"][2], px["h"][2], px["l"][2]), (None, None, None))

    def test_public_has_no_prices(self):
        p = ws.payload(FOUND, {}, COMPANIES, SECTOR_OF, PRICES, public=True)
        self.assertNotIn("px", p)
        text = json.dumps(p).lower()
        self.assertNotIn("tiingo", text)
        self.assertNotIn("finnhub", text)


class RenderTest(unittest.TestCase):
    def test_render_has_data_and_columns(self):
        out = ws.render(ws.payload(FOUND, {}, COMPANIES, SECTOR_OF, PRICES, public=False))
        self.assertIn('id="workspace"', out)
        for part in ('class="ws-list"', 'id="wsChart"', 'class="ws-rail"', 'id="wsPanels"'):
            self.assertIn(part, out)
        data = out.split('id="wsData">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data)["cos"][0]["t"], "CCC")

    def test_data_cannot_close_the_script_tag(self):
        found = [finding("CCC", "margins", "2026-11-20", "low", text="a </script><b>x")]
        out = ws.render(ws.payload(found, {}, COMPANIES, SECTOR_OF, {}, public=False))
        data = out.split('id="wsData">')[1].split("</script>")[0]
        self.assertIn("a <\\/script>", data)


HEADLINES = {"items": {
    "a": {"title": "Ccc wins a contract", "source": "Wire", "link": "https://example.com/a", "published": "2026-12-05T10:00:00+00:00",
          "feed": "finnhub", "tickers": ["CCC"]},
    "b": {"title": "Ccc named in Fed order", "source": "Federal Reserve Board", "link": "https://www.federalreserve.gov/b",
          "published": "2026-12-06T10:00:00+00:00", "feed": "fed_rss", "tickers": ["CCC"]},
    "c": {"title": "Unrelated", "source": "Wire", "link": "https://example.com/c", "published": "2026-12-06T10:00:00+00:00",
          "feed": "finnhub", "tickers": []}}}
PAPER = [{"made_at": "2026-12-09T03:16:51+00:00", "ticker": "CCC", "basis_day": "2026-12-08", "basis_close": 11.0,
          "last_move": "up", "call": "up", "horizons": [1, 5], "reasons": [{"rule": "first_buy", "date": "2026-11-10", "way": "up", "link": ""}],
          "rules_version": 1}]


class TabsDataTest(unittest.TestCase):
    def test_headlines_per_company_newest_first(self):
        p = ws.payload(FOUND, {}, COMPANIES, SECTOR_OF, PRICES, public=False, headlines=HEADLINES)
        self.assertEqual([h["title"] for h in p["hl"]["CCC"]], ["Ccc named in Fed order", "Ccc wins a contract"])
        self.assertNotIn("AAA", p["hl"])

    def test_public_headlines_drop_finnhub(self):
        p = ws.payload(FOUND, {}, COMPANIES, SECTOR_OF, {}, public=True, headlines=HEADLINES)
        self.assertEqual([h["title"] for h in p["hl"].get("CCC", [])], [])   # company tags are dropped in public too
        self.assertNotIn("finnhub", json.dumps(p).lower())

    def test_paper_calls_private_only(self):
        p = ws.payload(FOUND, {}, COMPANIES, SECTOR_OF, PRICES, public=False, paper=PAPER)
        self.assertEqual(p["pp"]["CCC"][0]["call"], "up")
        self.assertEqual(p["pp"]["CCC"][0]["basis_day"], "2026-12-08")
        self.assertNotIn("pp", ws.payload(FOUND, {}, COMPANIES, SECTOR_OF, {}, public=True, paper=PAPER))


    def test_shared_js_has_no_paper_code(self):
        """The Workspace's JS ships on the public copy too; the Paper tab lives only in PAPER_JS (private)."""
        self.assertNotIn("paper calls", ws.JS.lower())
        self.assertNotIn("Paper calls", ws.JS)
        self.assertIn("wsPaperBox", ws.PAPER_JS)


class DeepDiveTabsTest(unittest.TestCase):
    def test_every_block_names_its_tab(self):
        from dashboard import view
        for h4, tab in [("Signal timeline", "overview"), ("Revenue <small>by quarter</small>", "numbers"),
                        ("Free cash flow", "numbers"), ("Among all large companies", "numbers"), ("5%+ owners", "owners"),
                        ("Big funds (13F)", "owners"), ("Insider buys and sales", "insiders"), ("News", "news"),
                        ("Off-exchange short volume", "shorts"), ("Short interest", "shorts"), ("Recent filings", "filings"),
                        ("Its findings", "findings"), ("Something new", "overview")]:
            out = view.ws_tag(f'<div class="dd-b"><h4>{h4}</h4><p>x</p></div>')
            self.assertIn(f'data-ws="{tab}"', out, h4)


class VendorTest(unittest.TestCase):
    def test_vendor_inlines_uplot_with_its_licence_line(self):
        out = ws.vendor()
        self.assertIn("MIT licence", out)
        self.assertIn("uPlot", out)
        self.assertNotIn("</script>", out[:-len("</script>\n")])   # only the closing tag of its own script


if __name__ == "__main__":
    unittest.main()
