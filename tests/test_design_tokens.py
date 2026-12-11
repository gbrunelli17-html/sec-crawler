"""The new design system (Stage 1 Step B): readable in both modes, offline, and all in one place."""
import re
import unittest

from dashboard import design
from dashboard.themes import contrast


class TokenTest(unittest.TestCase):
    def setUp(self):
        self.tk = design.tokens()

    def test_both_modes_have_the_same_tokens(self):
        self.assertEqual(set(self.tk), {"dark", "light"})
        self.assertEqual(set(self.tk["dark"]), set(self.tk["light"]))

    def test_text_is_readable_on_the_page_and_on_panels(self):
        """Every text colour meets WCAG AA (4.5:1) on the page and on a panel, in both modes."""
        for mode, v in self.tk.items():
            panel = design.solid(v["--panel"], v["--bg"])   # panels are see-through: check what shows on screen
            for fg in ("--text", "--silver", "--muted", "--faint", "--up-text", "--down-text", "--amber"):
                for bg_name, bg in (("--bg", v["--bg"]), ("--panel", panel)):
                    with self.subTest(mode=mode, fg=fg, bg=bg_name):
                        self.assertGreaterEqual(contrast(v[fg], bg), 4.5)

    def test_chart_marks_stand_out(self):
        """Up/down marks and the index line reach 3:1, the bar for graphics."""
        for mode, v in self.tk.items():
            for fg in ("--up", "--down", "--spy"):
                with self.subTest(mode=mode, fg=fg):
                    self.assertGreaterEqual(contrast(v[fg], v["--bg"]), 3)

    def test_data_colours_are_the_usual_ones(self):
        """CLAUDE.md: up teal #2bb3a3, down orange #f0703c (dark); light mode uses the darker shades of themes.DATA."""
        self.assertEqual((self.tk["dark"]["--up"], self.tk["dark"]["--down"]), ("#2bb3a3", "#f0703c"))
        self.assertEqual((self.tk["light"]["--up"], self.tk["light"]["--down"]), ("#00897a", "#c2501f"))

    def test_solid_mixes_a_see_through_colour(self):
        self.assertEqual(design.solid("rgb(255 255 255 / .5)", "#000000"), "#808080")
        self.assertEqual(design.solid("#123456", "#000000"), "#123456")


class OfflineTest(unittest.TestCase):
    def test_nothing_is_fetched_from_the_internet(self):
        """The page must open from disk: no web addresses in the styles or the web drawing."""
        for name, text in (("css", design.css()), ("js", design.js())):
            with self.subTest(name=name):
                self.assertNotRegex(text, r"https?://")
                self.assertNotIn("@import", text)

    def test_the_font_is_inlined_with_its_licence(self):
        font = design.font_css()
        self.assertIn("data:font/woff2;base64,", font)
        self.assertIn("SIL Open Font License", font)
        self.assertTrue((design.VENDOR / "Inter-OFL.txt").exists())

    def test_motion_can_be_turned_off(self):
        """Reduced motion: the CSS has a reduce block, and the web drawing reads the same setting."""
        self.assertIn("prefers-reduced-motion: reduce", design.css())
        self.assertIn("prefers-reduced-motion: reduce", design.js())

    def test_the_preview_builds(self):
        page = design.preview()
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("made-up values", page)
        self.assertEqual(len(re.findall(r"<script>", page)), 1)


if __name__ == "__main__":
    unittest.main()
