"""Tests for research/event_study.py: made-up prices and findings only."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import event_study as es   # noqa: E402
import timing   # noqa: E402

DAYS = ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14"]


def store(x_closes, x_opens=None, extra=None):
    spy = {d: {"o": 100.0, "c": 100.0} for d in DAYS}   # SPY flat: excess = the stock's own return
    x = {d: {"o": (x_opens or {}).get(d, c), "c": c} for d, c in zip(DAYS, x_closes)}
    for d, more in (extra or {}).items():
        x[d].update(more)
    return {"closes": {"SPY": spy, "X": x}}


def finding(day="2026-12-08", rule="large_sale", ticker="X", docs=("a1",)):
    return {"rule": rule, "ticker": ticker, "docs": list(docs), "public_at": timing.end_of_day(day).isoformat()}


class EventStudyTest(unittest.TestCase):
    def test_entry_is_next_open_and_return_from_it(self):
        st = store([10, 10, 11, 12, 12, 12], {"2026-12-09": 10.0})
        r = es.measure([finding("2026-12-08")], st)[0]
        self.assertEqual(r["entry"], "2026-12-09")
        self.assertAlmostEqual(r["excess"][1], 0.10)          # open 10 -> close 11
        self.assertAlmostEqual(r["excess"][5] if 5 in r["excess"] else None, None)   # not enough days saved
        self.assertIn(5, r["missing"])

    def test_split_inside_the_window_is_not_a_loss(self):
        st = store([10, 10, 10, 1, 1, 1], extra={"2026-12-10": {"split": 10.0, "o": 1.0}})
        r = es.measure([finding("2026-12-07")], st)[0]
        self.assertAlmostEqual(r["excess"][1], 0.0)
        rows = es.price_rows(st, "X")
        self.assertAlmostEqual(es.window_return(rows, 1, 4), 0.0)

    def test_missing_day_leaves_window_out(self):
        st = store([10, 10, 11, 12, 12, 12])
        del st["closes"]["X"]["2026-12-10"]
        r = es.measure([finding("2026-12-07")], st)[0]
        self.assertIn(1, r["excess"])
        self.assertIn(5, r["missing"])

    def test_look_ahead_is_an_error(self):
        with self.assertRaises(timing.LookAhead):
            timing.check_window("2026-12-09", ["2026-12-08", "2026-12-09"])

    def test_overlapping_events_count_once(self):
        rows = [{"rule": "r", "ticker": "X", "entry": "2026-12-08", "excess": {5: 0.1}},
                {"rule": "r", "ticker": "X", "entry": "2026-12-09", "excess": {5: 0.2}},
                {"rule": "r", "ticker": "Y", "entry": "2026-12-09", "excess": {5: 0.3}}]
        kept = es.drop_overlaps(rows, 5, DAYS)
        self.assertEqual([(r["ticker"], r["entry"]) for r in kept], [("X", "2026-12-08"), ("Y", "2026-12-09")])
        self.assertEqual(len(es.drop_overlaps(rows[:2], 1, DAYS)), 2)   # a 1-day window doesn't reach the next day

    def test_live_wins_over_replayed(self):
        merged = es.merge([finding()], [{**finding(), "source": "replayed"}, {**finding(docs=("b",)), "source": "replayed"}])
        self.assertEqual([m["source"] for m in merged], ["live", "replayed"])

    def test_small_sample_flagged(self):
        measured = [{"rule": "r", "ticker": "X", "entry": "2025-06-0" + str(i), "excess": {1: 0.01, 5: 0.0, 20: 0.0}, "source": "replayed"}
                    for i in range(1, 6)]
        s = es.summarize(measured, [f"2025-06-0{i}" for i in range(1, 10)], held_out=False)
        self.assertTrue(s["r"][1]["too_small"])
        self.assertEqual(s["r"][1]["n"], 5)


if __name__ == "__main__":
    unittest.main()
