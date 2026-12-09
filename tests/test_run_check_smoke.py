"""
run_check() from start to finish with no companies and every outside source replaced: catches mistakes in how its
steps fit together (like one step reusing another's variable name). No internet; files go to a temporary folder.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler


class RunCheckSmokeTest(unittest.TestCase):
    def test_a_check_with_news_failures_still_prints_its_summary(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            patches = [mock.patch.object(sec_crawler, name, d / f"{name}.json") for name in
                       ("DATA_FILE", "FINDINGS_FILE", "SHORTS_FILE", "SHORT_INTEREST_FILE", "FRAMES_FILE", "NEWS_FILE",
                        "INSIDER_HISTORY_FILE", "HEADLINES_FILE", "HOLDINGS_13F_FILE", "ENERGY_FILE", "PRICES_FILE")]
            patches += [mock.patch.object(sec_crawler, "FINDINGS_LOG_FILE", d / "log.jsonl"),
                        mock.patch.object(sec_crawler, "PREDICTIONS_LOG_FILE", d / "predictions.jsonl"),
                        mock.patch.object(sec_crawler.news_source, "refresh", return_value=(0, 3)),   # 3 news failures
                        mock.patch.object(sec_crawler.short_source, "refresh", return_value=0),
                        mock.patch.object(sec_crawler.short_interest_source, "refresh", return_value=0),
                        mock.patch.object(sec_crawler.frames_source, "refresh", return_value=0),
                        mock.patch.object(sec_crawler.insider_history, "refresh", return_value=0),
                        mock.patch.object(sec_crawler.fed_rss, "fetch", side_effect=OSError("made-up outage")),   # a source that's down
                        mock.patch.object(sec_crawler.gdelt_topics, "fetch", return_value=[]),
                        mock.patch.object(sec_crawler.eia, "refresh", return_value=0),
                        mock.patch.object(sec_crawler.finnhub_news, "fetch", side_effect=KeyError("key missing")),
                        mock.patch.object(sec_crawler.price_source, "refresh", side_effect=KeyError("key missing")),
                        mock.patch.object(sec_crawler.tiingo_prices, "refresh", side_effect=KeyError("key missing")),
                        # nothing in a test may reach the internet: a source that isn't patched above fails loudly
                        mock.patch.object(sec_crawler, "get", side_effect=AssertionError("a test tried to reach the SEC")),
                        mock.patch.object(sec_crawler, "write_dashboard"),
                        mock.patch.dict("os.environ", {"NOTES_FOLDER": "off", "ALERTS": "off"}),
                        mock.patch("builtins.print")]
            started = [p.start() for p in patches]
            try:
                sec_crawler.run_check({})
                fake_print = started[-1]
                printed = " ".join(str(c.args[0]) for c in fake_print.call_args_list if c.args)
            finally:
                for p in reversed(patches):
                    p.stop()
        self.assertIn("Check summary", printed)


if __name__ == "__main__":
    unittest.main()
