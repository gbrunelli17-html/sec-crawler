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
        # the two layouts that were there keep their names; the default is the Pixel terminal (owner's choice, 2026-12-09)
        self.assertIn('data-v="tabs"', ds.PANEL_HTML)
        self.assertIn('data-v="page"', ds.PANEL_HTML)
        self.assertEqual(setting_defaults()["layout"].strip(), '"terminal"')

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
        html = (tm.render(public=False) + workspace.render({"cos": [], "fd": {}, "kinds": {}}) + controls.BUTTON_HTML + controls.PANEL_HTML
                + ds.PANEL_HTML + tm.JS)   # the script writes some markup itself (Start, the results screen)
        ids = set(re.findall(r'\bid="([\w-]+)"', html)) | set(re.findall(r'\.id = "([\w-]+)"', tm.JS))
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

    def test_worked_out_quarters_are_marked(self):
        # a 4th quarter worked out as the year minus three quarters keeps saying so on the chart
        hist = {"series": {"Revenue": [["2026-03-31", 10e9, False], ["2026-06-30", 12e9, True]],
                           "Net income": [["2026-03-31", 1e9, False], ["2026-06-30", 2e9, False]]}}
        fx = tm._fundamentals({"history": hist}, "Big tech")
        self.assertEqual(fx["w"]["Revenue"], ["2026-06-30"])
        self.assertNotIn("Net income", fx["w"])
        self.assertEqual(fx["w"]["Operating margin"], ["2026-06-30"])   # a margin on a worked-out revenue is worked out too
        self.assertIn("worked out: the filing gives a year-to-date total", tm.JS)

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


# ---- phase 3: the pixel layer ----
from dashboard import themes
from findings import log as flog


def fnd(t, rule, day, strength, link=None):
    return {"ticker": t, "rule": rule, "date": day, "strength": strength, "text": "x", "numbers": [],
            "link": link or f"https://www.sec.gov/{t}/{rule}", "strength_why": "why"}


class PixelThemesTest(unittest.TestCase):
    def test_pixel_themes_offered_dark_and_light(self):
        self.assertEqual(themes.THEMES["cartridge"][1], "dark")
        self.assertEqual(themes.THEMES["handheld"][1], "light")

    def test_pixel_themes_keep_the_data_colours_readable(self):
        # the same check every theme gets (tests/test_themes_contrast.py), named here so a failure points at these two
        for key in ("cartridge", "handheld"):
            v = themes._theme_vars(themes.THEMES[key])
            for c in ("--up", "--down", "--faint"):
                with self.subTest(theme=key, colour=c):
                    self.assertGreaterEqual(themes.contrast(v[c], v["--card"] if c != "--faint" else v["--card2"]), 4.5)


class FontTest(unittest.TestCase):
    def test_font_and_licence_saved_in_the_project(self):
        self.assertTrue((tm.VENDOR / "Silkscreen-Regular.ttf").stat().st_size > 10_000)
        self.assertIn("SIL Open Font License", (tm.VENDOR / "Silkscreen-OFL.txt").read_text())

    def test_font_is_inlined_not_fetched(self):
        css = tm.font_css()
        self.assertIn("@font-face", css)
        self.assertIn("data:font/ttf;base64,", css)
        self.assertIn("SIL Open Font License", css)   # the licence is named next to it
        self.assertNotIn("http", css.split("base64,")[0])


class RarityTest(unittest.TestCase):
    def test_strength_names(self):
        self.assertEqual(tm.RARITY, {"low": "Common", "medium": "Rare", "high": "Legendary"})

    def log(self, *findings, day="2026-12-09", why=flog.NEW):
        rows = [{"type": "check", "date": "2026-12-08"}, {"type": "check", "date": day}]
        return rows + [{"type": "finding", "id": flog.stable_id(f), "first_seen": day, "why_logged": why} for f in findings]

    def test_drop_is_the_rarest_new_high_finding_of_the_latest_check(self):
        a, b, c = fnd("AAA", "large_sale", "2026-12-01", "high"), fnd("BBB", "first_buy", "2026-12-02", "high"), fnd("CCC", "margins", "2026-12-03", "medium")
        rarity = {"large_sale": {"companies": 9, "out_of": 61, "pct": 14.8}, "first_buy": {"companies": 2, "out_of": 61, "pct": 3.3},
                  "margins": {"companies": 1, "out_of": 61, "pct": 1.6}}
        drop = tm.pick_drop([a, b, c], self.log(a, b, c), rarity)
        self.assertEqual((drop["t"], drop["rule"]), ("BBB", "first_buy"))   # medium margins is rarer, but not legendary
        self.assertEqual((drop["companies"], drop["out_of"]), (2, 61))

    def test_ties_go_to_the_newest(self):
        a, b = fnd("AAA", "large_sale", "2026-12-01", "high"), fnd("BBB", "large_sale", "2026-12-05", "high")
        rarity = {"large_sale": {"companies": 9, "out_of": 61, "pct": 14.8}}
        self.assertEqual(tm.pick_drop([a, b], self.log(a, b), rarity)["t"], "BBB")

    def test_no_drop_without_a_new_high_finding(self):
        a = fnd("AAA", "large_sale", "2026-12-01", "high")
        old = [{"type": "check", "date": "2026-12-08"}, {"type": "finding", "id": flog.stable_id(a), "first_seen": "2026-12-08", "why_logged": flog.NEW},
               {"type": "check", "date": "2026-12-09"}]
        self.assertIsNone(tm.pick_drop([a], old, {}))   # it was new the day before, not on the latest check
        self.assertIsNone(tm.pick_drop([fnd("AAA", "margins", "2026-12-01", "low")], self.log(fnd("AAA", "margins", "2026-12-01", "low")), {}))
        self.assertIsNone(tm.pick_drop([a], [], {}))

    def test_drop_only_on_the_private_page(self):
        a = fnd("AAA", "large_sale", "2026-12-01", "high")
        p = tm.payload(COS, FILINGS, SECTORS, found=[a], log_rows=self.log(a), rarity={})
        self.assertEqual(p["drop"]["t"], "AAA")
        self.assertIsNone(tm.payload(COS, FILINGS, SECTORS, found=[a], log_rows=None, rarity={})["drop"])


