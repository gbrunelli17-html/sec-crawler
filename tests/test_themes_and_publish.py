"""Tests for the colour themes and publish.py's safety checks. Made-up data only."""
import re
import unittest

import check_public as publish
from dashboard import themes

HEX = re.compile(r"^#[0-9a-f]{6}$")
DATA_COLOURS = {"#2bb3a3", "#f0703c"}   # buys/up and sales/down: no theme or highlight may take these


def luminance(h):
    """WCAG relative luminance of a #rrggbb colour."""
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class ThemeTests(unittest.TestCase):
    def test_every_theme_is_complete_and_valid(self):
        for key, t in themes.THEMES.items():
            self.assertEqual(len(t), 10, key)
            self.assertIn(t[1], ("dark", "light"), key)
            for colour in t[2:]:
                self.assertRegex(colour, HEX, key)
                self.assertNotIn(colour, DATA_COLOURS, key)

    def test_text_is_readable_on_every_theme(self):
        # body text at least 7:1 (AAA), secondary text at least 4.5:1 (AA), on both the page and the cards
        for key, t in themes.THEMES.items():
            bg, card, text, dim = t[2], t[3], t[7], t[8]
            for surface in (bg, card):
                self.assertGreaterEqual(contrast(text, surface), 7, f"{key}: text")
                self.assertGreaterEqual(contrast(dim, surface), 4.5, f"{key}: dim text")

    def test_dark_and_light_both_offered(self):
        schemes = [t[1] for t in themes.THEMES.values()]
        self.assertGreaterEqual(schemes.count("dark"), 15)
        self.assertGreaterEqual(schemes.count("light"), 5)

    def test_highlights_and_spiders_never_use_data_colours(self):
        for key, (_, dark, light) in themes.LITS.items():
            self.assertNotIn(dark, DATA_COLOURS, key)
            self.assertNotIn(light, DATA_COLOURS, key)
        for key, (_, leg, tip) in themes.SPIDERS.items():
            self.assertRegex(leg, HEX, key)
            self.assertRegex(tip, HEX, key)

    def test_original_spider_colours_kept(self):
        # pages saved earlier remember one of the first four; they must still exist
        for key in ("lime", "violet", "cyan", "ember"):
            self.assertIn(key, themes.SPIDERS)

    def test_picker_has_a_swatch_for_everything(self):
        self.assertEqual(themes.PICKER.count('class="th-sw"'), len(themes.THEMES))
        self.assertEqual(themes.PICKER.count('class="th-lit"'), len(themes.LITS))
        self.assertEqual(themes.PICKER.count('data-c="'), len(themes.SPIDERS))


class PublishCheckTests(unittest.TestCase):
    CLEAN = "<html><body>Updated Dec 08, 11:35 AM. Filings from SEC.gov. ir@example-corp.com</body></html>"

    def test_clean_page_passes(self):
        self.assertEqual(publish.problems(self.CLEAN, {"FRED_API_KEY": "abc123secretvalue"}), [])

    def test_env_value_is_caught_by_name_only(self):
        found = publish.problems(self.CLEAN + "abc123secretvalue", {"FRED_API_KEY": "abc123secretvalue"})
        self.assertEqual(found, ["a value from .env (FRED_API_KEY)"])
        self.assertNotIn("abc123secretvalue", " ".join(found))   # the message never repeats the secret

    def test_private_things_are_caught(self):
        cases = {
            "/Users/someone/notes": "folder path",
            "Daily short volume": "FINRA",
            '<div id="econ"></div>': "FRED",
            '<button id="ctlBtn">Run</button>': "Run panel",
            "someone.made.up@gmail.com": "personal email",
        }
        for snippet, what in cases.items():
            self.assertTrue(publish.problems(self.CLEAN + snippet, {}), what)

    def test_env_values_reads_names_and_emails(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / ".env"
            env.write_text('FRED_API_KEY="abcdef123456"\nSEC_CONTACT=Made Up made.up@example.com\nALERTS=on\n')
            found = publish.env_values(env)
        self.assertEqual(found["FRED_API_KEY"], "abcdef123456")
        self.assertEqual(found["SEC_CONTACT (its email)"], "made.up@example.com")
        self.assertNotIn("ALERTS", found)   # on/off switches aren't secrets


class StaysPrivateTests(unittest.TestCase):
    def test_check_public_never_sends_anything(self):
        # the owner keeps the dashboard private: this script builds and checks, nothing more
        from pathlib import Path
        code = (Path(__file__).resolve().parent.parent / "check_public.py").read_text()
        for word in ('"git"', "gh-pages", "--push", "vercel", "requests.", "urlopen"):
            self.assertNotIn(word, code)

if __name__ == "__main__":
    unittest.main()
