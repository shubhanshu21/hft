"""2026-12-12: the account page's stats count dividend rows as money, not as trades or wins, and show the income tax taken out."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import backtest_api as A
from engine.database import TradingDB


class Stats(unittest.TestCase):
    def test_dividends_and_tax(self):
        tmp = Path(tempfile.mkdtemp())
        db = TradingDB(tmp / "paper_trading.db")
        db.init_account("RESULTS_GAP", capital=100_000)
        t = "2026-12-01T15:30:00+05:30"
        db.record_trade("P1", "WIN", "long", 10, 100, 110, t, t, 0, "end_of_day", 100, {"total": 0}, 100, 100_100, account_id="RESULTS_GAP", strategy="results_gap")
        db.record_trade("P2", "ITC", "long", 10, 0, 0, t, t, 0, "dividend", 65, {"total": 0}, 65, 100_165, account_id="RESULTS_GAP", strategy="earnings_drift")
        db.withdraw_money("RESULTS_GAP", 5_000, "Income tax FY2026 advance")
        with mock.patch("core.paths.DB_DIR", tmp), mock.patch.object(A, "today_plan", return_value=[]), \
             mock.patch.object(A, "backtest_check", return_value=None), mock.patch("engine.engine_monitor.engine_status", return_value={"ok": True, "text": "ok"}):
            s = A.paper_summary("RESULTS_GAP")["stats"]
        self.assertEqual((s["closed"], s["wins"], s["net"], s["dividends"], s["tax_paid"]), (1, 1, 165, 65, 5000))


if __name__ == "__main__":
    unittest.main()
