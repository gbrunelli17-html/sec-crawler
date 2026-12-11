"""Tests for research/replay.py: each past day sees only what was public that day. Made-up data only."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import replay   # noqa: E402


class ReplayTest(unittest.TestCase):
    def test_as_of_hides_later_filings(self):
        gaap = {"Revenues": {"units": {"USD": [{"end": "2024-03-31", "val": 1, "filed": "2024-05-01"},
                                               {"end": "2024-03-31", "val": 2, "filed": "2025-05-01"}]}}}   # a restatement
        cut = replay.as_of(gaap, "2024-06-01")["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
        self.assertEqual([r["val"] for r in cut], [1])

    def test_a_finding_counts_once_on_its_first_day(self):
        out, seen = [], set()
        f = {"rule": "large_sale", "ticker": "X", "docs": ["a"], "date": "2024-01-02"}
        by_acc = {"a": {"date": "2024-01-03", "accession": "a"}}
        replay.keep_first([dict(f)], seen, out, "replayed", by_acc)
        replay.keep_first([dict(f)], seen, out, "replayed", by_acc)
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["public_at"].startswith("2024-01-03T23:59:59"))
        self.assertEqual(out[0]["source"], "replayed")

    def test_insider_replay_never_sees_a_later_form4(self):
        """A sale only becomes "large" against earlier sales; the replay can't use one filed after it."""
        def sale(acc, day, value):
            return {"ticker": "X", "form": "4", "date": day, "accession": acc, "link": acc,
                    "insider": {"owner": f"P{acc}", "role": "", "plan_10b5_1": False,
                                "txs": [{"date": day, "code": "S", "shares": value, "price": 1.0, "value": value,
                                         "owned_after": 1e9, "direct": "D"}]}}
        filings = [sale(f"s{i}", f"2024-01-0{i}", 1000.0) for i in range(1, 6)] + [sale("big", "2024-01-08", 1e8)]
        found = replay.replay_insiders(filings, {"X": "Tech"}, say=lambda s: None)
        big = [f for f in found if f["rule"] == "large_sale"]
        self.assertEqual([f["docs"] for f in big], [["big"]])
        self.assertTrue(big[0]["public_at"].startswith("2024-01-08"))


if __name__ == "__main__":
    unittest.main()
