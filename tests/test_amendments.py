"""
Amended filings (10-K/A, 10-Q/A, 8-K/A, 4/A): saved, linked to the filing they amend, and never counted twice.
Made-up filings only; no internet.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler
from findings import rules


def form4(acc, date, owner="Jane Doe", amend=False, original_date=None, shares=1000):
    ins = {"owner": owner, "role": "CEO", "txs": [{"date": date, "code": "S", "label": "Sale", "kind": "sale", "shares": shares,
                                                  "price": 10.0, "value": shares * 10.0, "owned_after": 5000, "direct": "D"}],
           "plan_10b5_1": False, **({"original_date": original_date} if original_date else {})}
    return {"ticker": "AAA", "form": "4", "accession": acc, "date": date, "period": date, "read": True, "amend": amend,
            "insider": ins, "link": f"https://www.sec.gov/{acc}"}


def report(form, acc, date, period):
    return {"ticker": "AAA", "form": form, "accession": acc, "date": date, "period": period, "read": True,
            "link": f"https://www.sec.gov/{acc}"}


SUBMISSIONS = {"name": "AAA Corp", "category": "", "fiscalYearEnd": "1231", "filings": {"recent": {
    "accessionNumber": ["a1", "a2", "a3", "a4", "a5", "a6"],
    "form": ["4/A", "10-K/A", "8-K/A", "10-Q/A", "4", "S-8"],
    "filingDate": ["2026-11-05", "2026-04-30", "2026-03-01", "2026-02-01", "2026-11-04", "2026-01-01"],
    "reportDate": ["2026-11-03", "2025-12-31", "2026-02-20", "2025-09-30", "2026-11-03", ""],
    "primaryDocument": ["xslF345X06/f.xml", "k.htm", "e.htm", "q.htm", "xslF345X06/g.xml", "s.htm"],
    "items": ["", "", "2.02", "", "", ""]}}}


class Reply:
    def json(self):
        return SUBMISSIONS


class AmendmentTests(unittest.TestCase):
    def test_company_info_keeps_amendments(self):
        with mock.patch.object(sec_crawler, "get", return_value=Reply()):
            _, filings = sec_crawler.company_info("AAA", "0000000001")
        forms = {f["accession"]: (f["form"], f.get("amend")) for f in filings}
        self.assertEqual(forms["a1"], ("4", True))          # a 4/A is a Form 4, marked as an amendment
        self.assertEqual(forms["a5"], ("4", False))
        self.assertEqual(forms["a2"][0], "10-K/A")          # report amendments keep their own name
        self.assertEqual(forms["a3"][0], "8-K/A")
        self.assertEqual(forms["a4"][0], "10-Q/A")
        self.assertNotIn("a6", forms)

    def test_4a_replaces_its_original_so_the_trade_counts_once(self):
        orig = form4("o1", "2026-11-04")
        amended = form4("a1", "2026-11-05", amend=True, original_date="2026-11-04", shares=1200)
        filings = [amended, orig]
        sec_crawler.link_amendments(filings)
        self.assertEqual(amended["amends"], "o1")
        self.assertEqual(orig["superseded_by"], "a1")
        self.assertNotIn("insider", orig)                    # every reader that needs trades skips it now
        self.assertEqual(orig["insider_superseded"]["txs"][0]["shares"], 1000)   # kept, not thrown away
        with_trades = [f for f in filings if f.get("insider")]
        self.assertEqual([f["accession"] for f in with_trades], ["a1"])

    def test_4a_for_another_insider_on_the_same_day_is_not_linked(self):
        orig = form4("o1", "2026-11-04", owner="Someone Else")
        amended = form4("a1", "2026-11-05", amend=True, original_date="2026-11-04")
        sec_crawler.link_amendments([amended, orig])
        self.assertNotIn("amends", amended)
        self.assertIn("insider", orig)

    def test_4a_whose_original_is_not_saved_stands_alone(self):
        amended = form4("a1", "2026-11-05", amend=True, original_date="2026-11-04")
        sec_crawler.link_amendments([amended])
        self.assertNotIn("amends", amended)
        self.assertIn("insider", amended)

    def test_linking_twice_changes_nothing(self):
        orig = form4("o1", "2026-11-04")
        amended = form4("a1", "2026-11-05", amend=True, original_date="2026-11-04")
        sec_crawler.link_amendments([amended, orig])
        sec_crawler.link_amendments([amended, orig])
        self.assertEqual(orig["insider_superseded"]["owner"], "Jane Doe")
        self.assertEqual(amended["amends"], "o1")

    def test_report_amendment_links_to_the_report_for_the_same_period(self):
        full = report("10-K", "k1", "2026-02-10", "2025-12-31")
        older = report("10-K", "k0", "2025-02-10", "2024-12-31")
        part = report("10-K/A", "ka", "2026-04-30", "2025-12-31")
        sec_crawler.link_amendments([part, full, older])
        self.assertEqual(part["amends"], "k1")
        self.assertEqual(full["amended_by"], ["ka"])

    def test_partial_10ka_never_replaces_the_full_numbers(self):
        full = {**report("10-K", "k1", "2026-02-10", "2025-12-31"), "numbers": [{"label": "Revenue", "now": 100}]}
        part = report("10-K/A", "ka", "2026-04-30", "2025-12-31")
        sec_crawler.link_amendments([part, full])
        self.assertEqual(full["numbers"], [{"label": "Revenue", "now": 100}])
        self.assertNotIn("numbers", part)

    def test_rules_see_each_trade_once(self):
        orig = form4("o1", "2026-11-04")
        amended = form4("a1", "2026-11-05", amend=True, original_date="2026-11-04")
        filings = [amended, orig]
        sec_crawler.link_amendments(filings)
        sales = [tx for f in filings if f["form"] == "4" and f.get("insider") for tx in f["insider"]["txs"]]
        self.assertEqual(len(sales), 1)
        # and the rules run without tripping over the superseded original
        rules.build_findings(filings, {"AAA": "Tech"}, {}, {"AAA": {"name": "AAA Corp"}})

    def test_filings_list_describes_amendments_without_crashing(self):
        orig = form4("o1", "2026-11-04")
        amended = form4("a1", "2026-11-05", amend=True, original_date="2026-11-04")
        part = report("10-K/A", "ka", "2026-04-30", "2025-12-31")
        lone = report("8-K/A", "ea", "2026-03-01", "2026-02-20")
        full = report("10-K", "k1", "2026-02-10", "2025-12-31")
        sec_crawler.link_amendments([amended, orig, part, lone, full])
        self.assertIn("Corrected by a later amendment", sec_crawler.summary(orig))
        self.assertIn("Corrected by a later amendment", sec_crawler.detail_html(orig))
        self.assertTrue(sec_crawler.summary(amended).startswith("Corrected (4/A): Jane Doe"))
        self.assertEqual(sec_crawler.summary(part), "Amends the 10-K for the period ending 2025-12-31")
        self.assertIn("isn't saved here", sec_crawler.summary(lone))


if __name__ == "__main__":
    unittest.main()
