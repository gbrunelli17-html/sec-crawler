"""
Tests for the findings rules, using made-up companies and numbers only (never your real data).

Run from the project folder:
    python -m unittest discover tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so "import findings" finds ../findings/
from findings import rules as fd

SECTORS = {"AAA": "Tools", "BBB": "Tools", "CCC": "Tools", "DDD": "Tools", "EEE": "Pairs", "FFF": "Pairs"}
FLAGGED = {"2.05": "Layoffs or restructuring costs", "4.01": "Changed auditors"}
# the insider rules only turn recent trades into findings (fd.INSIDER_RECENT), so tests that use fixed 2026 dates
# pass a fixed "today" close to them, instead of depending on the real calendar
TODAY = date(2026, 8, 15)


# ---- builders for fake filings, shaped like the ones the crawler saves ----

def form4(ticker, acc, owner, txs, plan=None, filed=None):
    """txs: list of (date, code, shares, price)."""
    return {"ticker": ticker, "form": "4", "accession": acc, "date": filed or txs[0][0],
            "link": f"https://example.test/{acc}", "read": True,
            "insider": {"owner": owner, "role": "", "plan_10b5_1": plan,
                        "txs": [{"date": d, "code": c, "kind": {"P": "buy", "S": "sale"}.get(c, "other"),
                                 "shares": s, "price": p, "value": s * p} for d, c, s, p in txs]}}


def number(label, before, now, end="2026-09-30", start="2026-07-01"):
    return {"label": label, "unit": "USD", "kind": "flow", "before": before, "now": now, "now_end": end,
            "now_start": start, "pct": (now - before) / abs(before) * 100}


def report(ticker, filed, numbers, form="10-Q"):
    return {"ticker": ticker, "form": form, "accession": f"{ticker}-{filed}", "date": filed,
            "link": f"https://example.test/{ticker}-{filed}", "read": True, "numbers": numbers}


def eight_k(ticker, filed, items):
    return {"ticker": ticker, "form": "8-K", "accession": f"{ticker}-8k-{filed}", "date": filed,
            "link": f"https://example.test/{ticker}-8k", "items": items}


class InsiderCluster(unittest.TestCase):
    def test_two_insiders_within_30_days(self):
        fs = [form4("AAA", "a1", "Ann", [("2026-03-01", "P", 1000, 50)]),
              form4("AAA", "a2", "Bob", [("2026-03-20", "P", 1000, 50)])]
        out = fd.insider_clusters(fs, SECTORS, today=TODAY)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["strength"], "medium")
        self.assertEqual(out[0]["date"], "2026-03-20")
        self.assertIn("not a complete trading history", out[0]["note"])

    def test_same_insider_twice_is_not_a_cluster(self):
        fs = [form4("AAA", "a1", "Ann", [("2026-03-01", "P", 1000, 50)]),
              form4("AAA", "a2", "Ann", [("2026-03-05", "P", 1000, 50)])]
        self.assertEqual(fd.insider_clusters(fs, SECTORS, today=TODAY), [])

    def test_too_far_apart(self):
        fs = [form4("AAA", "a1", "Ann", [("2026-03-01", "P", 1000, 50)]),
              form4("AAA", "a2", "Bob", [("2026-04-15", "P", 1000, 50)])]
        self.assertEqual(fd.insider_clusters(fs, SECTORS, today=TODAY), [])

    def test_sales_and_grants_dont_count(self):
        fs = [form4("AAA", "a1", "Ann", [("2026-03-01", "S", 1000, 50)]),
              form4("AAA", "a2", "Bob", [("2026-03-02", "A", 1000, 0)])]
        self.assertEqual(fd.insider_clusters(fs, SECTORS, today=TODAY), [])

    def test_three_insiders_is_high(self):
        fs = [form4("AAA", f"a{i}", name, [(f"2026-03-0{i}", "P", 100, 10)]) for i, name in enumerate(["Ann", "Bob", "Cy"], 1)]
        self.assertEqual(fd.insider_clusters(fs, SECTORS, today=TODAY)[0]["strength"], "high")

    def test_big_total_is_high(self):
        fs = [form4("AAA", "a1", "Ann", [("2026-03-01", "P", 20000, 50)]),
              form4("AAA", "a2", "Bob", [("2026-03-02", "P", 1, 50)])]
        self.assertEqual(fd.insider_clusters(fs, SECTORS, today=TODAY)[0]["strength"], "high")   # $1M+ in total

    def test_big_holder_reporting_other_company_is_ignored(self):
        f1 = form4("AAA", "a1", "Ann", [("2026-03-01", "P", 1000, 50)])
        f2 = form4("AAA", "a2", "Bob", [("2026-03-02", "P", 1000, 50)])
        f2["insider"]["other_issuer"] = "Some Other Co"
        self.assertEqual(fd.insider_clusters([f1, f2], SECTORS, today=TODAY), [])


class LargeSale(unittest.TestCase):
    def normal_sales(self):
        return [form4("BBB", f"n{i}", "Ann", [(f"2026-0{i}-10", "S", 1000, 100)]) for i in range(1, 6)]   # $100K each

    def big(self, times, plan=None):
        """One sale `times` the size of the normal $100K ones."""
        return form4("BBB", "big", "Bob", [("2026-08-01", "S", 1000 * times, 100)], plan=plan)

    def test_high_multiple_is_high(self):
        fs = self.normal_sales() + [self.big(fd.SALE_HIGH_X, plan=False)]
        out = fd.large_sales(fs, SECTORS, today=TODAY)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["strength"], "high")
        self.assertIn("does not mark it", out[0]["text"])

    def test_10b5_1_plan_ranks_lower(self):
        fs = self.normal_sales() + [self.big(fd.SALE_HIGH_X, plan=True)]
        out = fd.large_sales(fs, SECTORS, today=TODAY)
        self.assertEqual(out[0]["strength"], "medium")
        self.assertIn("pre-planned 10b5-1", out[0]["text"])
        self.assertIn("lowered", out[0]["strength_why"])

    def test_plan_not_stated_says_so(self):
        fs = self.normal_sales() + [self.big(fd.SALE_MEDIUM_X)]
        out = fd.large_sales(fs, SECTORS, today=TODAY)
        self.assertEqual(out[0]["strength"], "medium")
        self.assertIn("doesn't say", out[0]["text"])

    def test_split_lines_add_up_to_one_sale(self):
        # one Form 4 with SALE_HIGH_X lines of $100K each counts as one big sale
        big = form4("BBB", "big", "Bob", [("2026-08-01", "S", 1000, 100)] * fd.SALE_HIGH_X)
        out = fd.large_sales(self.normal_sales() + [big], SECTORS, today=TODAY)
        self.assertEqual(len(out), 1)
        self.assertIn(fd.money(100_000 * fd.SALE_HIGH_X), out[0]["text"])

    def test_needs_enough_other_sales(self):
        fs = self.normal_sales()[:3] + [self.big(fd.SALE_HIGH_X)]
        self.assertEqual(fd.large_sales(fs, SECTORS, today=TODAY), [])

    def test_normal_sale_is_not_flagged(self):
        self.assertEqual(fd.large_sales(self.normal_sales(), SECTORS, today=TODAY), [])

    def test_just_under_the_bar_is_not_flagged(self):
        self.assertEqual(fd.large_sales(self.normal_sales() + [self.big(fd.SALE_MEDIUM_X - 1)], SECTORS, today=TODAY), [])

    def test_only_earlier_sales_are_compared(self):
        # 2 sales before the big one and 3 after: only the 2 earlier ones may be used, which is too few
        early = [form4("BBB", f"e{i}", "Ann", [(f"2026-0{i}-10", "S", 1000, 100)]) for i in (1, 2)]
        late = [form4("BBB", f"l{i}", "Ann", [(f"2026-1{i}-10", "S", 1000, 100)]) for i in (0, 1, 2)]
        big = form4("BBB", "big", "Bob", [("2026-03-01", "S", 1000 * fd.SALE_HIGH_X, 100)])
        self.assertEqual(fd.large_sales(early + [big] + late, SECTORS, today=TODAY), [])

    def test_count_and_percentile_are_shown(self):
        out = fd.large_sales(self.normal_sales() + [self.big(fd.SALE_HIGH_X)], SECTORS, today=TODAY)
        nums = dict(out[0]["numbers"])
        self.assertEqual(nums["Earlier sales compared"], "5")
        self.assertEqual(nums["Percentile among earlier sales"], "bigger than 100% of them")
        self.assertIn("earlier", out[0]["text"])


class RevenueProfitSplit(unittest.TestCase):
    def test_revenue_up_income_down(self):
        f = report("AAA", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 20, 10)])
        out = fd.revenue_profit_split([f], SECTORS)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["strength"], "high")        # +20% vs -50% = 70 points apart
        self.assertIn("rose 20.0%", out[0]["text"])
        self.assertIn("net income fell 50.0%", out[0]["text"])

    def test_same_direction_is_nothing(self):
        f = report("AAA", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 20, 25)])
        self.assertEqual(fd.revenue_profit_split([f], SECTORS), [])

    def test_tiny_moves_are_ignored(self):
        f = report("AAA", "2026-10-30", [number("Revenue", 100, 102), number("Net income", 20, 19)])
        self.assertEqual(fd.revenue_profit_split([f], SECTORS), [])

    def test_reverse_direction_counts_too(self):
        f = report("AAA", "2026-10-30", [number("Revenue", 100, 90), number("Operating income", 10, 11)])
        out = fd.revenue_profit_split([f], SECTORS)
        self.assertEqual(out[0]["strength"], "medium")      # -10% vs +10% = 20 points apart (medium starts at 20)

    def test_loss_is_described_with_amounts_not_percent(self):
        f = report("AAA", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 10, -5)])
        self.assertIn("went from $10 to -$5", fd.revenue_profit_split([f], SECTORS)[0]["text"])

    def test_different_periods_are_not_compared(self):
        f = report("AAA", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 20, 10, end="2026-06-30")])
        self.assertEqual(fd.revenue_profit_split([f], SECTORS), [])

    def test_only_latest_report_is_used(self):
        old = report("AAA", "2026-05-01", [number("Revenue", 100, 120), number("Net income", 20, 10)])
        new = report("AAA", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 20, 25)])
        self.assertEqual(fd.revenue_profit_split([old, new], SECTORS), [])


class SectorOutlier(unittest.TestCase):
    def test_far_above_median(self):
        fs = [report("AAA", "2026-10-30", [number("Revenue", 100, 105)]),   # +5%
              report("BBB", "2026-10-30", [number("Revenue", 100, 110)]),   # +10%
              report("CCC", "2026-10-30", [number("Revenue", 100, 108)]),   # +8%
              report("DDD", "2026-10-30", [number("Revenue", 100, 160)])]   # +60%
        stats = {}
        out = fd.sector_outliers(fs, SECTORS, stats)
        self.assertEqual([f["ticker"] for f in out], ["DDD"])
        self.assertEqual(out[0]["strength"], "high")        # median is +9%, so 51 points above
        self.assertAlmostEqual(stats["Tools"]["median"], 9.0)

    def test_small_sector_is_skipped_with_a_reason(self):
        fs = [report("EEE", "2026-10-30", [number("Revenue", 100, 300)]),
              report("FFF", "2026-10-30", [number("Revenue", 100, 101)])]
        stats = {}
        self.assertEqual(fd.sector_outliers(fs, SECTORS, stats), [])
        self.assertIn("needs 3", stats["Pairs"]["skipped"])

    def test_missing_companies_are_listed(self):
        fs = [report(t, "2026-10-30", [number("Revenue", 100, 100 + g)]) for t, g in [("AAA", 5), ("BBB", 6), ("CCC", 70)]]
        out = fd.sector_outliers(fs, SECTORS)
        self.assertIn("DDD", out[0]["note"])


class EightKNearTrades(unittest.TestCase):
    def test_flagged_8k_with_sale_5_days_before(self):
        fs = [eight_k("AAA", "2026-06-10", "2.05,9.01"),
              form4("AAA", "s1", "Ann", [("2026-06-05", "S", 1000, 100)])]
        out = fd.insider_trades_near_8k(fs, SECTORS, FLAGGED)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["strength"], "medium")
        self.assertIn("5 days before it", out[0]["text"])
        self.assertIn("Layoffs", out[0]["text"])

    def test_unflagged_8k_is_ignored(self):
        fs = [eight_k("AAA", "2026-06-10", "2.02,9.01"),
              form4("AAA", "s1", "Ann", [("2026-06-09", "S", 1000, 100)])]
        self.assertEqual(fd.insider_trades_near_8k(fs, SECTORS, FLAGGED), [])

    def test_far_trades_and_other_companies_are_ignored(self):
        fs = [eight_k("AAA", "2026-06-10", "4.01"),
              form4("AAA", "s1", "Ann", [("2026-08-01", "S", 1000, 100)]),
              form4("BBB", "s2", "Bob", [("2026-06-10", "S", 1000, 100)])]
        self.assertEqual(fd.insider_trades_near_8k(fs, SECTORS, FLAGGED), [])

    def test_twenty_days_is_low(self):
        fs = [eight_k("AAA", "2026-06-10", "4.01"),
              form4("AAA", "p1", "Ann", [("2026-06-30", "P", 1000, 100)])]
        out = fd.insider_trades_near_8k(fs, SECTORS, FLAGGED)
        self.assertEqual(out[0]["strength"], "low")
        self.assertIn("20 days after it", out[0]["text"])


class Together(unittest.TestCase):
    def test_ranked_by_strength_then_date(self):
        fake = [{"strength": "low", "date": "2026-12-01"}, {"strength": "high", "date": "2026-01-01"},
                {"strength": "high", "date": "2026-05-01"}, {"strength": "medium", "date": "2026-11-01"}]
        self.assertEqual([(f["strength"], f["date"]) for f in fd.rank(fake)],
                         [("high", "2026-05-01"), ("high", "2026-01-01"), ("medium", "2026-11-01"), ("low", "2026-12-01")])

    def test_every_finding_has_the_required_fields(self):
        fs = [form4("AAA", "a1", "Ann", [("2026-03-01", "P", 1000, 50)]),
              form4("AAA", "a2", "Bob", [("2026-03-20", "P", 1000, 50)]),
              report("AAA", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 20, 10)])]
        found, _ = fd.build_findings(fs, SECTORS, FLAGGED)
        self.assertTrue(found)
        for f in found:
            for key in ("ticker", "date", "text", "numbers", "link", "strength", "strength_why", "rule_text", "chart", "docs"):
                self.assertTrue(f[key], f"{key} is empty in {f['rule']}")
            self.assertIn(f["strength"], ("low", "medium", "high"))

    def test_a_broken_rule_does_not_stop_the_rest(self):
        broken = {"ticker": "AAA", "form": "4", "accession": "x", "date": "2026-01-01", "link": "", "insider": {"txs": None}}
        good = report("AAA", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 20, 10)])
        import contextlib, io
        said = io.StringIO()
        with contextlib.redirect_stdout(said):   # the "failed and was skipped" lines are expected here; keep them off the screen
            found, _ = fd.build_findings([broken, good], SECTORS, FLAGGED)
        self.assertEqual([f["rule"] for f in found], ["revenue_profit_split"])
        self.assertIn("failed and was skipped", said.getvalue())

    def test_unwatched_companies_are_left_out(self):
        fs = [report("ZZZ", "2026-10-30", [number("Revenue", 100, 120), number("Net income", 20, 10)])]
        self.assertEqual(fd.build_findings(fs, SECTORS, FLAGGED)[0], [])


def scanned(ticker, filed, added=0, removed=0, kept=20, flags=(), status="ok"):
    """A report the crawler has read the words of (what sec_crawler.scan_report_text saves)."""
    r = report(ticker, filed, [])
    para = lambda i: {"text": f"Made-up risk paragraph number {i} about supply chains and other things.", "page": 10 + i}
    r["text_scan"] = {"v": 1, "flags": list(flags),
                      "rf": {"status": status, "against_date": "2026-07-30", "added": [para(i) for i in range(added)],
                             "removed": [para(i) for i in range(removed)], "n_added": added, "n_removed": removed, "kept": kept}}
    return r


def flag(kind, strength, page=5):
    return {"kind": kind, "label": kind.replace("_", " ").capitalize(), "strength": strength,
            "phrase": kind, "quote": f"We concluded there is a {kind} (made-up).", "page": page}


class RiskFactorChanges(unittest.TestCase):
    def test_strength_follows_share_of_section_that_is_new(self):
        for added, kept, want in ((5, 95, "low"), (10, 90, "medium"), (30, 70, "high")):
            found = fd.risk_factor_changes([scanned("AAA", "2026-10-30", added=added, kept=kept)], SECTORS)
            self.assertEqual(found[0]["strength"], want, (added, kept))

    def test_a_couple_of_sentences_is_always_low(self):
        found = fd.risk_factor_changes([scanned("AAA", "2026-10-30", added=fd.RF_MIN_NEW - 1, kept=1)], SECTORS)
        self.assertEqual(found[0]["strength"], "low")

    def test_no_change_no_finding(self):
        self.assertEqual(fd.risk_factor_changes([scanned("AAA", "2026-10-30")], SECTORS), [])

    def test_section_not_found_is_never_a_finding(self):
        self.assertEqual(fd.risk_factor_changes([scanned("AAA", "2026-10-30", added=9, status="not found")], SECTORS), [])

    def test_only_the_newest_scanned_report_counts(self):
        fs = [scanned("AAA", "2026-07-30", added=9), scanned("AAA", "2026-10-30", added=1)]
        found = fd.risk_factor_changes(fs, SECTORS)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["date"], "2026-10-30")

    def test_removed_only_still_shows(self):
        found = fd.risk_factor_changes([scanned("AAA", "2026-10-30", removed=2)], SECTORS)
        self.assertEqual((len(found), found[0]["strength"]), (1, "low"))


class RedFlagFindings(unittest.TestCase):
    def test_one_finding_per_kind_with_its_own_strength(self):
        r = scanned("BBB", "2026-10-30", flags=[flag("material_weakness", "high"), flag("material_weakness", "high", 9),
                                                flag("covenant", "medium")])
        found = sorted(fd.red_flag_findings([r], SECTORS), key=lambda f: f["strength"])
        self.assertEqual([f["strength"] for f in found], ["high", "medium"])
        self.assertIn("Times in this document", dict(found[0]["numbers"]))

    def test_press_release_flags_link_to_the_press_release(self):
        k = eight_k("CCC", "2026-11-02", "2.02")
        k["press"] = {"v": 1, "url": "https://example.test/ex99.htm", "flags": [flag("restatement", "medium")]}
        found = fd.red_flag_findings([k], SECTORS)
        self.assertEqual(found[0]["link"], "https://example.test/ex99.htm")
        self.assertIn("press release", found[0]["text"])

    def test_no_flags_no_findings(self):
        self.assertEqual(fd.red_flag_findings([scanned("AAA", "2026-10-30")], SECTORS), [])


class InsiderDetail(unittest.TestCase):
    def sales(self):
        return [form4("BBB", f"n{i}", "Ann", [(f"2026-0{i}-10", "S", 1000, 100)]) for i in range(1, 6)]

    def big(self, after, role=""):
        f = form4("BBB", "big", "Bob", [("2026-08-01", "S", 1000 * fd.SALE_MEDIUM_X, 100)], plan=False)
        f["insider"]["role"] = role
        f["insider"]["txs"][0].update({"owned_after": after, "direct": "D"})
        return f

    def test_selling_most_of_a_stake_raises_the_level(self):
        out = fd.large_sales(self.sales() + [self.big(after=5000)], SECTORS, today=TODAY)   # sold 10,000 of 15,000
        self.assertEqual(out[0]["strength"], "high")
        self.assertIn("67% of their direct holding", out[0]["text"])

    def test_small_share_of_stake_keeps_the_level(self):
        out = fd.large_sales(self.sales() + [self.big(after=990000)], SECTORS, today=TODAY)
        self.assertEqual(out[0]["strength"], "medium")
        self.assertEqual(dict(out[0]["numbers"])["Share of direct holding sold"], "1.0%")

    def test_missing_holding_is_said_not_guessed(self):
        out = fd.large_sales(self.sales() + [self.big(after=None)], SECTORS, today=TODAY)
        self.assertEqual(dict(out[0]["numbers"])["Share of direct holding sold"], "not reported")

    def test_ceo_sale_ranks_higher(self):
        out = fd.large_sales(self.sales() + [self.big(after=990000, role="Chief Executive Officer")], SECTORS, today=TODAY)
        self.assertEqual(out[0]["strength"], "high")
        self.assertIn("seller is the Chief Executive Officer", out[0]["strength_why"])

    def test_first_buy_after_earlier_forms(self):
        fs = [form4("AAA", f"g{i}", "Cara", [(f"2026-0{i}-01", "A", 100, 0)]) for i in (1, 2)]
        fs.append(form4("AAA", "buy", "Cara", [("2026-05-01", "P", 1000, 50)]))
        out = fd.first_buys(fs, SECTORS, today=TODAY)
        self.assertEqual((len(out), out[0]["strength"]), (1, "low"))
        self.assertIn("first buy among this person's 3 saved Form 4s", out[0]["text"])
        self.assertIn("not necessarily first ever", out[0]["note"])

    def test_no_first_buy_without_earlier_history(self):
        fs = [form4("AAA", "buy", "Cara", [("2026-05-01", "P", 1000, 50)])]
        self.assertEqual(fd.first_buys(fs, SECTORS, today=TODAY), [])


class Rarity(unittest.TestCase):
    def test_common_rule_ranks_lower(self):
        found = [fd.make("x", "", t, SECTORS, "2026-01-01", "", [], "l", "high", "high: test", {"type": "none"}) for t in ("AAA", "BBB", "CCC")]
        share = fd.mark_common_rules(found, 6, {})   # 3 of 6 companies = 50%
        self.assertEqual({f["strength"] for f in found}, {"medium"})
        self.assertIn("3 of 6 companies", found[0]["strength_why"])
        self.assertEqual(share["x"]["pct"], 50.0)

    def test_rare_rule_keeps_its_level(self):
        found = [fd.make("x", "", "AAA", SECTORS, "2026-01-01", "", [], "l", "high", "high: test", {"type": "none"})]
        fd.mark_common_rules(found, 6, {})
        self.assertEqual(found[0]["strength"], "high")


if __name__ == "__main__":
    unittest.main()
