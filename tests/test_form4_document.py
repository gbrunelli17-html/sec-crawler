"""
Checks on reading the actual Form 4 document (made-up form, no internet).

The crawler finds each trade's row in the form the SEC shows and checks it against the trade data
saved from the same filing. These tests make sure a matching row is marked as matching, a wrong price
is not, and a form with no matching rows is left out instead of shown half-read.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler

# a tiny made-up Form 4 page: the name (surname first, as the SEC writes it), one trade row, a plan footnote
FAKE_FORM = """<html><body>
<table><tr><td>Doe Jane Q</td></tr></table>
<table><tr><td>Common Stock</td><td>03/14/2026</td><td>S</td><td>1,200</td><td>D</td><td>$45.67</td><td>8,800</td><td>D</td></tr></table>
<p>1. The sales were made under a Rule 10b5-1 trading plan adopted by the reporting person.</p>
</body></html>"""

# the same trade in the older X05 layout (Tesla, Deere): every cell on its own line of the HTML source
OLD_LAYOUT_FORM = """<html><body>
<table><tr><td>Doe Jane Q</td></tr></table>
<table>
<tr>
<td align="left"><span class="FormData">Common Stock</span></td>
<td align="center"><span class="FormData">03/14/2026</span></td>
<td align="center">
<span class="SmallFormData">S</span><span class="FootnoteData"><sup>(1)</sup></span>
</td>
<td align="center"><span class="FormData">1,200</span></td>
<td align="center"><span class="FormData">D</span></td>
<td align="center">
<span class="FormData">$</span><span class="FormData">45.67</span>
</td>
<td align="center"><span class="FormData">8,800</span></td>
</tr>
</table>
</body></html>"""


def filing(price):
    return {"link": "https://example.test/form4.html", "form": "4",
            "insider": {"owner": "Jane Q Doe", "txs": [{"date": "2026-03-14", "label": "Sale", "shares": 1200, "price": price}]}}


def read(price, page=FAKE_FORM):
    reply = mock.Mock(content=page.encode("utf-8"))
    with mock.patch.object(sec_crawler, "get", return_value=reply):
        return sec_crawler.read_form4_document(filing(price))


class Form4DocumentTests(unittest.TestCase):
    def test_trade_row_found_and_checked(self):
        d = read(45.67)
        tx = next(h for h in d["hits"] if h["k"] == "tx0")
        self.assertEqual(tx["nums"], ["1,200", "$45.67"])
        self.assertTrue(tx["checkable"])
        self.assertTrue(tx["verified"])
        self.assertEqual(d["missing"], [])

    def test_name_found_even_with_surname_first(self):
        self.assertIn("own", [h["k"] for h in read(45.67)["hits"]])

    def test_plan_footnote_quoted(self):
        plan = next(h for h in read(45.67)["hits"] if h["k"] == "plan")
        self.assertIn("10b5-1", plan["line"])
        self.assertFalse(plan["checkable"])   # a quote, not a number to check

    def test_wrong_price_is_not_marked_as_matching(self):
        tx = next(h for h in read(50.00)["hits"] if h["k"] == "tx0")
        self.assertFalse(tx["verified"])

    def test_older_layout_with_cells_on_separate_lines(self):
        tx = next(h for h in read(45.67, OLD_LAYOUT_FORM)["hits"] if h["k"] == "tx0")
        self.assertEqual(tx["nums"], ["1,200", "$45.67"])
        self.assertTrue(tx["verified"])

    def test_reports_still_keep_source_line_breaks(self):
        # only Form 4s join source lines; other documents are read exactly as before
        lines, _ = sec_crawler.html_lines("<p>Revenue\n$100</p>")
        self.assertEqual([t for t, _ in lines], ["Revenue", "$100"])
        lines, _ = sec_crawler.html_lines("<p>Revenue\n$100</p>", join_source_lines=True)
        self.assertEqual([t for t, _ in lines], ["Revenue $100"])

    def test_no_trade_rows_means_nothing_shown(self):
        self.assertIsNone(read(45.67, FAKE_FORM.replace("1,200", "999")))


if __name__ == "__main__":
    unittest.main()
