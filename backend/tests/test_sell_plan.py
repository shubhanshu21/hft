"""Each equity holding says when and why it will be sold (2026-12-12, account page)."""
import unittest
from datetime import date

from engine.backtest_api import sell_plan


class SellPlan(unittest.TestCase):
    def test_drift_sells_40_trading_days_after_the_buy(self):
        p = {"strategy": "earnings_drift", "entry_time": "2026-11-16T09:30:00", "state": "{}"}
        out = sell_plan(p, date(2026, 12, 12), {date(2026, 12, 25)})
        self.assertEqual(out["date"], "2027-01-12")          # 40 weekdays after 16 Nov, skipping 25 Dec
        self.assertIn("40 trading days", out["why"])

    def test_momentum_is_checked_on_the_first_session_of_next_month(self):
        p = {"strategy": "momentum_12_1", "entry_time": "2026-11-23T09:30:00"}
        self.assertEqual(sell_plan(p, date(2026, 12, 12), {date(2027, 1, 1)})["date"], "2027-01-04")

    def test_results_gap_sells_the_same_day(self):
        out = sell_plan({"strategy": "results_gap", "entry_time": "2026-12-14T09:30:00"}, date(2026, 12, 14), set())
        self.assertEqual(out["date"], "2026-12-14")

    def test_unknown_strategy_has_no_plan(self):
        self.assertIsNone(sell_plan({"strategy": "dip_reversal", "entry_time": "2026-12-14"}, date(2026, 12, 14), set()))


if __name__ == "__main__":
    unittest.main()
