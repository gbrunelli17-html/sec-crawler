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
        ids = set(re.findall(r'\bid="([\w-]+)"', html)) | set(re.findall(r'\.id = "([\w-]+)"', tm.JS))   # some the script makes
        wanted_ids = set(re.findall(r'\bel\("([\w-]+)"\)', tm.JS))
        self.assertIn("tmDock", wanted_ids)
        for wanted in wanted_ids:
            with self.subTest(id=wanted):
                self.assertIn(wanted, ids)


# ---- phase 2: the chart pane's data (fundamentals and markers), made-up filings ----
def q(*pairs):
    return [[d, v, False] for d, v in pairs]


HISTORY = {"series": {"Revenue": q(("2026-03-31", 10e9), ("2026-06-30", 12e9)),
                      "Operating income": q(("2026-03-31", 2e9), ("2026-06-30", 3e9)),
                      "Net income": q(("2026-03-31", 1.5e9), ("2026-06-30", 2.5e9)),
                      "Operating cash flow": q(("2026-03-31", 4e9), ("2026-06-30", 5e9)),
                      "Capital spending": q(("2026-06-30", 1e9))}}
COS = {"AAA": {"name": "Aaa", "history": HISTORY}, "BNK": {"name": "Bank", "history": HISTORY}, "NEW": {"name": "New"}}
SECTORS = {"AAA": "Big tech", "BNK": "Banks", "NEW": "Big tech"}
FILINGS = [
    {"ticker": "AAA", "form": "4", "date": "2026-07-02", "link": "https://www.sec.gov/f4a",
     "insider": {"owner": "Doe Jane", "role": "CEO", "plan_10b5_1": True, "txs": [
         {"code": "S", "date": "2026-07-01", "shares": 1000, "value": 50000, "direct": "D", "owned_after": 9000}]}},
    {"ticker": "AAA", "form": "4", "date": "2026-08-02", "link": "https://www.sec.gov/f4b",
     "insider": {"owner": "Roe Rich", "role": "Director", "txs": [
         {"code": "P", "date": "2026-08-01", "shares": 200, "value": 9000, "direct": "D", "owned_after": 1200}]}},
    {"ticker": "AAA", "form": "144", "date": "2026-09-03", "link": "https://www.sec.gov/144",
     "planned": {"seller": "Doe Jane", "relationship": "Officer", "shares": 5000.0, "value": 250000.0, "approx_date": "2026-09-04"}},
    {"ticker": "AAA", "form": "144", "date": "2026-09-10", "link": "https://www.sec.gov/144b"},
    {"ticker": "AAA", "form": "13G", "date": "2026-02-10", "link": "https://www.sec.gov/g1",
     "stake": {"event_date": "2025-12-31", "owners": [{"name": "BIG FUND LP", "pct": 6.1}]}},
    {"ticker": "AAA", "form": "13G", "date": "2026-08-10", "link": "https://www.sec.gov/g2",
     "stake": {"event_date": "2026-06-30", "owners": [{"name": "BIG FUND LP", "pct": 4.2}]}},
    {"ticker": "AAA", "form": "8-K", "date": "2026-08-15", "link": "https://www.sec.gov/8k"},
]


class ChartDataTest(unittest.TestCase):
    def setUp(self):
        self.p = tm.payload(COS, FILINGS, SECTORS)

    def test_fundamentals_share_one_date_axis(self):
        fx = self.p["fx"]["AAA"]
        self.assertEqual(fx["d"], ["2026-03-31", "2026-06-30"])
        self.assertEqual(fx["Revenue"], [10e9, 12e9])
        self.assertEqual(fx["Net income"], [1.5e9, 2.5e9])
        self.assertEqual(fx["Operating margin"], [20.0, 25.0])
        self.assertEqual(fx["Free cash flow"], [None, 4e9])   # no capital spending saved for March: left out, not guessed

    def test_banks_get_no_free_cash_flow(self):
        self.assertNotIn("Free cash flow", self.p["fx"]["BNK"])

    def test_company_without_history_has_none(self):
        self.assertNotIn("NEW", self.p["fx"])

    def test_markers_from_saved_filings(self):
        mk = {(m["d"], m["k"]): m for m in self.p["mk"]["AAA"]}
        self.assertEqual(set(mk), {("2026-07-01", "sale"), ("2026-08-01", "buy"), ("2026-09-04", "144"), ("2026-09-10", "144"),
                                   ("2025-12-31", "own"), ("2026-06-30", "own")})
        self.assertIn("Doe Jane", mk[("2026-07-01", "sale")]["label"])
        self.assertIn("10b5-1", mk[("2026-07-01", "sale")]["label"])
        self.assertEqual(mk[("2026-07-01", "sale")]["link"], "https://www.sec.gov/f4a")
        self.assertIn("5,000 shares", mk[("2026-09-04", "144")]["label"])
        self.assertIn("4.2%", mk[("2026-06-30", "own")]["label"])
        self.assertIn("6.1%", mk[("2026-06-30", "own")]["label"])   # the owner's previous filing, for the change
        for m in self.p["mk"]["AAA"]:   # what a filing says, never what to do
            self.assertNotRegex(m["label"].lower(), r"\b(should|signal|bullish|bearish)\b")

    def test_no_prices_in_this_data(self):
        # prices stay in the Workspace's private-only block; this data is SEC filings only, safe for the public copy
        blob = tm.render(public=True, data=self.p)
        self.assertNotIn('"px"', blob)
        self.assertNotIn('"pp"', blob)
        self.assertIn('id="tmData"', blob)
        self.assertIn('id="tmChart"', blob)
        self.assertIn('id="tmLane"', blob)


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
