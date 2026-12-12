"""Tests for the simulated paper strategy (paper/). Made-up prices and findings only. Fake money, no orders."""
import unittest

import timing
from paper import engine, strategy as S

DAYS = [f"2026-03-{d:02d}" for d in (2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 25, 26, 27,
                                     30, 31)] + [f"2026-04-{d:02d}" for d in (1, 2, 3, 6, 7, 8)]


def flat_store(price=100.0, extra=None):
    st = {"closes": {"SPY": {d: {"o": 500.0, "c": 500.0} for d in DAYS}, "X": {d: {"o": price, "c": price} for d in DAYS}}}
    for d, more in (extra or {}).items():
        st["closes"]["X"][d].update(more)
    return st


def finding(day="2026-03-02", rule="insider_cluster", strength="high", ticker="X"):
    return {"rule": rule, "strength": strength, "ticker": ticker, "sector": "Tech", "docs": [f"{ticker}{day}"],
            "public_at": timing.end_of_day(day).isoformat(), "text": "made up", "link": ""}


class PaperTest(unittest.TestCase):
    def test_only_written_rules_act(self):
        self.assertIsNotNone(S.rule_for(finding()))
        self.assertIsNone(S.rule_for(finding(rule="large_sale")))
        self.assertIsNone(S.rule_for(finding(rule="first_buy", strength="low")))

    def test_fill_is_next_open_never_before(self):
        orders = engine.plan_orders([finding("2026-03-02")], DAYS)
        self.assertEqual(orders[0]["fill_day"], "2026-03-03")
        r = engine.simulate(orders, flat_store(), DAYS)
        opened = [t for t in r["trades"] if t["kind"] == "open"][0]
        self.assertEqual(opened["day"], "2026-03-03")

    def test_costs_and_size(self):
        r = engine.simulate(engine.plan_orders([finding()], DAYS), flat_store(), DAYS)
        o = [t for t in r["trades"] if t["kind"] == "open"][0]
        self.assertAlmostEqual(o["price"], 100.0 * (1 + S.cost_rate()))
        self.assertEqual(o["shares"], int(S.START_CASH * S.SIZE // o["price"]))

    def test_closed_after_hold_days_and_flat_price_loses_only_costs(self):
        r = engine.simulate(engine.plan_orders([finding()], DAYS), flat_store(), DAYS)
        c = [t for t in r["trades"] if t["kind"] == "close"][0]
        self.assertEqual(DAYS.index(c["day"]) - DAYS.index("2026-03-03"), S.HOLD_DAYS)
        self.assertLess(c["pnl"], 0)
        self.assertGreater(r["cash"], S.START_CASH * 0.99)

    def test_stop(self):
        drop = {d: {"o": 80.0, "c": 80.0} for d in DAYS[3:]}
        r = engine.simulate(engine.plan_orders([finding()], DAYS), flat_store(extra=drop), DAYS)
        c = [t for t in r["trades"] if t["kind"] == "close"][0]
        self.assertIn("stop", c["why"])
        self.assertEqual(c["day"], DAYS[4])   # the close under the stop was DAYS[3]; closed at the next open

    def test_one_position_per_company_and_cash_never_negative(self):
        fs = [finding("2026-03-02"), finding("2026-03-03"), finding("2026-03-04", ticker="Y")]
        st = flat_store()
        st["closes"]["Y"] = {d: {"o": 1e9, "c": 1e9} for d in DAYS}   # too dear for 5% of equity
        r = engine.simulate(engine.plan_orders(fs, DAYS), st, DAYS)
        skips = [t["skip"] for t in r["trades"] if t["kind"] == "skipped"]
        self.assertIn("already holding a simulated position in this company", skips)
        self.assertIn("not enough simulated cash", skips)
        self.assertTrue(all(e["cash"] >= 0 for e in r["equity"]))

    def test_split_keeps_value(self):
        split = {d: {"o": 10.0, "c": 10.0} for d in DAYS[5:]}
        split[DAYS[5]]["split"] = 10.0
        r = engine.simulate(engine.plan_orders([finding()], DAYS), flat_store(extra=split), DAYS)
        self.assertAlmostEqual(r["equity"][6]["equity"], r["equity"][4]["equity"], places=0)

    def test_sector_cap(self):
        fs = [finding("2026-03-02", ticker=t) for t in "ABCDEF"]
        st = flat_store()
        for t in "ABCDEF":
            st["closes"][t] = st["closes"]["X"]
        r = engine.simulate(engine.plan_orders(fs, DAYS), st, DAYS)
        self.assertEqual(sum(1 for t in r["trades"] if t["kind"] == "open"), int(S.MAX_SECTOR / S.SIZE))


class WeeklyTest(unittest.TestCase):
    def test_week_summary_says_simulated_and_never_buy(self):
        import tempfile
        from datetime import date
        from pathlib import Path
        from paper import weekly
        eq = [{"day": "2026-12-04", "equity": 100000, "spy": 600}, {"day": "2026-12-08", "equity": 101000, "spy": 606}]
        tr = [{"kind": "open", "day": "2026-12-08", "ticker": "AAA", "shares": 10, "price": 50.0, "why": "insider cluster"}]
        with tempfile.TemporaryDirectory() as d:
            path = weekly.write_week(Path(d), tr, eq, {"started": "2026-12-01", "summary": {"return": .01}, "positions": {"AAA": {}}},
                                     today=date(2026, 12, 10))
            text = path.read_text()
        self.assertEqual(path.name, "2026-12-07.md")   # the week's Monday
        self.assertIn("simulated", text.lower())
        self.assertIn("+1.0%", text)                  # from last week's close to this week's last mark
        self.assertNotRegex(text.lower(), r"\bbuy\b|\bsell\b")
        self.assertEqual(weekly.fill_lines(tr), ["Simulated position opened in AAA (10 shares at $50.00)"])


if __name__ == "__main__":
    unittest.main()
