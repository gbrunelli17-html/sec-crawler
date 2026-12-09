"""Tests for the detailed company notes (notes.company_detail). Made-up companies, filings and findings only."""
import unittest

import notes


def finding(rule, day, strength, text="Something happened."):
    return {"ticker": "AAA", "sector": "Big tech", "rule": rule, "date": day, "strength": strength, "text": text,
            "numbers": [["Value", "$1.0M"]], "link": "https://www.sec.gov/x", "strength_why": "high: rule says so",
            "rule_text": "a rule", "note": ""}


HISTORY = {"series": {
    "Revenue": [["2026-03-31", 10e9, False], ["2026-06-30", 12e9, False], ["2026-09-30", 15e9, True]],
    "Operating income": [["2026-03-31", 2e9, False], ["2026-06-30", 3e9, False], ["2026-09-30", 4.5e9, True]],
    "Operating cash flow": [["2026-06-30", 4e9, False], ["2026-09-30", 5e9, False]],
    "Capital spending": [["2026-06-30", 1e9, False], ["2026-09-30", 1.5e9, False]],
    "Diluted shares": [["2026-06-30", 1.0e9, False], ["2026-09-30", 0.99e9, False]]}}
COMPANY = {"name": "Aaa Corp", "history": HISTORY}
FORM4 = {"ticker": "AAA", "form": "4", "date": "2026-11-02", "accession": "0001-26-000001", "link": "https://www.sec.gov/f4",
         "insider": {"owner": "Doe Jane", "role": "CFO", "plan_10b5_1": False,
                     "txs": [{"date": "2026-11-01", "code": "S", "label": "Sale", "kind": "sale", "shares": 1000.0,
                              "price": 50.0, "value": 50000.0, "owned_after": 9000.0, "direct": "D"}]}}
STAKE = {"ticker": "AAA", "form": "13G", "date": "2026-05-01", "accession": "0001-26-000002", "link": "https://www.sec.gov/13g",
         "stake": {"owners": [{"name": "Big Fund LP", "shares": 6e7, "pct": 6.1}], "event_date": "2026-04-30"}}
TENQ = {"ticker": "AAA", "form": "10-Q", "date": "2026-10-30", "accession": "0001-26-000003", "link": "https://www.sec.gov/10q"}
FUNDS = {"period": "2026-06-30", "before": "2026-03-31", "filers": 1200, "shares": 5e8, "filers_before": 1100,
         "shares_before": 4.8e8, "left_out": 0, "top": [{"name": "Huge Asset Management", "shares": 9e7, "shares_before": 8e7}]}
MARKET = {"AAA": {"period": "CY2026Q2", "revenue": 12e9, "measures": {"growth": {"value": 20.0, "pct": 80.0, "of": 700}}}}
FOUND = [finding("large_sale", "2026-11-01", "high"), finding("margins", "2026-10-30", "low"),
         finding("short_interest", "2026-11-15", "medium", "FINRA says..."), finding("short_volume", "2026-11-16", "low"),
         {**finding("convergence", "2026-11-17", "medium", "Lined up with short selling"), "numbers": [["Short selling", "medium"], ["Financials", "low"]]}]


class DetailTest(unittest.TestCase):
    def setUp(self):
        self.md = notes.company_detail("AAA", COMPANY, [FORM4, STAKE, TENQ], FOUND, "Big tech",
                                       funds=FUNDS, market=MARKET, medians={"CY2026Q2|growth": 8.9}, headlines=[])

    def test_has_each_section(self):
        for head in ("### All findings", "### Quarterly history", "### Insider trades", "### 5%+ owners",
                     "### Big funds (13F)", "### Among all large companies", "### Recent filings"):
            self.assertIn(head, self.md)

    def test_finra_findings_left_out_and_said_so(self):
        self.assertNotIn("FINRA says", self.md)
        self.assertNotIn("Lined up with short selling", self.md)
        self.assertIn("3 findings from FINRA short data", self.md)

    def test_quarterly_numbers_match_the_dashboard_math(self):
        self.assertIn("| Sep 30, 2026 | $15.0B | 30.0% | $3.5B | 990.0M |", self.md)   # FCF = 5.0 - 1.5; margin = 4.5 / 15

    def test_insider_trade_row(self):
        self.assertIn("Doe Jane", self.md)
        self.assertIn("Sale", self.md)
        self.assertIn("[Form 4](https://www.sec.gov/f4)", self.md)

    def test_owner_fund_and_market(self):
        self.assertIn("Big Fund LP", self.md)
        self.assertIn("6.1%", self.md)
        self.assertIn("Huge Asset Management", self.md)
        self.assertIn("1,200 funds", self.md)
        self.assertIn("80%", self.md)   # its place among all large companies

    def test_missing_data_is_said_not_hidden(self):
        md = notes.company_detail("AAA", {"name": "Aaa Corp"}, [], [], "Big tech", funds=None, market={}, medians={}, headlines=[])
        self.assertIn("No quarterly history saved yet", md)
        self.assertIn("No open-market buys or sales", md)
        self.assertIn("No 13G or 13D filings", md)
        self.assertIn("No 13F holdings", md)

    def test_insider_rows_include_the_sec_data_sets(self):
        old = {**FORM4, "accession": "0001-26-000009", "date": "2026-06-02", "history": True, "link": "https://www.sec.gov/old",
               "insider": {**FORM4["insider"], "owner": "Roe Rich", "txs": [{**FORM4["insider"]["txs"][0], "date": "2026-06-01"}]}}
        md = notes.company_detail("AAA", COMPANY, [FORM4], [], "Big tech", funds=None, market={}, medians={}, headlines=[],
                                  insider_filings=[FORM4, old])
        self.assertIn("Roe Rich", md)
        self.assertIn("SEC insider data sets", md)

    def test_recent_filings_name_the_form(self):
        self.assertIn("10-Q (quarterly report)", self.md.replace("Quarterly report", "quarterly report"))

    def test_headlines_titles_and_links_only(self):
        md = notes.company_detail("AAA", COMPANY, [], [], "Big tech", funds=None, market={}, medians={},
                                  headlines=[{"d": "2026-12-01", "title": "Aaa named in Fed order", "source": "Federal Reserve Board",
                                              "link": "https://www.federalreserve.gov/x"}])
        self.assertIn("[Aaa named in Fed order](https://www.federalreserve.gov/x)", md)


if __name__ == "__main__":
    unittest.main()
