"""Tests for dashboard/terminal.py: the "Pixel terminal" layout (Settings > Layout). No data, no internet.

The layout is an extra choice next to Tabs and One long page, so the main thing to check is that it can't change
those two: every one of its CSS rules only applies when the page is in the terminal layout."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from dashboard import settings as ds
from dashboard import terminal as tm
from dashboard import controls, workspace


def setting_defaults():
    """SETTING_DEFAULTS from the head script, as {name: the default's text}."""
    block = ds.HEAD_JS.split("SETTING_DEFAULTS = {")[1].split("};")[0]
    block = re.sub(r"//.*", "", block)
    return dict(re.findall(r"(\w+):\s*(\{[^}]*\}|[^,\n]+)", block))


def selectors(css):
    """Every selector list in a stylesheet, with @media wrappers taken off (keyframes skipped)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"@keyframes[^{]*\{(?:[^{}]*\{[^}]*\})*\s*\}", "", css)
    out = []
    for m in re.finditer(r"([^{}]+)\{[^{}]*\}", re.sub(r"@media[^{]*\{", "", css)):
        sel = m.group(1).strip()
        if sel and not sel.startswith("@"):
            out.append(sel)
    return out


class SettingsTest(unittest.TestCase):
    def test_layout_offers_the_terminal(self):
        self.assertIn('data-v="terminal"', ds.PANEL_HTML)
        self.assertIn("Pixel terminal", ds.PANEL_HTML)
        # the two layouts that were there keep their names and the default stays Tabs
        self.assertIn('data-v="tabs"', ds.PANEL_HTML)
        self.assertIn('data-v="page"', ds.PANEL_HTML)
        self.assertEqual(setting_defaults()["layout"].strip(), '"tabs"')

    def test_new_settings_have_defaults(self):
        d = setting_defaults()
        self.assertEqual(d["termDock"].strip(), "true")          # the bottom dock starts open
        self.assertEqual(d["termDockTab"].strip(), '"tape"')     # showing the insider tape
        self.assertEqual(d["termSort"].strip(), '"rank"')        # watchlist: strongest findings first, like the Workspace
        panes = d["termPanes"]
        for key in ("l:", "r:", "h:", "lOff:", "rOff:"):
            self.assertIn(key, panes)


class ScopedCssTest(unittest.TestCase):
    def test_every_rule_only_applies_in_the_terminal_layout(self):
        sels = selectors(tm.CSS)
        self.assertTrue(sels)
        for sel in sels:
            for one in sel.split(","):
                with self.subTest(selector=one.strip()):
                    self.assertIn("data-layout=terminal", one.replace('"', ""))

    def test_dock_hidden_outside_the_terminal(self):
        # the dock and the resize handles exist in every layout's HTML, so the other layouts must hide them
        self.assertRegex(tm.CSS, r"html:not\(\[data-layout=terminal\]\) \.tm-dock[^{]*\{[^}]*display:none")
        self.assertRegex(tm.CSS, r"html:not\(\[data-layout=terminal\]\)[^{]*\.tm-grip[^{]*\{[^}]*display:none")


class MarkupTest(unittest.TestCase):
    def test_dock_has_the_tape_and_the_run_log(self):
        html = tm.render(public=False)
        for want in ('id="tmDock"', 'id="tmTape"', 'id="tmLog"', 'data-dock="tape"', 'data-dock="log"', 'id="tmDockX"'):
            self.assertIn(want, html)

    def test_public_dock_has_no_run_log(self):
        # the public copy can't run anything, so there's nothing to log
        html = tm.render(public=True)
        self.assertIn('id="tmTape"', html)
        self.assertNotIn('data-dock="log"', html)

    def test_every_looked_up_id_exists(self):
        html = tm.render(public=False) + workspace.render({"cos": [], "fd": {}, "kinds": {}}) + controls.PANEL_HTML + ds.PANEL_HTML
        ids = set(re.findall(r'\bid="([\w-]+)"', html))
        wanted_ids = set(re.findall(r'\bel\("([\w-]+)"\)', tm.JS))
        self.assertIn("tmDock", wanted_ids)
        for wanted in wanted_ids:
            with self.subTest(id=wanted):
                self.assertIn(wanted, ids)


@unittest.skipUnless(shutil.which("node"), "needs Node.js to check the script")
class ScriptParsesTest(unittest.TestCase):
    def test_terminal_script_parses(self):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
            fh.write(tm.JS)
        out = subprocess.run(["node", "--check", fh.name], capture_output=True, text=True)
        Path(fh.name).unlink()
        self.assertEqual(out.returncode, 0, out.stderr[-800:])


if __name__ == "__main__":
    unittest.main()
