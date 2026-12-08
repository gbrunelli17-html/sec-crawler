"""
Cash flow from companyfacts (sources/xbrl_series.py): net income, operating cash flow and capital spending by
quarter, with year-to-date numbers turned into quarters by subtraction (marked derived). Made-up facts.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sources import xbrl_series as xs


def fact(start, end, val, filed, form="10-Q"):
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form, "accn": "a"}


# one fiscal year starting Jan 1, reported year to date the way cash flow statements are
YTD = [fact("2025-01-01", "2025-03-31", 100, "2025-05-01"),
       fact("2025-01-01", "2025-06-30", 250, "2025-08-01"),
       fact("2025-01-01", "2025-09-30", 330, "2025-11-01"),
       fact("2025-01-01", "2025-12-31", 500, "2026-02-01", "10-K")]


class YearToDateTests(unittest.TestCase):
    def test_quarters_are_worked_out_from_year_to_date_numbers(self):
        got = xs.quarters_from_tag(YTD, "ytd")
        self.assertEqual(got, {"2025-03-31": (100, False), "2025-06-30": (150, True),
                               "2025-09-30": (80, True), "2025-12-31": (170, True)})

    def test_a_quarter_reported_by_itself_wins_over_subtraction(self):
        got = xs.quarters_from_tag(YTD + [fact("2025-04-01", "2025-06-30", 149, "2025-08-01")], "ytd")
        self.assertEqual(got["2025-06-30"], (149, False))

    def test_a_missing_step_leaves_that_quarter_out(self):
        got = xs.quarters_from_tag([YTD[0], YTD[2]], "ytd")    # no 6-month number: Q2 and Q3 can't be worked out
        self.assertEqual(got, {"2025-03-31": (100, False)})

    def test_the_new_series_are_built(self):
        gaap = {"NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": YTD}},
                "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": YTD}},
                "NetIncomeLoss": {"units": {"USD": [fact("2025-01-01", "2025-03-31", 7, "2025-05-01")]}}}
        built = xs.build({"facts": {"us-gaap": gaap}})
        self.assertEqual(built["series"]["Operating cash flow"][1], ["2025-06-30", 150, True])
        self.assertEqual(built["series"]["Capital spending"][-1], ["2025-12-31", 170, True])
        self.assertEqual(built["series"]["Net income"], [["2025-03-31", 7, False]])



from findings import accounting as fa   # noqa: E402


def quarters(values, derived=False):
    ends = ["2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31"]
    return [[e, v, derived] for e, v in zip(ends, values)]


def history(ni, ocf):
    return {"series": {"Net income": quarters(ni), "Operating cash flow": quarters(ocf, derived=True)}}


class CashVsProfitTests(unittest.TestCase):
    def check(self, ni, ocf, sector="Tech"):
        return fa.cash_vs_profit("AAA", history(ni, ocf), {"AAA": sector})

    def test_profit_up_and_cash_down_is_flagged(self):
        f, status = self.check([10] * 4 + [25] * 4, [10] * 4 + [8] * 4)   # profit +150%, cash -20%
        self.assertEqual(status, "flag")
        self.assertEqual(f["strength"], "high")                              # a 170-point gap
        self.assertIn("Operating cash flow", f["evidence"])
        self.assertTrue(any("worked out" in c for c in f["calc"]))           # the year-to-date subtraction is said

    def test_small_moves_are_not_flagged(self):
        self.assertEqual(self.check([10] * 4 + [10.5] * 4, [10] * 4 + [8] * 4)[1], "checked")   # profit only +5%
        self.assertEqual(self.check([10] * 4 + [20] * 4, [10] * 4 + [9.5] * 4)[1], "checked")   # cash only -5%

    def test_a_loss_is_not_compared_as_a_percent(self):
        self.assertEqual(self.check([-10] * 4 + [5] * 4, [10] * 4 + [5] * 4)[1], "not comparable (a loss)")

    def test_banks_are_skipped(self):
        self.assertEqual(self.check([10] * 4 + [25] * 4, [10] * 4 + [8] * 4, sector="Banks")[1], "skipped for banks")

    def test_too_few_quarters(self):
        f, status = fa.cash_vs_profit("AAA", {"series": {"Net income": quarters([1] * 5)}}, {"AAA": "Tech"})
        self.assertEqual(status, "not reported")


if __name__ == "__main__":
    unittest.main()