class MetersTest(unittest.TestCase):
    def test_coverage_counts_each_source_with_data(self):
        p = tm.payload(COS, FILINGS, SECTORS, news={"AAA": {"status": "ok"}, "NEW": {"status": "refused"}})
        have = dict(p["cov"]["AAA"])
        self.assertTrue(have["Quarterly numbers"] and have["Insider trades"] and have["Planned sales"] and have["5%+ owners"]
                        and have["Event reports"] and have["News counts"])
        self.assertFalse(have["Quarterly and yearly reports"])   # no 10-Q or 10-K in the made-up filings
        self.assertFalse(dict(p["cov"]["NEW"])["News counts"])   # GDELT refused: not counted as having news


# ---- phase 4: game feel ----
import json as _json


class ResultsTest(unittest.TestCase):
    ROWS = [{"type": "check", "date": "2026-12-08"},
            {"type": "finding", "first_seen": "2026-12-08", "why_logged": flog.NEW, "ticker": "OLD", "rule": "margins", "strength": "high", "sentence": "old"},
            {"type": "check", "date": "2026-12-09"},
            {"type": "finding", "first_seen": "2026-12-09", "why_logged": flog.NEW, "ticker": "AAA", "rule": "large_sale", "strength": "high", "sentence": "A sold."},
            {"type": "finding", "first_seen": "2026-12-09", "why_logged": flog.NEW, "ticker": "BBB", "rule": "margins", "strength": "low", "sentence": "B."},
            {"type": "finding", "first_seen": "2026-12-09", "why_logged": flog.STRENGTH_CHANGED, "ticker": "CCC", "rule": "first_buy", "strength": "medium", "sentence": "C."},
            {"type": "finding", "first_seen": "2026-12-09", "why_logged": flog.RULE_CHANGED, "ticker": "DDD", "rule": "margins", "strength": "high", "sentence": "D."}]

    def test_counts_only_what_the_last_check_logged(self):
        r = tm.last_check(self.ROWS)
        self.assertEqual(r["date"], "2026-12-09")
        self.assertEqual(r["counts"], {"high": 1, "medium": 1, "low": 1})   # a rule change isn't company news
        self.assertEqual([i["t"] for i in r["items"]], ["AAA", "CCC", "BBB"])   # strongest first
        self.assertEqual(r["items"][0]["text"], "A sold.")

    def test_nothing_without_a_check(self):
        self.assertIsNone(tm.last_check([]))
        self.assertEqual(tm.last_check([{"type": "check", "date": "2026-12-09"}])["counts"], {"high": 0, "medium": 0, "low": 0})

    def test_results_only_on_the_private_page(self):
        self.assertEqual(tm.payload(COS, FILINGS, SECTORS, log_rows=self.ROWS)["last_check"]["date"], "2026-12-09")
        self.assertIsNone(tm.payload(COS, FILINGS, SECTORS, log_rows=None)["last_check"])


class GameSettingsTest(unittest.TestCase):
    def test_crt_and_sounds_start_off(self):
        d = setting_defaults()
        self.assertEqual(d["crt"].strip(), "false")
        self.assertEqual(d["sounds"].strip(), "false")
        self.assertIn('data-key="crt"', ds.PANEL_HTML)
        self.assertIn('data-key="sounds"', ds.PANEL_HTML)

    def test_crt_only_in_the_terminal_and_never_animated(self):
        self.assertIn("data-crt=on", tm.CSS.replace('"', ""))
        crt = [sel for sel in selectors(tm.CSS) if "data-crt" in sel]
        self.assertTrue(crt)
        self.assertTrue(all("data-layout=terminal" in sel.replace('"', "") for sel in crt))

    def test_live_crawl_keeps_its_own_spider(self):
        # owner's choice (2026-12-09): the live crawl looks the same in every layout, the terminal included
        from dashboard import template
        page = template.PAGE if hasattr(template, "PAGE") else open(template.__file__).read()
        self.assertNotIn("tmPixelSpider", page)
        self.assertNotIn("tmPixelSpider", tm.JS)
        self.assertFalse(hasattr(tm, "SPIDER_FRAMES"))

    def test_start_uses_the_run_panel(self):
        # the Start button asks the same server, with the same token, as Check now (no new endpoint)
        self.assertIn("window.runJob", controls.JS)
        self.assertIn('"run:status"', controls.JS)
        self.assertIn("runJob(\"check\")", tm.JS)


