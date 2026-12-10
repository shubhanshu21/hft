"""Upstox Basic plan charges since 2026-12-10 (user switched from Plus): Rs20 or 0.1% an order, whichever is lower."""
import unittest

from engine import research_data as rd
from markets.equity.strategies.tf_daily.earnings_drift.strategy import delivery_costs
from markets.equity.strategies.tf_intraday.results_gap.strategy import costs


class BasicPlan(unittest.TestCase):
    def test_intraday_rs20_a_order(self):
        self.assertAlmostEqual(costs(1000, 1000, 100)["brokerage"], 40)        # Rs1L each side -> Rs20 + Rs20
        self.assertAlmostEqual(costs(100, 100, 50)["brokerage"], 10)           # Rs5k each side -> 0.1% = Rs5 + Rs5

    def test_delivery_rs20_a_order_plus_dp(self):
        self.assertAlmostEqual(delivery_costs(1000, 1000, 100, 0)["brokerage"], 20 + 20 + 20)

    def test_plus_only_download_left_the_nightly_run(self):
        self.assertNotIn("index-futures", rd.ALL_JOBS)
        self.assertIn("index-futures", rd.JOBS)                                 # still runs by name


if __name__ == "__main__":
    unittest.main()
