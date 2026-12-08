"""
Tests for the Big picture tab (dashboard/big_picture.py) and the Run buttons' server side (server.py's Runner).
Made-up findings and filings only; the run tests start a made-up stand-in for sec_crawler.py in a temporary folder.
"""

import http.client
import json
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server
from dashboard import big_picture as bp

TODAY = date.today()


def finding(ticker, strength, days_ago=1, rule="large_sale", sector="Tech"):
    return {"ticker": ticker, "sector": sector, "strength": strength, "rule": rule,
            "date": (TODAY - timedelta(days=days_ago)).isoformat(), "text": f"{ticker} made-up finding.",
            "link": f"https://example.test/{ticker}"}


class BigPictureTests(unittest.TestCase):
    def test_order_is_lined_up_then_high_then_medium(self):
        found = [finding("AAA", "high"), finding("AAA", "high"), finding("BBB", "medium"),
                 finding("CCC", "low"), finding("DDD", "high")]
        conv = {"CCC": {"kinds": ["Insider trades", "Financials"], "independent": 2, "start": "2026-11-01", "end": "2026-11-20"}}
        order = [p["ticker"] for p in bp.ranked_companies(found, conv)]
        self.assertEqual(order, ["CCC", "AAA", "DDD", "BBB"])

    def test_lead_finding_is_strongest_then_newest(self):
        found = [finding("AAA", "medium", 1), finding("AAA", "high", 9), finding("AAA", "high", 3)]
        lead = bp.ranked_companies(found, {})[0]["lead"]
        self.assertEqual((lead["strength"], lead["date"]), ("high", (TODAY - timedelta(days=3)).isoformat()))

    def test_kinds_count_by_their_own_date(self):
        found = [finding("A", "low", 2, "x"), finding("B", "low", 10, "x"), finding("C", "low", 40, "x"), finding("D", "low", 90, "y")]
        html = bp.kinds_coming_up(found, TODAY)
        self.assertIn(">2</td>", html)      # two in the last 30 days
        self.assertIn(">1</td>", html)      # one in the 30 before
        self.assertNotIn(">y<", html)       # older than 60 days: left out

    def test_sector_without_median_is_named_not_drawn(self):
        stats = {"Tech": {"median": 12.0, "growth": {"AAA": 12.0, "BBB": 5.0, "CCC": 20.0}, "missing": [], "skipped": ""},
                 "Banks": {"median": None, "growth": {"BAC": 3.0}, "missing": ["JPM"], "skipped": "only 1 of 2"}}
        html = bp.sector_growth(stats, ["Tech", "Banks"])
        self.assertIn("+12.0%", html)
        self.assertIn("No median for Banks (only 1 of 2)", html)

    def test_page_says_what_happened_not_what_to_do(self):
        html = bp.render([finding("AAA", "high")], {}, [], {"AAA": "Tech"}, ["Tech"])
        self.assertIn("not what will\n      happen or what to do", html)
        for word in ("buy now", "sell now", "will rise", "will fall", "recommend"):
            self.assertNotIn(word, html.lower())

    def test_empty_data_still_draws(self):
        html = bp.render([], {}, [], {"AAA": "Tech"}, ["Tech"])
        self.assertIn("No findings yet", html)


# stands in for sec_crawler.py: answers the same flags the Run buttons use
class NoRepeatedIdsTests(unittest.TestCase):
    def test_new_parts_dont_reuse_an_id_from_the_page(self):
        # a repeated id breaks getElementById for one of the two (the Run button once clashed with "Read a document")
        import re
        from dashboard import controls, settings, template
        parts = [template.PAGE if hasattr(template, "PAGE") else "".join(v for v in vars(template).values() if isinstance(v, str)),
                 settings.PANEL_HTML, settings.BUTTON_HTML, controls.PANEL_HTML, controls.BUTTON_HTML,
                 bp.render([finding("AAA", "high")], {}, [], {"AAA": "Tech"}, ["Tech"])]
        ids = [i for part in parts for i in re.findall(r'\bid="([^"$]+)"', part)]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        self.assertEqual(repeated, [])


