"""Tests for PHONE_HOST: the server answers to a private Tailscale name only when .env names one. Made-up names."""
import http.client
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import server

NAME = "made-up-mac.tail0000.ts.net"


class PhoneHostTests(unittest.TestCase):
    def start(self, env):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        page = Path(folder.name) / "dashboard.html"
        page.write_text("<html>made-up</html>")
        with mock.patch.dict(os.environ, env):
            return int(server.start(page).rstrip("/").rsplit(":", 1)[1])

    def get(self, port, host):
        c = http.client.HTTPConnection("127.0.0.1", port)
        c.request("GET", "/", headers={"Host": host})
        code = c.getresponse().status
        c.close()
        return code

    def test_only_a_ts_net_name_is_accepted(self):
        self.assertEqual(server.TS_NAME.fullmatch(NAME) is not None, True)
        for bad in ("example.com", "evil.ts.net.example.com", "my mac.ts.net", ""):
            with mock.patch.dict(os.environ, {"PHONE_HOST": bad}):
                self.assertIsNone(server.phone_host(), bad)

    def test_refused_without_phone_host(self):
        port = self.start({"PHONE_HOST": ""})
        self.assertEqual(self.get(port, NAME), 403)
        self.assertEqual(self.get(port, f"127.0.0.1:{port}"), 200)

    def test_answered_with_phone_host(self):
        port = self.start({"PHONE_HOST": NAME})
        self.assertEqual(self.get(port, NAME), 200)
        self.assertEqual(self.get(port, "someone-else.example"), 403)
        # the Run buttons accept the https page on that name, still only with the token
        c = http.client.HTTPConnection("127.0.0.1", port)
        c.request("POST", "/api/run/check", headers={"Host": NAME, "Origin": f"https://{NAME}", "X-Run-Token": "wrong"})
        self.assertEqual(c.getresponse().status, 403)
        c.close()


if __name__ == "__main__":
    unittest.main()
