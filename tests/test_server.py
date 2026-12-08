"""
Tests for the local server (server.py). Made-up dashboard and a made-up FRED answer; nothing goes to the internet.
"""

import http.client
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server

FAKE = {"status": "ok", "fetched": "2026-12-07T12:00:00", "series": {"DFF": {"name": "Fed funds rate"}}}


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.page = Path(cls.folder.name) / "dashboard.html"
        cls.page.write_text("<html>made-up dashboard</html>")
        (Path(cls.folder.name) / ".env").write_text("SECRET=made-up")   # must never be served
        cls.url = server.start(cls.page)
        cls.port = int(cls.url.rstrip("/").rsplit(":", 1)[1])

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def get(self, path):
        with urllib.request.urlopen(self.url.rstrip("/") + path) as r:
            return r.status, r.read().decode(), r.headers

    def test_only_this_computer(self):
        self.assertTrue(self.url.startswith("http://127.0.0.1:"))

    def test_dashboard_is_served(self):
        status, body, headers = self.get("/")
        self.assertEqual((status, body), (200, "<html>made-up dashboard</html>"))
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_other_files_are_not(self):
        for path in ("/.env", "/filings.json", "/../.env", "/server.py"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get(path)
            self.assertEqual(e.exception.code, 404, path)

    def test_other_sites_are_refused(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", "/api/economy", headers={"Host": "evil.example:80"})
        self.assertEqual(c.getresponse().status, 403)
        c.close()

    def test_economy_has_numbers_and_notice_but_no_key(self):
        server._held.update(at=0.0, data=None)
        with mock.patch.object(server.macro, "fetch", return_value=FAKE) as fetch:
            status, body, headers = self.get("/api/economy")
            self.get("/api/economy")   # asked again right away: answered from memory
        data = json.loads(body)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(data["series"]["DFF"]["name"], "Fed funds rate")
        self.assertIn("not endorsed or certified by the Federal Reserve Bank of St. Louis", data["notice"])
        self.assertNotIn("api_key", body)
        self.assertEqual(headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main()
