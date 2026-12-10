"""engine/chart_overlays.py -- the Backtest page's strategy lines and markers (breakout_pair removed 2026-12-10). Synthetic data, no archive."""
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from engine import chart_overlays as O

DAYS = pd.bdate_range("2025-01-01", periods=260)


class TestOverlays(unittest.TestCase):
    def test_earnings_markers_on_the_results_day_or_next_trading_day(self):
        ev = pd.DataFrame({"sym": ["X", "X", "Y"], "d": pd.to_datetime(["2025-01-04", "2024-06-01", "2025-01-06"])})   # Sat -> Mon
        res = {"days": ["2025-01-06", "2025-01-07"], "bars": {"X": []}}
        with mock.patch("markets.equity.strategies.tf_daily.earnings_drift.strategy.results_events", return_value=ev):
            out = O.overlays("earnings_drift", "equity", res)
        self.assertEqual(out["X"]["markers"], [{"i": 0, "text": "R"}])

    def test_unknown_strategy_or_empty_result(self):
        self.assertEqual(O.overlays("dip_reversal", "crypto", {"days": ["2025-01-06"], "bars": {"BTC": []}}), {})
        self.assertEqual(O.overlays("earnings_drift", "equity", {}), {})

    def test_missing_values_become_none(self):
        self.assertEqual(O._r(pd.Series([1.23456, np.nan, np.inf])), [1.2346, None, None])


if __name__ == "__main__":
    unittest.main()
