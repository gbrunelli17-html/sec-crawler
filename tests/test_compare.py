"""Tests for the Compare tab's data (dashboard/compare.py). Made-up companies and numbers only."""
import json
import unittest

from dashboard import compare


def money(v, unit="USD"):
    return f"${v:,.0f}"


def figure(label, now, pct, start, end):
    return {"label": label, "now": now, "pct": pct, "now_start": start, "now_end": end, "unit": "USD"}


FILINGS = [
    {"ticker": "AAA", "form": "10-K", "date": "2026-02-01", "link": "https://www.sec.gov/made-up",
     "numbers": [figure("Revenue", 1000, 10.0, "2025-01-01", "2025-12-31"),
                 figure("Operating income", 250, 5.0, "2025-01-01", "2025-12-31"),
                 figure("Cash", 50, None, None, "2025-12-31")]},
    {"ticker": "AAA", "form": "4", "date": "2026-01-15"},
]
FOUND = [{"ticker": "AAA", "strength": "low", "date": "2026-01-10", "text": "made-up low", "link": "x"},
         {"ticker": "AAA", "strength": "high", "date": "2026-01-02", "text": "made-up high", "link": "y"}]


class CompareTests(unittest.TestCase):
    def test_periods_are_named(self):
        self.assertEqual(compare.period_words({"now_start": "2025-01-01", "now_end": "2025-12-31"}), "year to 2025-12-31")
        self.assertEqual(compare.period_words({"now_start": "2025-07-01", "now_end": "2025-09-30"}), "quarter to 2025-09-30")
        self.assertEqual(compare.period_words({"now_start": None, "now_end": "2025-12-31"}), "on 2025-12-31")

    def test_company_data(self):
        d = compare.company_data("AAA", {"name": "Made Up Co"}, FILINGS, FOUND, "Big tech", 2, money, (1, 3))
        self.assertEqual(d["report"]["form"], "10-K")
        self.assertEqual(d["figs"]["Revenue"]["pct"], 10.0)
        self.assertEqual(d["figs"]["Operating margin"]["v"], "25.0%")   # 250 / 1000, same period
        self.assertEqual(d["n"], {"high": 1, "medium": 0, "low": 1})
        self.assertEqual(d["top"][0]["t"], "made-up high")              # strongest first
        self.assertEqual((d["buys"], d["sales"], d["lined"]), (1, 3, 2))

    def test_no_margin_across_different_periods_and_no_report(self):
        mixed = [{**FILINGS[0], "numbers": [figure("Revenue", 1000, 1.0, "2025-01-01", "2025-12-31"),
                                             figure("Operating income", 90, 1.0, "2025-10-01", "2025-12-31")]}]
        self.assertNotIn("Operating margin", compare.company_data("AAA", {}, mixed, [], "X", 0, money, (0, 0))["figs"])
        empty = compare.company_data("BBB", {}, [], [], "X", 0, money, (0, 0))
        self.assertIsNone(empty["report"])
        self.assertEqual(empty["figs"], {})

    def test_render_embeds_safe_json(self):
        found = [{**FOUND[0], "text": "a </script> in a sentence"}]
        html = compare.render(found, FILINGS, {"AAA": {"name": "A"}, "BBB": {"name": "B"}}, {"AAA": "X", "BBB": "Y"}, {},
                              money, lambda t, f: ("", 0, 0), ["BBB"])
        block = html.split('class="cmp-data">')[1].split("</script>")[0]
        self.assertEqual(json.loads(block)["a"], "BBB")                 # the first of the given pair


if __name__ == "__main__":
    unittest.main()