FAKE_CRAWLER = """import sys, time
flag = sys.argv[1]
if flag == "--daily": print("made-up check"); print("done")
elif flag == "--news": time.sleep(30)
elif flag == "--rebuild": print("rebuilt")
"""


class RunButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        page = Path(cls.folder.name) / "dashboard.html"
        page.write_text("<html>made-up</html>")
        # run python itself with a made-up script instead of sec_crawler.py
        cls.patches = [mock.patch.object(server, "HERE", Path(cls.folder.name))]
        for p in cls.patches:
            p.start()
        (Path(cls.folder.name) / "sec_crawler.py").write_text(FAKE_CRAWLER)   # a made-up crawler in a temp folder
        cls.url = server.start(page)
        cls.port = int(cls.url.rstrip("/").rsplit(":", 1)[1])
        cls.origin = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.folder.cleanup()

    def call(self, method, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        body = r.read().decode()
        c.close()
        return r.status, body

    def status(self):
        return json.loads(self.call("GET", "/api/run")[1])

    def wait_idle(self):
        for _ in range(100):
            s = self.status()
            if not s["running"]:
                return s
            time.sleep(0.05)
        self.fail("job didn't finish")

    def test_refused_without_token_or_from_another_site(self):
        token = self.status()["token"]
        for headers in ({"Origin": self.origin},                                     # no token
                        {"Origin": "https://evil.example", "X-Run-Token": token},     # another website
                        {"X-Run-Token": token},                                       # no origin at all
                        {"Origin": self.origin, "X-Run-Token": "wrong"}):
            self.assertEqual(self.call("POST", "/api/run/check", headers)[0], 403, headers)

    def test_a_job_runs_and_its_output_is_shown(self):
        self.wait_idle()
        h = {"Origin": self.origin, "X-Run-Token": self.status()["token"]}
        self.assertEqual(self.call("POST", "/api/run/rebuild", h)[0], 200)
        s = self.wait_idle()
        self.assertEqual(s["last"]["job"], "rebuild")
        self.assertTrue(s["last"]["ok"])

    def test_one_job_at_a_time_and_stop(self):
        self.wait_idle()
        h = {"Origin": self.origin, "X-Run-Token": self.status()["token"]}
        self.assertEqual(self.call("POST", "/api/run/news", h)[0], 200)
        self.assertEqual(self.call("POST", "/api/run/check", h)[0], 409)    # already running
        self.assertEqual(self.call("POST", "/api/run/stop", h)[0], 200)
        s = self.wait_idle()
        self.assertFalse(s["last"]["ok"])                                    # stopped, not finished

    def test_keep_checking_interval_only_takes_the_offered_choices(self):
        runner = server.Runner(5)
        runner.set_loop(False, 15)
        self.assertEqual(runner.every, 15)
        h = {"Origin": self.origin, "X-Run-Token": self.status()["token"]}
        self.assertEqual(self.call("POST", "/api/run/loop-off?every=1", h)[0], 200)   # 1 minute isn't offered
        self.assertEqual(self.status()["every"], 5)
        self.assertEqual(self.call("POST", "/api/run/loop-off?every=30", h)[0], 200)
        self.assertEqual(self.status()["every"], 30)
        self.call("POST", "/api/run/loop-off?every=5", h)

    def test_page_data_has_every_company_and_a_key_per_finding(self):
        import json as _json
        data = _json.loads(bp.page_data([finding("AAA", "high", 2)], {}, {"AAA": "Tech", "BBB": "Banks"}).replace("<\\/", "</"))
        self.assertEqual(sorted(data["companies"]), ["AAA", "BBB"])
        self.assertEqual(data["companies"]["BBB"]["high"], 0)
        self.assertEqual(data["findings"][0]["k"], f"AAA|large_sale|{(TODAY - timedelta(days=2)).isoformat()}")

    def test_unknown_action_is_not_found(self):
        h = {"Origin": self.origin, "X-Run-Token": self.status()["token"]}
        self.assertEqual(self.call("POST", "/api/run/rm-rf", h)[0], 404)


if __name__ == "__main__":
    unittest.main()
