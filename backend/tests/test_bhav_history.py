"""2026-12-12: stocks that stopped trading (delisted / merged) are rebuilt from NSE's bhavcopy into the daily archive; a stock that only
changed its name is skipped (its history is already archived under the new name)."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from markets.equity import bhav_history as B

HEAD = "SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, CLOSE_PRICE, AVG_PRICE, TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER\n"


def row(sym, close, vol, lacs=500, series="EQ"):
    return f"{sym}, {series}, 01-Jan-2024, {close}, {close}, {close}, {close}, {close}, {close}, {close}, {vol}, {lacs}, 1, 1, 1\n"


class Parse(unittest.TestCase):
    def test_eq_rows_in_rupees(self):
        df = B.parse(HEAD + row("HDFC", 1600.5, 1000) + row("X", 10, 5, series="BE"))
        self.assertEqual(df["sym"].tolist(), ["HDFC"])
        self.assertEqual(float(df["turnover"].iloc[0]), 500 * 1e5)

    def test_garbage_is_empty(self):
        self.assertTrue(B.parse("<html>blocked</html>").empty)


class Build(unittest.TestCase):
    def test_gone_written_renamed_skipped_known_untouched(self):
        tmp = Path(tempfile.mkdtemp()); full, daily = tmp / "full", tmp / "daily"
        full.mkdir(); daily.mkdir()
        for i, day in enumerate(["2024-01-01", "2024-01-02"]):
            B.parse(HEAD + row("HDFC", 1600 + i, 1000 + i) + row("OLDNAME", 50 + i, 77 + i) + row("INFY", 1500, 9)
                    + row("TINY", 5, 5, lacs=1) + row("RENAMED", 9, 9) + row("GOLDBEES", 60, 999)).to_csv(full / f"{day}.csv.gz", index=False)
        pd.DataFrame({"timestamp": ["2024-01-02T00:00:00+05:30"], "open": [51], "high": [51], "low": [51], "close": [51.0], "volume": [78],
                      "oi": [""]}).to_csv(daily / "NEWNAME_daily.csv.gz", index=False)          # OLDNAME renamed: same last print
        pd.DataFrame({"timestamp": ["2024-01-02T00:00:00+05:30"], "open": [1], "high": [1], "low": [1], "close": [1.0], "volume": [1],
                      "oi": [""]}).to_csv(daily / "INFY_daily.csv.gz", index=False)
        from unittest import mock
        with mock.patch.object(B, "_companies", return_value={"HDFC", "OLDNAME", "TINY", "RENAMED", "INFY"}), \
             mock.patch.object(B, "_old_names", return_value={"RENAMED"}):
            self.assertEqual(B.build(full, daily, log=lambda *a: None), 1)
        got = pd.read_csv(daily / "HDFC_daily.csv.gz")
        self.assertEqual(got["close"].tolist(), [1600, 1601])
        self.assertEqual(got["timestamp"].iloc[0], "2024-01-01T00:00:00+05:30")
        self.assertEqual(pd.read_csv(daily / "INFY_daily.csv.gz")["close"].tolist(), [1.0])            # never overwritten
        self.assertFalse((daily / "OLDNAME_daily.csv.gz").exists())
        self.assertFalse((daily / "TINY_daily.csv.gz").exists())                                      # never busy
        self.assertFalse((daily / "RENAMED_daily.csv.gz").exists())                                   # NSE rename list
        self.assertFalse((daily / "GOLDBEES_daily.csv.gz").exists())                                  # a fund: no results ever                                      # never busy


if __name__ == "__main__":
    unittest.main()
