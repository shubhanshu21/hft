"""2026-12-10: the daily archive has rows for weekend / Diwali special sessions (Muhurat Sun 8 Nov 2026, Budget Sat 1 Feb 2025,
Diwali Fri 1 Nov 2024 ...). The live engines never run on those days, but the backtest bought on them (M&M on Sun 8 Nov 2026).
earnings_drift.load() (also used by momentum_12_1) drops them, so a signal from such a day is bought on the next normal day."""
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from markets.equity.strategies.tf_daily.earnings_drift import strategy as ED


def _write(folder: Path, days: list[str]):
    rows = ["timestamp,open,high,low,close,volume"]
    for i, d in enumerate(days):
        px = 100 + i
        rows.append(f"{d}T00:00:00+05:30,{px},{px + 1},{px - 1},{px},1000")
    with gzip.open(folder / "AAA_daily.csv.gz", "wt") as f:
        f.write("\n".join(rows) + "\n")


class TestOffDays(unittest.TestCase):
    def test_weekend_and_diwali_sessions_are_dropped(self):
        normal = [str(d.date()) for d in pd.bdate_range("2024-09-02", periods=60)]
        extra = ["2024-11-01", "2026-11-08", "2025-02-01"]         # Diwali Fri, Muhurat Sun, Budget Sat
        with tempfile.TemporaryDirectory() as t, mock.patch.object(ED, "DATA_DIR", Path(t)):
            _write(Path(t), sorted(set(normal) - {"2024-11-01"}) + extra)
            p = ED.load(since="2024-01-01")
        days = {str(d.date()) for d in p["C"].index}
        for d in extra:
            self.assertNotIn(d, days)
        self.assertIn("2024-10-31", days)
        self.assertTrue(all(pd.Timestamp(d).weekday() < 5 for d in days))

    def test_off_day_rule(self):
        self.assertTrue(ED.off_day(pd.Timestamp("2026-11-08")))     # Sunday
        self.assertTrue(ED.off_day(pd.Timestamp("2025-10-21")))     # Diwali Tuesday (Muhurat)
        self.assertFalse(ED.off_day(pd.Timestamp("2026-11-09")))    # normal Monday


class TestResultsGapSkipsOffDays(unittest.TestCase):
    def test_a_gap_up_on_a_saturday_session_is_not_traded(self):
        import tempfile
        from markets.equity.strategies.tf_intraday.results_gap import strategy as S
        from tests.test_results_gap_stop import row
        rows = pd.DataFrame([row("SAT", "2026-11-07", 100.0, 105.0), row("MON", "2026-11-09", 100.0, 103.0)])
        last = pd.DataFrame([{"sym": "P1", "day": "2026-11-06", "o915": 1.0, "c925": 1.0, "o930": 1.0, "h930": 1.0, "l930": 1.0,
                              "v930": 1.0, "c1520": 1.0, "close": 1.0, "hi": 1.0, "lo": 1.0, "v_pre": 1.0, "moved_pre": True,
                              "prev_close": 1.0}])
        with tempfile.TemporaryDirectory() as tmp:
            for d in ("2026-11-07", "2026-11-09"):
                (Path(tmp) / f"{d}.csv.gz").write_text("")
            with mock.patch.object(S, "day_summary", return_value=last), mock.patch.object(S, "established", return_value=True), \
                    mock.patch.object(S, "BHAV_DIR", Path(tmp)):
                r = S.backtest(100_000, "2026-11-01", "2026-11-30", leverage=1.0, results=set(), liquid_rows=rows, paths={})
        self.assertEqual([t["symbol"] for t in r["trades"]], ["MON"])
        self.assertNotIn("2026-11-07", r["days"])


if __name__ == "__main__":
    unittest.main()
