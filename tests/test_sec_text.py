"""
Tests for sources/sec_text.py, using made-up filing text (never real filings).

Run from the project folder:
    python -m unittest discover tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sources import sec_text as st

LONG = " This sentence is here so the paragraph is long enough to count as a real paragraph of text."


def doc(*texts, page=1):
    return [(t, page) for t in texts]


class RedFlags(unittest.TestCase):
    def kinds(self, *texts):
        return [x["kind"] for x in st.red_flags(doc(*texts))]

    # real problems, worded the way companies state them
    def test_going_concern(self):
        self.assertEqual(self.kinds("Management concluded that there is substantial doubt about the Company's ability to continue as a going concern."),
                         ["going_concern"])

    def test_material_weakness_identified(self):
        self.assertEqual(self.kinds("During the quarter we identified a material weakness in our internal control over financial reporting."),
                         ["material_weakness"])

    def test_not_effective_because_of_weakness_still_counts(self):
        self.assertEqual(self.kinds("Our disclosure controls were not effective because of the material weakness described below."),
                         ["material_weakness"])

    def test_restatement(self):
        self.assertEqual(self.kinds("The Company restated its previously issued consolidated financial statements for 2025."),
                         ["restatement"])

    def test_covenant(self):
        self.assertEqual(self.kinds("As of September 30, 2026, we were not in compliance with the leverage ratio covenant in our credit facility."),
                         ["covenant"])

    def test_quote_and_page_are_kept(self):
        x = st.red_flags([("We identified a material weakness in revenue controls.", 42)])[0]
        self.assertEqual(x["page"], 42)
        self.assertIn("material weakness", x["quote"])
        self.assertEqual(x["strength"], "high")

    # wording that is NOT a problem (each one was found in real filings while calibrating)
    def test_denial_is_ignored(self):
        self.assertEqual(self.kinds("Management did not identify any material weakness in internal control."), [])

    def test_maybe_language_is_ignored(self):
        self.assertEqual(self.kinds("A failure of these systems could severely impact our ability to operate our business, "
                                    "attract new customers or retain existing ones, or result in a material weakness."), [])

    def test_cover_page_checkbox_is_ignored(self):
        self.assertEqual(self.kinds("Indicate by check mark whether any of those error corrections are restatements that required a recovery analysis."), [])

    def test_auditor_procedure_wording_is_ignored(self):
        self.assertEqual(self.kinds("Our audit included assessing the risk that a material weakness exists."), [])

    def test_document_titles_are_not_restatements(self):
        self.assertEqual(self.kinds("Exhibit 10.1 Seventh Restated 2002 Stock Incentive Plan",
                                    "Amended & Restated 2012 Stock Plan",
                                    "Amendment and Restated Guarantee and Equity Contribution Agreement"), [])

    def test_loan_boilerplate_and_lawsuits_are_not_covenant_problems(self):
        self.assertEqual(self.kinds("The Indenture contains customary covenants and events of default, including breach of other obligations.",
                                    "Plaintiff asserts breach of fiduciary duty and breach of implied covenant of good faith."), [])

    def test_at_most_three_quotes_per_kind(self):
        line = "We identified a material weakness in our controls."
        self.assertEqual(len(st.red_flags(doc(*[line] * 6))), 3)


class RiskFactors(unittest.TestCase):
    def test_section_is_found_and_table_of_contents_skipped(self):
        lines = doc("Item 1A. Risk Factors 12", "Item 1B. Unresolved Staff Comments 30",          # table of contents
                    "Item 1A. Risk Factors", "Our supply chain is concentrated in a few regions." + LONG,
                    "Competition is intense in every market we serve." + LONG, "Item 1B. Unresolved Staff Comments")
        paras, status = st.risk_factor_paragraphs(lines)
        self.assertEqual(status, "ok")
        self.assertEqual(len(paras), 2)

    def test_pointer_to_another_page_is_not_found(self):
        lines = doc("Item 1A. Risk Factors", "Page 45", "Item 2. Unregistered Sales of Equity Securities")
        self.assertEqual(st.risk_factor_paragraphs(lines), ([], "not found"))

    def test_compare_finds_added_and_removed(self):
        old = doc("Our supply chain is concentrated in a few regions of the world.", "We depend on one large customer for most of our yearly sales.")
        new = doc("Our supply chain is concentrated in a few regions of the world.", "New export rules could limit chip sales to some countries.")
        out = st.compare_paragraphs(new, old)
        self.assertEqual([a["text"][:15] for a in out["added"]], ["New export rule"])
        self.assertEqual([r["text"][:15] for r in out["removed"]], ["We depend on on"])
        self.assertEqual((out["n_added"], out["n_removed"], out["kept"]), (1, 1, 1))

    def test_small_wording_edits_are_not_changes(self):
        old = doc("Our supply chain is concentrated in a few regions of the world.")
        new = doc("Our supply chain is concentrated in a few regions of the globe.")
        out = st.compare_paragraphs(new, old)
        self.assertEqual((out["added"], out["removed"]), ([], []))

    def test_new_year_numbers_are_not_changes(self):
        old = doc("In fiscal 2025 about 40% of our revenue came from customers outside the United States.")
        new = doc("In fiscal 2026 about 43% of our revenue came from customers outside the United States.")
        self.assertEqual(st.compare_paragraphs(new, old)["n_added"], 0)

    def test_a_page_break_inside_a_paragraph_is_not_a_change(self):
        # the real bug: one paragraph split over two pages read as one paragraph added and one removed
        old = [("We have grown rapidly since our founding, helped by strong markets and new customers.", 4)]
        new = [("We have grown rapidly since our founding, helped by", 4), ("strong markets and new customers.", 5)]
        out = st.compare_paragraphs(new, old)
        self.assertEqual((out["n_added"], out["n_removed"]), (0, 0))

    def test_neighbouring_new_sentences_become_one_passage(self):
        old = doc("Our supply chain is concentrated in a few regions of the world.")
        new = doc("Our supply chain is concentrated in a few regions of the world. New export rules could limit chip sales to "
                  "some countries. Tariffs on imported parts could raise what our products cost to make.")
        out = st.compare_paragraphs(new, old)
        self.assertEqual((out["n_added"], len(out["added"])), (2, 1))


class PressRelease(unittest.TestCase):
    INDEX = ('<tr><td scope="row">1</td><td scope="row">8-K</td><td scope="row"><a href="/Archives/x/de-8k.htm">de-8k.htm</a></td><td scope="row">8-K</td></tr>'
             '<tr><td scope="row">2</td><td scope="row">Press</td><td scope="row"><a href="/Archives/x/de-ex99d1.htm">de-ex99d1.htm</a></td><td scope="row">EX-99.1</td></tr>'
             '<tr><td scope="row">3</td><td scope="row"></td><td scope="row"><a href="/Archives/x/logo.jpg">logo.jpg</a></td><td scope="row">GRAPHIC</td></tr>')

    def test_finds_ex_99_1(self):
        ex = st.exhibits_from_index(self.INDEX)
        self.assertEqual(st.pick_press_release(ex), ("/Archives/x/de-ex99d1.htm", "de-ex99d1.htm", "EX-99.1"))

    def test_no_press_release(self):
        self.assertIsNone(st.pick_press_release([("/a/logo.jpg", "logo.jpg", "GRAPHIC")]))


if __name__ == "__main__":
    unittest.main()
