"""
Tests for reading watchlist.txt (watchlist.py). Made-up lists only.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import watchlist
from sources import news


class WatchlistTests(unittest.TestCase):
    def test_sectors_tickers_and_notes(self):
        sectors, names = watchlist.parse("# my list\n[Big tech]\naapl\nMSFT   # a note\n\n[Travel]\nABNB = Airbnb\n")
        self.assertEqual(sectors, {"Big tech": ["AAPL", "MSFT"], "Travel": ["ABNB"]})
        self.assertEqual(names, {"ABNB": "Airbnb"})

    def test_share_classes(self):
        self.assertEqual(watchlist.parse("[Finance]\nBRK-B\nBF.B\n")[0], {"Finance": ["BRK-B", "BF.B"]})

    def test_tickers_before_any_sector_go_in_other(self):
        self.assertEqual(watchlist.parse("XOM\n")[0], {"Other": ["XOM"]})

    def test_mistakes_say_which_line(self):
        for text, words in (("[Tech]\nAAPL\nAAPL\n", "line 3: AAPL is already listed on line 2"),
                            ("[Tech]\nApple Inc\n", "line 2"),
                            ("[]\nAAPL\n", "line 1"),
                            ("# nothing here\n", "no companies")):
            with self.assertRaises(watchlist.WatchlistError) as e:
                watchlist.parse(text)
            self.assertIn(words, str(e.exception))

    def test_the_real_list_reads(self):
        sectors, _ = watchlist.load(ROOT / "watchlist.txt")
        self.assertGreater(sum(map(len, sectors.values())), 0)

    def test_a_name_gives_a_new_company_news_words(self):
        saved = dict(news.TERMS)
        try:
            news.add_names({"ABNB": "Airbnb"})
            self.assertEqual(news.query("ABNB").split(" sourcelang")[0], '"Airbnb"')
        finally:
            news.TERMS.clear()
            news.TERMS.update(saved)


if __name__ == "__main__":
    unittest.main()
