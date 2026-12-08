"""Tests for adding and removing companies from the dashboard (watchlist.py + server.py). Made-up data only."""
import http.client
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import server
import watchlist

MADE_UP = """# a made-up watchlist
[Big tech]
AAA
BBB   # a note stays

[Banks]
CCC = Made Up Bank
"""


class EditTextTests(unittest.TestCase):
    def test_add_goes_to_the_end_of_its_sector(self):
        new = watchlist.add_ticker(MADE_UP, "ddd", "Big tech")
        self.assertEqual(watchlist.parse(new)[0]["Big tech"], ["AAA", "BBB", "DDD"])
        self.assertIn("BBB   # a note stays", new)   # notes and spacing kept

    def test_new_sector_and_news_name(self):
        new = watchlist.add_ticker(MADE_UP, "EEE", "Travel", "Made Up Air")
        sectors, names = watchlist.parse(new)
        self.assertEqual(sectors["Travel"], ["EEE"])
        self.assertEqual(names["EEE"], "Made Up Air")

    def test_remove_then_add_back(self):
        gone = watchlist.remove_ticker(MADE_UP, "ccc")
        self.assertNotIn("CCC", watchlist.parse(gone)[0].get("Banks", []))
        back = watchlist.add_ticker(gone, "CCC", "Banks", "Made Up Bank")
        self.assertEqual(watchlist.parse(back)[0]["Banks"], ["CCC"])

    def test_refusals(self):
        for args in (("AAA", "Banks"),             # already watched
                     ("<b>", "Banks"),             # not a ticker
                     ("FFF", "<script>"),          # not a plain sector name
                     ("FFF", "Banks", "a\nb")):    # a news name can't add lines
            with self.assertRaises(watchlist.WatchlistError, msg=args):
                watchlist.add_ticker(MADE_UP, *args)
        with self.assertRaises(watchlist.WatchlistError):
            watchlist.remove_ticker(MADE_UP, "ZZZ")
        with self.assertRaises(watchlist.WatchlistError):   # the list can't be emptied
            watchlist.remove_ticker(watchlist.remove_ticker(watchlist.remove_ticker(MADE_UP, "AAA"), "BBB"), "CCC")


class EditorServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        here = Path(cls.folder.name)
        (here / "dashboard.html").write_text("<html>made-up</html>")
        (here / "data").mkdir()
        (here / "data" / "tickers_cache.json").write_text(json.dumps({"AAA": 1, "BBB": 2, "CCC": 3, "DDD": 4}))
        cls.list = here / "watchlist.txt"
        cls.patches = [mock.patch.object(server, "HERE", here), mock.patch.object(server, "WATCHLIST", cls.list)]
        for p in cls.patches:
            p.start()
        cls.port = int(server.start(here / "dashboard.html").rstrip("/").rsplit(":", 1)[1])
        cls.origin = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.folder.cleanup()

    def setUp(self):
        self.list.write_text(MADE_UP)

    def call(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
        r = c.getresponse()
        out = r.read().decode()
        c.close()
        return r.status, out

    def headers(self):
        token = json.loads(self.call("GET", "/api/run")[1])["token"]
        return {"Origin": self.origin, "X-Run-Token": token, "Content-Type": "application/json"}

    def test_list_is_readable(self):
        code, body = self.call("GET", "/api/watchlist")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["sectors"]["Banks"], ["CCC"])

    def test_add_and_remove(self):
        code, body = self.call("POST", "/api/watchlist/add", {"ticker": "ddd", "sector": "Banks"}, self.headers())
        self.assertEqual(code, 200, body)
        self.assertEqual(watchlist.parse(self.list.read_text())[0]["Banks"], ["CCC", "DDD"])
        code, _ = self.call("POST", "/api/watchlist/remove", {"ticker": "AAA"}, self.headers())
        self.assertEqual(code, 200)
        self.assertNotIn("AAA", self.list.read_text())

    def test_unknown_to_the_sec_is_refused(self):
        code, body = self.call("POST", "/api/watchlist/add", {"ticker": "QQQZ", "sector": "Banks"}, self.headers())
        self.assertEqual(code, 409)
        self.assertIn("SEC", json.loads(body)["message"])
        self.assertEqual(self.list.read_text(), MADE_UP)   # unchanged

    def test_refused_without_token_or_from_another_site(self):
        good = self.headers()
        for headers in ({"Origin": self.origin},
                        {**good, "Origin": "https://evil.example"},
                        {**good, "X-Run-Token": "wrong"}):
            code, _ = self.call("POST", "/api/watchlist/add", {"ticker": "DDD", "sector": "Banks"}, headers)
            self.assertEqual(code, 403, headers)
        self.assertEqual(self.list.read_text(), MADE_UP)

    def test_bad_body_is_refused(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("POST", "/api/watchlist/add", body=b"not json", headers=self.headers())
        self.assertEqual(c.getresponse().status, 400)
        c.close()


if __name__ == "__main__":
    unittest.main()
