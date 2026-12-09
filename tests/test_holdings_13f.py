"""Big funds (13F): parsing a made-up data set zip, the CUSIP check, the typo filter and the summary. Made-up data only."""
import io
import unittest
import zipfile

from sources import holdings_13f as h

SUB = "ACCESSION_NUMBER\tFILING_DATE\tSUBMISSIONTYPE\tCIK\tPERIODOFREPORT\n"
COVER = "ACCESSION_NUMBER\tFILINGMANAGER_NAME\n"
INFO = "ACCESSION_NUMBER\tINFOTABLE_SK\tNAMEOFISSUER\tCUSIP\tVALUE\tSSHPRNAMT\tSSHPRNAMTTYPE\tPUTCALL\n"


def zip_of(subs, covers, infos):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("SUBMISSION.tsv", SUB + "".join("\t".join(r) + "\n" for r in subs))
        z.writestr("COVERPAGE.tsv", COVER + "".join("\t".join(r) + "\n" for r in covers))
        z.writestr("INFOTABLE.tsv", INFO + "".join("\t".join(r) + "\n" for r in infos))
    return b.getvalue()


class ParseTests(unittest.TestCase):
    def test_keeps_main_quarter_originals_and_shares_only(self):
        data = zip_of(
            [("a1", "01-AUG-2026", "13F-HR", "0000000011", "30-JUN-2026"),
             ("a2", "01-AUG-2026", "13F-HR", "0000000022", "30-JUN-2026"),
             ("a3", "01-AUG-2026", "13F-HR/A", "0000000033", "30-JUN-2026"),     # amendment: left out
             ("a4", "01-AUG-2026", "13F-HR", "0000000044", "31-MAR-2026")],      # a late report for another quarter
            [("a1", "Fund One"), ("a2", "Fund Two"), ("a3", "Fund Three"), ("a4", "Fund Four")],
            [("a1", "1", "MADE UP CO", "123456789", "1000", "10", "SH", ""),
             ("a1", "2", "MADE UP CO", "123456789", "500", "5", "SH", ""),          # same fund, second row: added up
             ("a1", "3", "MADE UP CO", "123456789", "900", "9", "SH", "Call"),      # options: left out
             ("a2", "4", "MADE UP CO", "123456abc", "200", "2", "SH", ""),          # lower-case CUSIP still matches
             ("a2", "5", "OTHER CO", "999999999", "200", "2", "SH", ""),            # not watched
             ("a3", "6", "MADE UP CO", "123456789", "100", "1", "SH", ""),
             ("a4", "7", "MADE UP CO", "123456789", "100", "1", "SH", "")])
        period, out = h.parse_window(data, {"123456789", "123456ABC"})
        self.assertEqual(period, "2026-06-30")
        self.assertEqual(out["123456789"], {"11": {"name": "Fund One", "shares": 15, "value": 1500}})
        self.assertEqual(out["123456ABC"]["22"]["shares"], 2)

    def test_cusip_only_from_filings_about_the_company(self):
        xml = "<issuerCik>0000000077</issuerCik><issuerCusipNumber>123456789</issuerCusipNumber>"
        self.assertEqual(h.cusip_from_13g(xml, "77"), "123456789")
        self.assertIsNone(h.cusip_from_13g(xml, "78"))
        # Berkshire-style filings give "0000000000" (ten digits), which is no CUSIP
        self.assertIsNone(h.cusip_from_13g("<issuerCik>77</issuerCik><issuerCusipNumber>0000000000</issuerCusipNumber>", "77"))

    def test_typo_filter_and_summary(self):
        holders = {str(i): {"name": f"Fund {i}", "shares": 100 * i, "value": 100 * i * 50} for i in range(1, 7)}
        holders["bad"] = {"name": "Typo Fund", "shares": 10_000_000, "value": 20}   # 6.4-billion-shares style typo
        kept, left = h.plausible(holders)
        self.assertEqual(left, 1)
        self.assertNotIn("bad", kept)
        now = ("2026-06-30", {"123456789": holders})
        before = ("2026-03-31", {"123456789": {"6": {"name": "Fund 6", "shares": 400, "value": 20000}}})
        s = h.summarize({"MADE": ["123456789"]}, now, before)["MADE"]
        self.assertEqual((s["filers"], s["left_out"], s["filers_before"]), (6, 1, 1))
        self.assertEqual(s["top"][0], {"cik": "6", "name": "Fund 6", "shares": 600, "value": 30000, "shares_before": 400})
        self.assertIsNone(s["top"][1]["shares_before"])

    def test_windows_sorted_by_end_date(self):
        html = ('<a href="/files/x/2023q4_form13f.zip">'
                '<a href="/files/y/01mar2026-31may2026_form13f.zip"><a href="/files/z/01jun2026-31aug2026_form13f.zip">')
        self.assertEqual([n for n, _ in h.windows(html)], ["01jun2026-31aug2026", "01mar2026-31may2026", "2023q4"])


