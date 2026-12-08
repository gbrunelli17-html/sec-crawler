"""
The SEC's quarterly insider-transaction data sets (sources/insider_history.py): reading a quarter's zip, keeping only
watched companies, and adding the history to the saved Form 4s without counting anything twice.
Made-up files in the real layout (tab-separated, the column names the SEC uses); no internet.
"""

import io
import sys
import unittest
import zipfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from findings import rules
from sources import insider_history as ih

SUB = ["ACCESSION_NUMBER\tFILING_DATE\tPERIOD_OF_REPORT\tDATE_OF_ORIG_SUB\tDOCUMENT_TYPE\tISSUERCIK\tISSUERNAME\tISSUERTRADINGSYMBOL\tAFF10B5ONE",
       "0000000001-26-000001\t05-AUG-2026\t03-AUG-2026\t\t4\t0000000111\tAAA CORP\tAAA\t1",
       "0000000001-26-000002\t06-AUG-2026\t04-AUG-2026\t\t4\t0000000999\tNOT WATCHED\tZZZ\t0",
       "0000000001-26-000003\t20-AUG-2026\t04-AUG-2026\t05-AUG-2026\t4/A\t0000000111\tAAA CORP\tAAA\t",
       "0000000001-26-000004\t21-AUG-2026\t19-AUG-2026\t\t3\t0000000111\tAAA CORP\tAAA\t"]
OWNER = ["ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNERNAME\tRPTOWNER_RELATIONSHIP\tRPTOWNER_TITLE\tRPTOWNER_TXT",
         "0000000001-26-000001\t0000001\tDOE JANE\tOfficer\tChief Financial Officer\t",
         "0000000001-26-000001\t0000002\tDOE FAMILY TRUST\tTenPercentOwner\t\t",
         "0000000001-26-000002\t0000003\tROE RICHARD\tDirector\t\t",
         "0000000001-26-000003\t0000001\tDOE JANE\tOfficer\tChief Financial Officer\t",
         "0000000001-26-000004\t0000004\tNEW PERSON\tDirector\t\t"]
TRANS = ["ACCESSION_NUMBER\tNONDERIV_TRANS_SK\tSECURITY_TITLE\tTRANS_DATE\tTRANS_CODE\tTRANS_SHARES\tTRANS_PRICEPERSHARE\t"
         "TRANS_ACQUIRED_DISP_CD\tSHRS_OWND_FOLWNG_TRANS\tDIRECT_INDIRECT_OWNERSHIP",
         "0000000001-26-000001\t2\tCommon Stock\t03-AUG-2026\tS\t100.0\t10.5\tD\t900.0\tD",
         "0000000001-26-000001\t1\tCommon Stock\t03-AUG-2026\tS\t50.0\t10.0\tD\t1000.0\tD",
         "0000000001-26-000002\t3\tCommon Stock\t04-AUG-2026\tP\t10.0\t5.0\tA\t10.0\tD",
         "0000000001-26-000003\t4\tCommon Stock\t03-AUG-2026\tS\t150.0\t10.0\tD\t\tD"]


def quarter_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("SUBMISSION.tsv", "\n".join(SUB) + "\n")
        z.writestr("REPORTINGOWNER.tsv", "\n".join(OWNER) + "\n")
        z.writestr("NONDERIV_TRANS.tsv", "\n".join(TRANS) + "\n")
    return buf.getvalue()


INDEX = """<a href="/files/structureddata/data/insider-transactions-data-sets/2026q1_form345.zip">2026 Q1</a>
<a href="/files/datastandardsinnovation/data/insider-transactions-data-sets/2026q3_form345.zip">2026 Q3</a>
<a href="/files/datastandardsinnovation/data/insider-transactions-data-sets/2026q2_form345.zip">2026 Q2</a>
<a href="/files/structureddata/data/insider-transactions-data-sets/2025q4_form345.zip">2025 Q4</a>"""


class QuarterLinksTests(unittest.TestCase):
    def test_newest_first_with_full_links(self):
        got = ih.quarter_links(INDEX)
        self.assertEqual([q for q, _ in got], ["2026q3", "2026q2", "2026q1", "2025q4"])
        self.assertEqual(got[0][1], "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/2026q3_form345.zip")

    def test_quarter_end(self):
        self.assertEqual(ih.quarter_end("2026q3"), "2026-09-30")
        self.assertEqual(ih.quarter_end("2025q4"), "2025-12-31")


class Reply:
    def __init__(self, text=b""):
        self.content, self.text = (text, "") if isinstance(text, bytes) else (text.encode(), text)


