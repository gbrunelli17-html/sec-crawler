"""
Tests for the quarterly history (sources/xbrl_series.py) and the accounting checks (findings/accounting.py).
Made-up companies and numbers only.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import accounting as fa
from sources import xbrl_series as xs

SECTORS = {"AAA": "Tools", "BNK": "Banks"}
ENDS = ["2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31",
        "2026-03-31", "2026-06-30", "2026-09-30"]


def fact(start, end, val, filed="2026-11-01", form="10-Q"):
    f = {"end": end, "val": val, "filed": filed, "form": form}
    if start:
        f["start"] = start
    return f


def history(**series):
    """series: label -> list of values, one per quarter in ENDS (None = not reported that quarter)."""
    return {"v": 1, "link": "https://example.test/10q", "accession": "acc-1", "missing": [], "tags": {},
            "series": {k: [[e, v, False] for e, v in zip(ENDS, vals) if v is not None] for k, vals in series.items()}}


def run(h, ticker="AAA"):
    cov = {}
    found = fa.accounting_findings({ticker: {"history": h}}, SECTORS, cov)
    return found, cov[ticker]


FLAT = [100] * 9


class QuarterlyHistory(unittest.TestCase):
    def test_three_month_values_are_kept_as_reported(self):
        q = xs.quarters_from_tag([fact("2026-04-01", "2026-06-30", 50)], "flow")
        self.assertEqual(q, {"2026-06-30": (50, False)})

    def test_fourth_quarter_is_full_year_minus_nine_months_and_marked(self):
        rows = [fact("2025-10-01", "2026-06-30", 300), fact("2025-10-01", "2026-09-30", 420, form="10-K")]
        self.assertEqual(xs.quarters_from_tag(rows, "flow"), {"2026-09-30": (120, True)})

    def test_averages_are_never_subtracted(self):
        rows = [fact("2025-10-01", "2026-06-30", 300), fact("2025-10-01", "2026-09-30", 420, form="10-K")]
        self.assertEqual(xs.quarters_from_tag(rows, "average"), {})

    def test_newest_filing_wins_when_a_number_is_restated(self):
        rows = [fact("2026-04-01", "2026-06-30", 50, filed="2026-08-01"), fact("2026-04-01", "2026-06-30", 48, filed="2026-11-01")]
        self.assertEqual(xs.quarters_from_tag(rows, "flow")["2026-06-30"], (48, False))

    def test_untagged_metric_is_listed_as_missing_not_filled(self):
        facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [fact("2026-04-01", "2026-06-30", 50)]}}}}}
        h = xs.build(facts)
        self.assertIn("Inventory", h["missing"])
        self.assertNotIn("Inventory", h["series"])
        self.assertEqual(h["series"]["Revenue"], [["2026-06-30", 50, False]])

    def test_tags_merge_in_order_when_a_company_switches(self):
        facts = {"facts": {"us-gaap": {
            "Revenues": {"units": {"USD": [fact("2025-04-01", "2025-06-30", 40)]}},
            "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [fact("2026-04-01", "2026-06-30", 50)]}}}}}
        self.assertEqual([p[1] for p in xs.build(facts)["series"]["Revenue"]], [40, 50])


class Checks(unittest.TestCase):
    def test_receivables_outgrowing_revenue(self):
        h = history(Revenue=FLAT, Receivables=[100, 100, 100, 100, 100, 110, 120, 130, 145])
        found, cov = run(h)
        f = next(x for x in found if x["rule"] == "receivables_vs_revenue")
        self.assertEqual(f["strength"], "high")   # 45 points faster than flat revenue
        self.assertEqual(cov["Receivables vs revenue"], "flag:high")
        self.assertEqual(f["link"], "https://example.test/10q")

    def test_receivables_in_step_with_revenue_is_not_a_finding(self):
        grow = [100, 105, 110, 115, 120, 126, 132, 138, 145]
        found, cov = run(history(Revenue=grow, Receivables=grow))
        self.assertEqual(cov["Receivables vs revenue"], "checked")
        self.assertFalse([x for x in found if x["rule"] == "receivables_vs_revenue"])

    def test_too_few_quarters_is_skipped_and_says_so(self):
        found, cov = run(history(Revenue=FLAT, Receivables=[None] * 5 + [100, 150, 160, 170]))
        self.assertEqual(cov["Receivables vs revenue"], "not reported")

    def test_a_bank_without_these_tags_is_not_reported_everywhere(self):
        h = history()
        h["impairment"] = {"status": "not tagged"}
        found, cov = run(h, "BNK")
        self.assertEqual(found, [])
        self.assertEqual(cov.pop("Profit vs cash"), "skipped for banks")   # a bank's cash flow isn't comparable
        self.assertEqual(set(cov.values()), {"not reported"})

    def test_share_count_both_directions(self):
        up = [1000 * x for x in (100, 100, 100, 100, 100, 102, 104, 106, 107)]
        down = [1000 * x for x in (100, 100, 100, 100, 100, 99, 98, 97, 96)]
        self.assertEqual(run(history(**{"Diluted shares": up}))[0][0]["strength"], "medium")   # +7%
        f = run(history(**{"Diluted shares": down}))[0][0]
        self.assertEqual(f["strength"], "low")    # -4%
        self.assertIn("fell", f["text"])

    def test_debt_up_and_cash_down(self):
        found, _ = run(history(**{"Long-term debt": [100, 100, 100, 100, 100, 120, 140, 150, 160],
                                  "Cash": [100, 100, 100, 100, 100, 80, 70, 65, 60]}))
        self.assertEqual(found[0]["strength"], "medium")   # debt +60%, cash -40%: strength uses the smaller move, 40%

    def test_debt_up_with_cash_up_is_not_a_finding(self):
        found, cov = run(history(**{"Long-term debt": [100] * 5 + [120, 140, 150, 160], "Cash": [100] * 5 + [110, 120, 130, 140]}))
        self.assertEqual((found, cov["Debt vs cash"]), ([], "checked"))

    def test_zero_a_year_earlier_is_not_comparable_and_does_not_crash(self):
        # a company with no long-term debt a year ago, then some (as META in early 2023): a % change from zero has
        # no value, so the check says so instead of crashing or inventing a number
        found, cov = run(history(**{"Long-term debt": [0] * 5 + [50, 60, 70, 80], "Cash": [100] * 5 + [90, 80, 70, 60]}))
        self.assertEqual((found, cov["Debt vs cash"]), ([], "not comparable (zero a year earlier)"))
        found, cov = run(history(**{"Long-term debt": [100] * 9, "Cash": [0] * 5 + [10, 10, 10, 10]}))
        self.assertEqual((found, cov["Debt vs cash"]), ([], "not comparable (zero a year earlier)"))
        found, cov = run(history(Revenue=FLAT, Receivables=[0] * 5 + [10, 20, 30, 40]))
        self.assertEqual(found, [])
        self.assertIn("not comparable (zero a year earlier)", cov.values())

    def test_margin_below_year_earlier_four_quarters_running(self):
        rev = [100] * 9
        op = [30, 30, 30, 30, 30, 28, 27, 26, 25]    # each of the last 4 quarters below the year before
        found, _ = run(history(Revenue=rev, **{"Operating income": op}))
        f = found[0]
        self.assertEqual((f["rule"], f["strength"]), ("margins", "high"))
        self.assertIn("4 quarters in a row", f["text"])

    def test_margin_that_recovered_last_quarter_is_not_a_finding(self):
        rev = [100] * 9
        op = [30, 30, 30, 30, 30, 28, 27, 26, 31]
        found, cov = run(history(Revenue=rev, **{"Operating income": op}))
        self.assertEqual((found, cov["Margins"]), ([], "checked"))

    def test_every_finding_has_the_required_fields(self):
        h = history(Revenue=FLAT, Receivables=[100] * 5 + [110, 120, 130, 145], Inventory=[100] * 5 + [120, 140, 150, 170])
        for f in run(h)[0]:
            for k in ("ticker", "date", "text", "numbers", "link", "strength", "strength_why"):
                self.assertTrue(f[k], k)


def imp_facts(rows, revenue_rows, accn="acc-9"):
    """A made-up companyfacts dict: rows = [(tag, start, end, val)], revenue_rows = [(start, end, val)]."""
    gaap = {}
    for tag, start, end, val in rows:
        gaap.setdefault(tag, {"units": {"USD": []}})["units"]["USD"].append(
            {"start": start, "end": end, "val": val, "accn": accn, "form": "10-Q", "filed": "2026-11-01"})
    for start, end, val in revenue_rows:
        gaap.setdefault("Revenues", {"units": {"USD": []}})["units"]["USD"].append(
            {"start": start, "end": end, "val": val, "accn": accn, "form": "10-Q", "filed": "2026-11-01"})
    return gaap


class Impairment(unittest.TestCase):
    REV = [("2026-01-01", "2026-09-30", 1000), ("2025-01-01", "2025-09-30", 900), ("2026-07-01", "2026-09-30", 350)]

    def test_takes_year_to_date_and_the_larger_overlapping_tag(self):
        g = imp_facts([("GoodwillImpairmentLoss", "2026-01-01", "2026-09-30", 60),
                       ("AssetImpairmentCharges", "2026-01-01", "2026-09-30", 80),     # the total: includes the 60
                       ("AssetImpairmentCharges", "2026-07-01", "2026-09-30", 80),     # the quarter alone: shorter, not used
                       ("AssetImpairmentCharges", "2025-01-01", "2025-09-30", 9)], self.REV)
        i = xs.impairment(g, "acc-9")
        self.assertEqual((i["value"], i["tag"], i["start"], i["revenue"], i["year_ago"]),
                         (80, "AssetImpairmentCharges", "2026-01-01", 1000, 9))

    def test_other_filings_facts_are_ignored(self):
        g = imp_facts([("GoodwillImpairmentLoss", "2026-01-01", "2026-09-30", 500)], self.REV, accn="older")
        self.assertEqual(xs.impairment(g, "acc-9")["status"], "not tagged")

    def test_strength_by_share_of_revenue(self):
        for val, want in ((15, None), (25, "low"), (60, "medium"), (120, "high")):
            h = history(Revenue=FLAT)
            h["impairment"] = xs.impairment(imp_facts([("AssetImpairmentCharges", "2026-01-01", "2026-09-30", val)], self.REV), "acc-9")
            found, cov = run(h)
            got = [f["strength"] for f in found if f["rule"] == "impairment"]
            self.assertEqual(got[0] if got else None, want, val)
            self.assertEqual(cov["Impairment"], f"flag:{want}" if want else "checked")

    def test_reversal_and_missing_revenue(self):
        h = history(Revenue=FLAT)
        h["impairment"] = {"status": "ok", "start": "2026-01-01", "end": "2026-09-30", "value": -40, "tag": "x",
                           "revenue": 1000, "year_ago": None, "revenue_year_ago": None}
        self.assertEqual(run(h)[1]["Impairment"], "checked")
        h["impairment"] = {**h["impairment"], "value": 400, "revenue": None}
        self.assertEqual(run(h)[1]["Impairment"], "no revenue to compare")

    def test_never_tagged_is_not_reported_not_zero(self):
        h = history(Revenue=FLAT)
        h["impairment"] = {"status": "not tagged"}
        self.assertEqual(run(h)[1]["Impairment"], "not reported")
        self.assertEqual(run(history(Revenue=FLAT))[1]["Impairment"], "not checked yet")   # old saved history: no field yet


if __name__ == "__main__":
    unittest.main()
