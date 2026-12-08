"""The server sends the page squeezed (gzip) when the browser accepts it, and plain otherwise. Made-up page."""
import gzip
import http.client
import tempfile
import unittest
from pathlib import Path

import server


class PackedPageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.page = Path(folder.name) / "dashboard.html"
        self.page.write_text("<html>" + "made-up row " * 5000 + "</html>")
        self.port = int(server.start(self.page).rstrip("/").rsplit(":", 1)[1])

    def get(self, headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", "/", headers={"Host": f"127.0.0.1:{self.port}", **headers})
        r = c.getresponse()
        out = (r.getheader("Content-Encoding"), r.read())
        c.close()
        return out

    def test_packed_when_accepted(self):
        enc, body = self.get({"Accept-Encoding": "gzip, deflate"})
        self.assertEqual(enc, "gzip")
        self.assertEqual(gzip.decompress(body), self.page.read_bytes())
        self.assertLess(len(body), self.page.stat().st_size / 10)

    def test_plain_otherwise_and_fresh_after_a_change(self):
        enc, body = self.get({})
        self.assertIsNone(enc)
        self.assertEqual(body, self.page.read_bytes())
        self.page.write_text("<html>a new check</html>")
        self.assertEqual(gzip.decompress(self.get({"Accept-Encoding": "gzip"})[1]), b"<html>a new check</html>")


if __name__ == "__main__":
    unittest.main()
