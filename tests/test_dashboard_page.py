"""
Checks on the dashboard page's own code (no data, no internet).

The page's script runs in the browser, where one slip (a name used twice, an element looked up that isn't
on the page) quietly stops everything after it. These tests catch those slips before a browser does.
"""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dashboard import settings as ds
from dashboard import view as findings_view
import sec_crawler

SOURCE = (ROOT / "sec_crawler.py").read_text() + (ROOT / "page.py").read_text()   # the page is built in page.py
from dashboard import tape, crawler, site
SITE_JS = (ROOT / "dashboard" / "static" / "site.js").read_text()
SCRIPTS = {"crawler": crawler.JS, "findings": findings_view.JS, "settings": ds.JS, "insider tape": tape.JS, "site": SITE_JS}
# every bit of HTML the page can contain, as written in the code (scripts make some elements too)
ALL_HTML = (site.TEMPLATE + crawler.CRAWL_HTML + crawler.READ_HTML + crawler.CARDS_HTML + crawler.FILINGS_HTML
            + ds.PANEL_HTML + ds.BUTTON_HTML + (ROOT / "dashboard" / "view.py").read_text() + "".join(SCRIPTS.values())
            + (ROOT / "dashboard" / "tape.py").read_text() + (ROOT / "dashboard" / "site_data.py").read_text())


def setting_names():
    """The settings that have a default, read from SETTING_DEFAULTS in the head script."""
    block = ds.HEAD_JS.split("SETTING_DEFAULTS = {")[1].split("};")[0]
    block = re.sub(r"//.*", "", block)   # comments aren't settings
    return set(re.findall(r"(\w+):", block))


class TemplateTests(unittest.TestCase):
    def test_every_placeholder_is_filled(self):
        """site.render fills each name it's handed; page.py must hand it every one the page has."""
        handed = set(re.findall(r'^\s*"([A-Z_]+)":', SOURCE, re.M)) | {"DESIGN_CSS", "DESIGN_JS", "LEGACY_TOKENS", "SITE_CSS", "SITE_JS"}
        for name in set(re.findall(r"__([A-Z_]+)__", site.TEMPLATE)) - {"VENDOR"}:
            with self.subTest(placeholder=name):
                self.assertIn(name, handed)
        for name in set(re.findall(r"__([A-Z_]+)__", crawler.JS + crawler.CRAWL_HTML + crawler.CARDS_HTML + crawler.FILINGS_HTML)):
            with self.subTest(crawler_placeholder=name):
                self.assertIn(f'"__{name}__"', SOURCE)

    def test_site_keys_dont_clash(self):
        """The site's own keys (1-5, h, t, j, k) are taken first; none may be a key another part already uses."""
        keys = re.search(r"const KEYS = \{(.*?)\};", SITE_JS).group(1)
        own = set(re.findall(r'"?(\w)"?:', keys)) | {"t", "j", "k"}
        others = set(re.findall(r'e\.key === "(\w)"', ds.JS + tape.JS + findings_view.JS))
        self.assertFalse(own & others - {"j", "k"}, own & others)

    def test_every_looked_up_id_exists(self):
        ids_on_page = set(re.findall(r'\bid="([\w-]+)"', ALL_HTML))
        for where, js in SCRIPTS.items():
            for wanted in set(re.findall(r'getElementById\("([\w-]+)"\)', js)):
                with self.subTest(script=where, id=wanted):
                    self.assertIn(wanted, ids_on_page)

    def test_every_setting_control_has_a_default(self):
        defaults = setting_names()
        for key in set(re.findall(r'data-key="(\w+)"', ds.PANEL_HTML)):
            with self.subTest(setting=key):
                self.assertIn(key, defaults)

    def test_presets_only_use_known_settings(self):
        defaults = setting_names()
        presets = ds.JS.split("const PRESETS = {")[1].split("};")[0]
        for key in set(re.findall(r"\b(\w+):", presets)) - {"full", "daily", "watch"}:
            with self.subTest(setting=key):
                self.assertIn(key, defaults)


@unittest.skipUnless(shutil.which("node"), "needs Node.js to check the script")
class ScriptParsesTests(unittest.TestCase):
    def test_page_script_parses(self):
        """Put the page's main script together the way write_dashboard does, then ask Node if it parses."""
        script = (crawler.JS.replace("__STAGE__", "[]").replace("__SPIDER_COLORS__", "{}")
                            .replace("__FINDINGS_JS__", findings_view.JS.replace("__FDOCS__", "{}") + tape.JS))
        head = ds.HEAD_JS.split("<script>", 1)[1].split("</script>", 1)[0]
        for name, code in {"crawler script": script, "settings script": ds.JS, "head script": head, "site script": SITE_JS}.items():
            with self.subTest(script=name), tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
                fh.write(code)
            out = subprocess.run(["node", "--check", fh.name], capture_output=True, text=True)
            Path(fh.name).unlink()
            self.assertEqual(out.returncode, 0, out.stderr[-800:])


if __name__ == "__main__":
    unittest.main()