@unittest.skipUnless(shutil.which("node"), "needs Node.js to run the script")
class ProgressTest(unittest.TestCase):
    def progress(self, lines):
        code = tm.PROGRESS_JS + f"\nconsole.log(JSON.stringify(tmProgress({_json.dumps(lines)})));"
        out = subprocess.run(["node", "-e", code], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return _json.loads(out.stdout)

    def test_reading_companies_counts_up(self):
        a = self.progress(["Insider history: up to date.", "  [1/61] AAPL  [2/61] MSFT"])
        b = self.progress(["Insider history: up to date.", "  [1/61] AAPL  [2/61] MSFT  [40/61] NVDA"])
        self.assertLess(a["p"], b["p"])
        self.assertIn("40 of 61", b["step"])

    def test_news_numbers_dont_go_back(self):
        # the news step numbers its companies from 1 again: that's later in the check, not a step back
        p = self.progress(["  [61/61] WMT", "Headlines (Fed RSS): 0 new.", "  [1/61] NVDA: not fetched"])
        self.assertGreater(p["p"], self.progress(["  [61/61] WMT"])["p"])

    def test_summary_means_done(self):
        self.assertEqual(self.progress(["Check summary: 61 companies checked"])["p"], 1)
        self.assertLess(self.progress([])["p"], 0.1)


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


# ---- phase 5: the terminal's keys ----
from dashboard import command_bar, tabs, themes   # noqa: E402


def keys_bound_elsewhere():
    """Every single key the rest of the page listens for (ev.key === "x", or key === "x"), plus 1-9 for the tabs."""
    src = "".join(m.JS for m in (ds, controls, workspace, command_bar, tabs, themes)) + ds.HEAD_JS
    found = set(re.findall(r'\bkey(?:\.toLowerCase\(\))? === "(.)"', src))
    return found | set("123456789") | {"?", ",", "/", " "}


class KeysTest(unittest.TestCase):
    def test_no_clash_with_the_page_keys(self):
        taken = {k.lower() for k in keys_bound_elsewhere()}
        for key, _, _, reused in tm.KEYS:
            with self.subTest(key=key):
                if reused:   # j / k: the Workspace's own keys, listed again, never bound twice
                    self.assertIn(key, taken)
                elif key.startswith("⇧"):   # Shift+digit: the plain digit opens a tab, Shift+digit is "!" or "#"
                    self.assertNotIn({"⇧1": "!", "⇧3": "#"}[key], taken)
                else:
                    self.assertNotIn(key.lower(), taken)

    def test_every_key_is_in_the_key_help(self):
        for key, what, _, _ in tm.KEYS:
            with self.subTest(key=key):
                self.assertIn(f"<kbd>{key}</kbd>", ds.PANEL_HTML)
                self.assertIn(what, ds.PANEL_HTML)

    def test_the_keys_are_handled(self):
        for key, _, code, reused in tm.KEYS:
            if not reused:
                with self.subTest(key=key):
                    self.assertIn(f'"{code}"', tm.JS)


@unittest.skipUnless(shutil.which("node"), "needs Node.js to run the script")
class DefaultLayoutTest(unittest.TestCase):
    """Saved settings win over defaults, so browsers that saved Tabs before are moved to the terminal once."""
    def layout_after(self, saved):
        head = ds.HEAD_JS.split("<script>")[-1] if "<script>" in ds.HEAD_JS else ds.HEAD_JS
        start = head.index("window.SETTING_DEFAULTS"); end = head.index("})();", head.index("window.SETTINGS")) + 5
        code = ("const store = {}; globalThis.localStorage = { getItem: k => store[k] ?? null, setItem: (k, v) => store[k] = v };"
                f"globalThis.window = globalThis; localStorage.setItem('crawler.settings', {_json.dumps(_json.dumps(saved)) if saved is not None else 'null'});"
                + head[start:end] + "\nconsole.log(window.SETTINGS.layout);")
        out = subprocess.run(["node", "-e", code], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()

    def test_new_browser_opens_the_terminal(self):
        self.assertEqual(self.layout_after(None), "terminal")

    def test_tabs_saved_before_the_switch_moves_once(self):
        self.assertEqual(self.layout_after({"layout": "tabs", "theme": "mocha"}), "terminal")

    def test_tabs_picked_after_the_switch_stays(self):
        self.assertEqual(self.layout_after({"layout": "tabs", "termDefault": True}), "tabs")
        self.assertEqual(self.layout_after({"layout": "page", "termDefault": True}), "page")
