"""
Reading the actual Form 144 and Schedule 13D / 13G documents (as the SEC shows them), and checking each line against
what the crawler saved from the same filing's XML. Made-up documents in the real layout; no internet.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sources import sec_documents as sd

FORM144 = """<html><body>
<p>FORM 144</p><p>Name of Person for Whose Account the Securities are To Be Sold</p><p>JANE DOE</p>
<p>Relationship to Issuer</p><p>Director</p><p>144: Securities Information</p>
<p>Title of the Class Number of Shares or Other Units To Be Sold Aggregate Market Value</p><p>Common</p>
<p>1389 233893.71 2306705341 12/01/2026</p>
<p>Date of Plan Adoption or Giving of Instruction, If Relying on Rule 10b5-1</p><p>02/11/2026</p>
</body></html>"""

SCHEDULE13 = """<html><body><p>SCHEDULE 13D</p>
<p>1 Name of reporting person</p><p>Someone Else LLC</p><p>11 Aggregate amount beneficially owned by each reporting person</p>
<p>5,000.00</p><p>13 Percent of class represented by amount in Row (11)</p><p>1.0 %</p>
<p>1 Name of reporting person</p><p>Jane Doe</p><p>7 Sole Voting Power</p><p>182,140.00</p>
<p>11 Aggregate amount beneficially owned by each reporting person</p><p>182,140.00</p>
<p>12 Check if the aggregate amount in Row (11) excludes certain shares</p>
<p>13 Percent of class represented by amount in Row (11)</p><p>38.4 %</p></body></html>"""


class Reply:
    def __init__(self, text):
        self.text, self.content = text, text.encode()


def form144(**planned):
    p = {"seller": "JANE DOE", "relationship": "Director", "shares": 1389.0, "value": 233893.71,
         "approx_date": "2026-12-01", "plan_dates": ["2026-02-11"]}
    p.update(planned)
    return {"form": "144", "ticker": "AAA", "link": "https://www.sec.gov/x.xml", "planned": p}


def schedule13(**owner):
    o = {"name": "Jane Doe", "shares": 182140.0, "pct": 38.4}
    o.update(owner)
    return {"form": "13D", "ticker": "AAA", "link": "https://www.sec.gov/y.xml",
            "stake": {"owners": [{"name": "Someone Else LLC", "shares": 5000.0, "pct": 1.0}, o], "class": "Common"}}


class Form144DocumentTests(unittest.TestCase):
    def read(self, f, html=FORM144):
        with mock.patch.object(sd, "get", return_value=Reply(html)):
            return sd.read_form144_document(f)

    def test_every_line_is_found_and_the_numbers_match(self):
        out = self.read(form144())
        words = {h["word"]: h for h in out["hits"]}
        self.assertEqual(set(words), {"Seller", "Relationship", "Shares and value", "Trading plan adopted"})
        self.assertTrue(words["Shares and value"]["verified"])
        self.assertEqual(words["Shares and value"]["nums"][:2], ["1389", "233893.71"])
        self.assertEqual(out["missing"], [])

    def test_a_different_number_is_not_verified(self):
        out = self.read(form144(value=999.0))
        self.assertNotIn("Shares and value", {h["word"] for h in out["hits"] if h["verified"]})

    def test_two_share_classes_add_up_to_the_saved_totals(self):
        two = FORM144.replace("<p>1389 233893.71 2306705341 12/01/2026</p>",
                              "<p>17020 4994519 5888000000 11/12/2026</p><p>NASDAQ</p><p>Class C Capital Stock</p>"
                              "<p>17020 4946523 5400000000 11/12/2026</p>")
        out = self.read(form144(shares=34040.0, value=9941042.0), two)
        rows = [h for h in out["hits"] if h["word"].startswith("Shares and value")]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(h["verified"] for h in rows))

    def test_what_is_not_there_is_listed_as_missing(self):
        out = self.read(form144(plan_dates=["2025-01-01"]))
        self.assertIn("Trading plan adopted", out["missing"])


class Schedule13DocumentTests(unittest.TestCase):
    def read(self, f):
        with mock.patch.object(sd, "get", return_value=Reply(SCHEDULE13)):
            return sd.read_schedule13_document(f)

    def test_the_main_owners_block_is_read_not_the_first_one(self):
        out = self.read(schedule13())
        words = {h["word"]: h for h in out["hits"]}
        self.assertEqual(words["Reporting person"]["line"], "Jane Doe")
        self.assertEqual(words["Shares owned"]["nums"], ["182,140.00"])
        self.assertTrue(words["Shares owned"]["verified"])
        self.assertEqual(words["Percent of class"]["nums"], ["38.4 %"])
        self.assertTrue(words["Percent of class"]["verified"])

    def test_a_different_percent_is_not_verified(self):
        out = self.read(schedule13(pct=39.0))
        pct = next((h for h in out["hits"] if h["word"] == "Percent of class"), None)
        self.assertTrue(pct is None or not pct["verified"])


if __name__ == "__main__":
    unittest.main()
