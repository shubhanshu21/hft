"""After the generic daily-bar framework was removed (2026-11-10): the website offers exactly the live strategies (breakout_pair removed 2026-12-10) and refuses
anything else up front, instead of reaching code that no longer exists."""
import unittest

from engine import backtest_api as api


class CatalogTest(unittest.TestCase):
    def test_only_the_live_strategies_are_offered(self):
        self.assertEqual({(r["market"], r["name"]) for r in api.catalog()},
                         {("crypto", "dip_reversal"), ("equity", "results_gap"), ("equity", "earnings_drift"),
                          ("equity", "momentum_12_1")})   # momentum: part of RESULTS_GAP since 2026-11-22

    def test_an_old_generic_strategy_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Unknown market or strategy"):
            api.validate({"market": "equity", "strategy": "trend_ema_cross", "start": "2024-01-01", "end": "2025-01-01"})

    def test_the_crypto_page_lists_eleven_coins(self):
        row = next(r for r in api.catalog() if r["name"] == "dip_reversal")
        self.assertNotIn("DOT", row["default_symbols"])
        self.assertEqual(len(row["default_symbols"]), 11)
        self.assertIn("ZEC", row["default_symbols"])                # added 2026-11-20
        self.assertEqual(row["slippage"]["AVAX"], 5.2)               # shown on the Backtest page, in basis points

    def test_breakout_pair_is_refused(self):                     # removed 2026-12-10 (closed since 2026-11-23, not used)
        with self.assertRaisesRegex(ValueError, "Unknown market or strategy"):
            api.validate({"market": "equity", "strategy": "breakout_pair", "capital": 100000, "start": "2024-01-01", "end": "2025-01-01"})


if __name__ == "__main__":
    unittest.main()