if __name__ == "__main__":
    unittest.main()


def line(cusip, issuer, cls, status=""):
    """One made-up line of the official 13(f) list, in its fixed columns."""
    return f"{cusip} {issuer:<30}{cls:<27}{('*' + status + '*') if status else '':<12}E"


class OfficialListTests(unittest.TestCase):
    ROWS = h.official_list("\n".join([
        line("111111108", "MADE UP HOLDINGS INC DEL", "CL A"),
        line("111111702", "MADE UP HOLDINGS INC DEL", "CL B NEW"),
        line("111111902", "MADE UP HOLDINGS INC DEL", "CALL"),
        line("222222102", "OTHER MADE UP CORP", "COM", "D"),
        line("222223108", "OTHERMADEUP HOLDINGS CORP", "COM SHS", "A")]))

    def test_columns(self):
        self.assertEqual(self.ROWS[3], {"cusip": "222222102", "issuer": "OTHER MADE UP CORP", "class": "COM", "status": "D"})

    def test_share_class_from_the_ticker(self):
        self.assertEqual(h.from_list(self.ROWS, "MADE-B", "Made Up Holdings Inc"), ("111111702", []))
        self.assertEqual(h.from_list(self.ROWS, "MADE", "Made Up Holdings Inc"), (None, []))   # no plain common stock row

    def test_predecessor_under_the_same_name(self):
        self.assertEqual(h.from_list(self.ROWS, "OMU", "OtherMadeUp Holdings Corp"), ("222223108", ["222222102"]))

    def test_predecessor_kept_apart_in_the_summary(self):
        new = {str(i): {"name": f"F{i}", "shares": 10, "value": 500} for i in range(3)}
        old = {str(i): {"name": f"F{i}", "shares": 100, "value": 5000} for i in range(4)}
        s = h.summarize({"OMU": ["222223108"]}, ("2026-06-30", {"222223108": new, "222222102": old}),
                        ("2026-03-31", {"222222102": old}), {"OMU": ["222222102"]})["OMU"]
        self.assertEqual((s["filers"], s["shares"], s["filers_before"]), (3, 30, 0))
        self.assertEqual(s["predecessors"], [{"cusip": "222222102", "filers": 4, "shares": 400, "filers_before": 4, "shares_before": 400}])


class FundCountFindingTests(unittest.TestCase):
    def store(self, before, now):
        return {"companies": {"MADE": {"filers": now, "filers_before": before, "shares": 1, "shares_before": 1,
                                       "period": "2026-06-30", "before": "2026-03-31"}}}

    def test_strength_by_change(self):
        from findings.rules import make
        sector = {"MADE": "Made-up"}
        got = lambda b, n: [f["strength"] for f in h.findings(self.store(b, n), sector, make)]
        self.assertEqual(got(1000, 1100), [])          # +10%: ordinary
        self.assertEqual(got(1000, 1150), ["low"])
        self.assertEqual(got(1000, 740), ["medium"])   # -26%
        self.assertEqual(got(1000, 1400), ["high"])
        self.assertEqual(got(0, 400), [])              # nothing to compare with

    def test_card_chart_draws(self):
        from dashboard import view
        from findings.rules import make
        f = h.findings(self.store(1000, 1400), {"MADE": "Made-up"}, make)[0]
        self.assertIn("1,400 funds on", view.CHARTS[f["chart"]["type"]](f["chart"]))
