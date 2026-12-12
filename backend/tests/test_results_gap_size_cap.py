"""2026-12-12 (user: "everything realistic"): one results-gap buy is at most MAX_PART (1%) of the stock's 20-day median daily turnover,
live and in both backtests -- before, a big account bought Rs2 cr of a Rs10 cr-a-day stock at the quoted price."""
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from markets.equity.strategies.tf_intraday.results_gap import strategy as S
from tests.test_results_gap_liquid import bhav


class Turnover20(unittest.TestCase):
    def test_median_of_the_20_days_before(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(25):
                S.parse_bhav(bhav([("BIG", "EQ", 500, 2000)])).to_csv(Path(d) / f"{date(2026, 9, 1 + i).isoformat()}.csv.gz", index=False)
            self.assertEqual(S.turnover20(date(2026, 9, 30), root=Path(d)), {"BIG": 2000 * 1e5})


class LiveCap(unittest.TestCase):
    def test_a_big_account_buys_only_1pct_of_the_stocks_day(self):
        import pandas as pd
        from engine import results_gap as E
        from engine.database import TradingDB
        from tests.test_results_gap import FakeBroker, quotes, UNI
        tmp = Path(tempfile.mkdtemp())
        cal = tmp / "cal.csv"
        pd.DataFrame({"bm_symbol": ["WIN"], "bm_date": ["23-Oct-2026"], "bm_purpose": ["Financial Results"]}).to_csv(cal, index=False)
        q = quotes({"WIN": {"ltp": 112.0, "prev_close": 100.0, "today_open": 110.0, "today_high": 113.0, "today_low": 109.0}})
        with mock.patch.object(E, "STATE", tmp / "state.json"), mock.patch.object(S, "CALENDAR", cal), \
             mock.patch.object(S, "refresh_calendar", return_value=1), mock.patch.object(S, "universe", return_value=list(UNI)), \
             mock.patch.object(S, "market_panel", return_value=list(UNI)), mock.patch.object(S, "established", return_value=True), \
             mock.patch.object(S, "turnover20", return_value={"WIN": 1_120_000.0}):          # 1% = Rs11,200 = 100 shares at 112
            db = TradingDB(tmp / "t.db")
            out = E.run(db, FakeBroker(q), datetime(2026, 10, 26, 9, 30, 5, tzinfo=E.IST), set(), lambda s: f"NSE_EQ|{s}", send=None)
            self.assertEqual(int(db.get_open_positions(E.ACCOUNT)[0]["qty"]), 100)
            self.assertTrue(any("capped at 1%" in ln for ln in out))


class UpperCircuit(unittest.TestCase):
    def test_backtest_skips_a_stock_frozen_at_09_30(self):
        frozen = [(f"09:{30 + 5 * i}", 2073.6) for i in range(6)]
        self.assertTrue(S.locked_up(2073.6, 2073.6, 2073.6, frozen))
        moving = [("09:30", 5609.1), ("09:35", 5748.35)] + frozen[2:]                  # OFSS 2024-01-18: one-price candle, then it traded
        self.assertFalse(S.locked_up(5609.1, 5609.1, 5609.1, moving))
        self.assertFalse(S.locked_up(100, 101, 99, frozen))

    def test_live_does_not_buy_at_the_upper_circuit(self):
        import pandas as pd
        from engine import results_gap as E
        from engine.database import TradingDB
        from tests.test_results_gap import FakeBroker, quotes, UNI
        tmp = Path(tempfile.mkdtemp())
        cal = tmp / "cal.csv"
        pd.DataFrame({"bm_symbol": ["WIN"], "bm_date": ["23-Oct-2026"], "bm_purpose": ["Financial Results"]}).to_csv(cal, index=False)
        q = quotes({"WIN": {"ltp": 112.0, "prev_close": 100.0, "today_open": 110.0, "today_high": 112.0, "today_low": 109.0, "upper_circuit": 112.0}})
        with mock.patch.object(E, "STATE", tmp / "state.json"), mock.patch.object(S, "CALENDAR", cal), \
             mock.patch.object(S, "refresh_calendar", return_value=1), mock.patch.object(S, "universe", return_value=list(UNI)), \
             mock.patch.object(S, "market_panel", return_value=list(UNI)), mock.patch.object(S, "established", return_value=True):
            db = TradingDB(tmp / "t.db")
            out = E.run(db, FakeBroker(q), datetime(2026, 10, 26, 9, 30, 5, tzinfo=E.IST), set(), lambda s: f"NSE_EQ|{s}", send=None)
            self.assertEqual(db.get_open_positions(E.ACCOUNT), [])
            self.assertTrue(any("upper circuit" in ln for ln in out))


class ReplayCap(unittest.TestCase):
    def test_one_pot_replay_caps_by_the_events_turnover(self):
        from engine import shared_cash_backtest as SC
        day = "2024-05-02"
        ev = {"t": "sell", "side": "long", "sym": "WIN", "q": 1, "px": 110.0, "entry": 100.0, "pnl": 0, "why": "end_of_day", "turn20": 1_000_000.0}
        res = {"results_gap": {"days": [day], "equity": [1e10], "events": [[{"t": "buy", "sym": "WIN", "q": 1, "px": 100.0, "entry": 100.0}, ev]],
                               "metrics": {}, "trades": []}}
        out = SC.replay(res, 1e7)
        buys = [e for evs in out["events"] for e in evs if e.get("t") == "buy"]
        self.assertEqual(buys[0]["q"], 100)                                                  # 1% of Rs10 lakh / Rs100


if __name__ == "__main__":
    unittest.main()


class LowerCircuit(unittest.TestCase):
    """2026-12-12: a results-gap stock locked at its lower circuit at 15:20 has no buyers -- kept open, the next run sells it."""
    def _close(self, lc):
        from engine import results_gap as E
        from engine.database import TradingDB
        tmp = Path(tempfile.mkdtemp())
        db = TradingDB(tmp / "t.db")
        db.init_account(E.ACCOUNT, capital=100_000)
        db.open_position("POS_RG_X", "LOCK", "long", 10, 100.0, 0.0, 0.0, 100.0, account_id=E.ACCOUNT, instrument_key="NSE_EQ|LOCK",
                         strategy=E.NAME, state="{}")
        class B:
            def get_ltp_batch(self, keys): return {"NSE_EQ|LOCK": 90.0}
            def get_quote_batch(self, keys): return {"NSE_EQ|LOCK": {"ltp": 90.0, "lower_circuit": lc}}
        lines: list = []
        with mock.patch.object(E, "_record_fill", lambda *a: None):
            done = E._close(db, B(), db.get_position("POS_RG_X"), datetime(2026, 10, 26, 15, 20, 5, tzinfo=E.IST), "end_of_day", lines)
        return done, lines, db

    def test_locked_down_is_kept(self):
        done, lines, db = self._close(90.0)
        self.assertFalse(done)
        self.assertTrue(any("lower circuit" in ln for ln in lines))

    def test_free_price_sells(self):
        done, _, _ = self._close(80.0)
        self.assertTrue(done)