class RefreshTests(unittest.TestCase):
    def fake_get(self, url):
        self.asked.append(url)
        return Reply(INDEX) if url == ih.INDEX_URL else Reply(quarter_zip())

    def test_each_quarter_is_downloaded_once(self):
        self.asked, history = [], {}
        self.assertEqual(ih.refresh(history, self.fake_get, {"111": "AAA"}, log=lambda *_: None), 4)
        self.assertEqual(history["through"], "2026-09-30")
        self.assertEqual(ih.refresh(history, self.fake_get, {"111": "AAA"}, log=lambda *_: None), 0)
        self.assertEqual(len(self.asked), 6)   # the page twice, each of the 4 quarters once

    def test_a_changed_watch_list_downloads_everything_again(self):
        self.asked, history = [], {}
        ih.refresh(history, self.fake_get, {"555": "QQQ"}, log=lambda *_: None)   # in none of the rows
        self.assertEqual(history["filings"], {})
        self.assertEqual(ih.refresh(history, self.fake_get, {"111": "AAA"}, log=lambda *_: None), 4)
        self.assertEqual(sorted(history["filings"]), ["0000000001-26-000001", "0000000001-26-000003"])


class ParseQuarterTests(unittest.TestCase):
    def setUp(self):
        self.recs = ih.parse_quarter(quarter_zip(), {"111": "AAA"}, "2026q3")

    def test_only_watched_form4s_are_kept(self):
        self.assertEqual(sorted(self.recs), ["0000000001-26-000001", "0000000001-26-000003"])   # no ZZZ, no Form 3

    def test_a_record_looks_like_a_saved_form4(self):
        r = self.recs["0000000001-26-000001"]
        self.assertEqual((r["ticker"], r["form"], r["date"], r["cik"]), ("AAA", "4", "2026-08-05", "0000000111"))
        self.assertEqual(r["insider"]["owner"], "Jane Doe")             # the first reporting owner, name turned around
        self.assertEqual(r["insider"]["role"], "Chief Financial Officer")
        self.assertIs(r["insider"]["plan_10b5_1"], True)
        self.assertEqual([t["shares"] for t in r["insider"]["txs"]], [50.0, 100.0])   # in the order they were filed
        t = r["insider"]["txs"][1]
        self.assertEqual((t["date"], t["code"], t["kind"], t["value"], t["owned_after"], t["direct"]),
                         ("2026-08-03", "S", "sale", 1050.0, 900.0, "D"))
        self.assertTrue(r["history"])
        self.assertIn("000000000126000001", r["link"])

    def test_an_amendment_says_what_it_amends(self):
        r = self.recs["0000000001-26-000003"]
        self.assertTrue(r["amend"])
        self.assertEqual(r["insider"]["original_date"], "2026-08-05")
        self.assertIsNone(r["insider"]["plan_10b5_1"])              # blank = the filing doesn't say
        self.assertIsNone(r["insider"]["txs"][0]["owned_after"])    # blank = not reported, never 0


def saved_form4(acc, day, value, owner="Jane Doe"):
    return {"ticker": "AAA", "form": "4", "date": day, "accession": acc, "link": f"https://www.sec.gov/{acc}",
            "insider": {"owner": owner, "role": "", "plan_10b5_1": False,
                        "txs": [{"date": day, "code": "S", "label": "Sale", "kind": "sale", "shares": value / 10,
                                 "price": 10.0, "value": value, "owned_after": None, "direct": "D"}]}}


class MergeTests(unittest.TestCase):
    def test_a_filing_already_saved_is_not_added_again(self):
        recs = ih.parse_quarter(quarter_zip(), {"111": "AAA"}, "2026q3")
        saved = [saved_form4("0000000001-26-000001", "2026-08-05", 1550.0)]
        merged = ih.with_history(saved, {"filings": recs})
        self.assertEqual(sum(1 for f in merged if f["accession"] == "0000000001-26-000001"), 1)

    def test_an_amendment_replaces_its_original_and_the_saved_filings_are_not_changed(self):
        recs = ih.parse_quarter(quarter_zip(), {"111": "AAA"}, "2026q3")
        merged = ih.with_history([], {"filings": recs})
        orig = next(f for f in merged if f["accession"] == "0000000001-26-000001")
        self.assertNotIn("insider", orig)                    # its trades now count only through the 4/A
        self.assertEqual(orig["superseded_by"], "0000000001-26-000003")
        self.assertIn("insider", recs["0000000001-26-000001"])   # the history itself is untouched
        sales = rules.insider_trades(merged, {"S"})
        self.assertEqual([s["accession"] for s in sales], ["0000000001-26-000003"])

    def test_no_history_means_the_filings_as_they_are(self):
        saved = [saved_form4("x", "2026-08-05", 10.0)]
        self.assertIs(ih.with_history(saved, None), saved)


class LargeSaleWithHistoryTests(unittest.TestCase):
    def test_older_sales_from_the_history_count_as_earlier_sales_but_never_become_findings(self):
        today = date(2026, 12, 1)
        history = {"filings": {f"h{i}": {**saved_form4(f"h{i}", f"2024-0{i}-10", 1000.0), "history": True}
                               for i in range(1, 7)}}
        big = saved_form4("new", "2026-11-20", 50000.0)
        found = rules.large_sales(ih.with_history([big], history), {"AAA": "Tech"}, today=today)
        self.assertEqual([f["docs"] for f in found], [["new"]])     # only the recent sale is a finding
        nums = dict(found[0]["numbers"])
        self.assertEqual(nums["Earlier sales compared"], "6")
        self.assertEqual(nums["Percentile among earlier sales"], "bigger than 100% of them")


if __name__ == "__main__":
    unittest.main()
