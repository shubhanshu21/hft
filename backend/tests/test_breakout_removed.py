"""2026-12-10 (user: "if we are not using it remove it"): equity breakout_pair, its engine, timer and the EQUITY_BREAKOUT account
(closed since 2026-11-23) are gone from the code and the website. Momentum stays (RESULTS_GAP runs it). The account's old rows stay in
the database until the user decides about them."""
import importlib.util
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from core.paths import BACKEND_ROOT
from engine import backtest_api as A
from engine import paper_vs_backtest as P


class TestRemoved(unittest.TestCase):
    def test_code_and_units_are_gone(self):
        self.assertIsNone(importlib.util.find_spec("engine.equity_breakout"))
        self.assertIsNone(importlib.util.find_spec("markets.equity.strategies.tf_daily.breakout_pair"))
        self.assertEqual(list((BACKEND_ROOT / "deploy" / "systemd").glob("hft-equity-breakout.*")), [])

    def test_two_accounts_on_the_website(self):
        self.assertEqual(A.PAPER_ACCOUNTS, [("CRYPTO_DIP_REVERSAL", "Crypto dip-reversal"), ("RESULTS_GAP", "Equity: results gap, drift, momentum")])
        self.assertEqual(A.ACCOUNT_STRATEGIES["RESULTS_GAP"], "results_gap, earnings_drift, momentum_12_1")
        summary = lambda aid: {"account": {"initial_capital": 1e5, "current_capital": 1e5}, "positions": [], "trades": [], "engine": {}}
        o = A.overview(summary=summary)
        self.assertEqual([a["id"] for a in o["accounts"]], ["CRYPTO_DIP_REVERSAL", "RESULTS_GAP"])
        self.assertNotIn("closed", o)

    def test_nightly_check_covers_both_accounts(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "t.db"
            sqlite3.connect(db).close()
            seen = []
            with mock.patch.object(P, "check_account", side_effect=lambda con, a, t, r: seen.append(a) or {}):
                P.run_all(db, date(2026, 11, 24))
        self.assertEqual(seen, ["CRYPTO_DIP_REVERSAL", "RESULTS_GAP"])

    def test_momentum_loads_through_earnings_drift(self):
        from markets.equity.strategies.tf_daily.momentum_12_1 import strategy as MO
        with mock.patch("markets.equity.strategies.tf_daily.earnings_drift.strategy.load", return_value="panel") as ed:
            self.assertEqual(MO.load(), "panel")
        ed.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
