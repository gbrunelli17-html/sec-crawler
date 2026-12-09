"""Every theme passes the contrast checks the dashboard promises (stage 5): small text, up/down, highlights."""
import unittest

from dashboard import themes as th


class ContrastTest(unittest.TestCase):
    def test_contrast_helper(self):
        self.assertAlmostEqual(th.contrast("#000000", "#ffffff"), 21, places=1)
        self.assertAlmostEqual(th.contrast("#777777", "#777777"), 1)

    def test_every_theme_passes(self):
        for key, t in th.THEMES.items():
            v = th._theme_vars(t)
            light = t[1] == "light"
            checks = [("--faint", "--card2", 4.5), ("--dim", "--card", 4.5), ("--text", "--bg", 4.5),
                      ("--up", "--card", 4.5), ("--down", "--card", 4.5), ("--up", "--bg", 3), ("--down", "--bg", 3),
                      ("--amber", "--card", 3)]
            for fg, bg, need in checks:
                with self.subTest(theme=key, fg=fg, bg=bg):
                    self.assertGreaterEqual(th.contrast(v[fg], v[bg]), need)
            for lit, (_, dark, lightc) in th.LITS.items():
                with self.subTest(theme=key, lit=lit):
                    self.assertGreaterEqual(th.contrast(lightc if light else dark, v["--card"]), 3)

    def test_dark_themes_keep_the_usual_data_colours(self):
        """Up/down stay exactly teal #2bb3a3 / orange #f0703c wherever they already pass (most dark themes)."""
        v = th._theme_vars(th.THEMES["microfiche"])
        self.assertEqual((v["--up"], v["--down"]), ("#2bb3a3", "#f0703c"))


if __name__ == "__main__":
    unittest.main()
