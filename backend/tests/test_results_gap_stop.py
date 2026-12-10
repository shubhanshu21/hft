"""Results gap 10% disaster stop (2026-12-10, user "ok" after the backtest: Rs3.3L 2022-26 cost Rs0, only KANOHAR 2026-11-03 would
have been sold -- at 13:00, -10.1% instead of -11.3% at 15:20). After each 5-minute candle (09:35-15:15) the watch run sells a
results-gap stock whose price is 10%+ below the buy price; the backtest does the same on the saved 5-minute closes."""
import unittest
from datetime import datetime

import pandas as pd

from markets.equity.strategies.tf_daily.earnings_drift import strategy as EDS
from markets.equity.strategies.tf_intraday.results_gap import strategy as S
from services.utils import telegram as T
from tests.test_results_gap import BIG, EngineCase, FakeBroker, quotes
from engine import results_gap as E
from unittest import mock


class TestStopExit(unittest.TestCase):
    def test_first_5_minute_close_at_or_below_the_stop(self):
        closes = [("09:30", 99.0), ("09:35", 91.0), ("09:40", 90.0), ("09:45", 85.0)]
        self.assertEqual(S.stop_exit(100.0, closes), ("09:40", 90.0))      # exactly 10% down counts
        self.assertIsNone(S.stop_exit(100.0, [("09:30", 95.0), ("15:15", 90.5)]))
        self.assertIsNone(S.stop_exit(100.0, None))                         # no saved path: hold to 15:20


def row(sym, day, o930, c1520):
    return {"sym": sym, "day": day, "xgap": 0.1, "o915": o930 - 1, "c925": o930, "o930": o930, "h930": o930, "l930": o930, "v930": 1e7,
            "c1520": c1520, "turn20": 20e7, "v_pre": 1e9, "moved_pre": True}


class TestPathOf(unittest.TestCase):
    def test_closes_from_0930_to_1515_in_time_order(self):
        from markets.equity.strategies.tf_intraday.results_gap import liquid_days as L
        bars = pd.DataFrame([{"timestamp": f"2026-11-03T{hm}:00+05:30", "close": c} for hm, c in
                             (("15:20", 5.0), ("09:35", 2.0), ("09:25", 0.5), ("09:30", 1.0), ("15:15", 4.0))])
        self.assertEqual(L.path_of(bars), [("09:30", 1.0), ("09:35", 2.0), ("15:15", 4.0)])
        self.assertIsNone(L.path_of(None))


class TestBacktest(unittest.TestCase):
    def run_bt(self, paths):
        rows = pd.DataFrame([row("CRASH", "2026-11-03", 100.0, 88.0), row("OK", "2026-11-04", 100.0, 103.0)])
        last = pd.DataFrame([{"sym": "P1", "day": "2026-11-02", "o915": 1.0, "c925": 1.0, "o930": 1.0, "h930": 1.0, "l930": 1.0, "v930": 1.0,
                              "c1520": 1.0, "close": 1.0, "hi": 1.0, "lo": 1.0, "v_pre": 1.0, "moved_pre": True, "prev_close": 1.0}])
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            for d in ("2026-11-03", "2026-11-04"):
                (Path(tmp) / f"{d}.csv.gz").write_text("")
            with mock.patch.object(S, "day_summary", return_value=last), mock.patch.object(S, "established", return_value=True), \
                    mock.patch.object(S, "BHAV_DIR", Path(tmp)):
                return S.backtest(100_000, "2026-11-01", "2026-11-30", leverage=1.0, results=set(), liquid_rows=rows, paths=paths)

    def test_a_crash_is_sold_at_the_stop_close_others_at_1520(self):
        r = self.run_bt({("CRASH", "2026-11-03"): [("09:30", 99.0), ("13:00", 89.9), ("15:15", 88.5)],
                         ("OK", "2026-11-04"): [("09:30", 97.0), ("15:15", 103.0)]})
        t = {x["symbol"]: x for x in r["trades"]}
        self.assertEqual((t["CRASH"]["exit"], t["OK"]["exit"]), (89.9, 103.0))
        sells = [e for ev in r["events"] for e in ev if e["t"] == "sell"]
        self.assertEqual([e["why"] for e in sells], ["disaster_stop", "end_of_day"])
        buys = [e for ev in r["events"] for e in ev if e["t"] == "buy"]
        self.assertEqual([bool(e.get("stopped")) for e in buys], [True, False])

    def test_no_saved_path_means_hold_to_1520(self):
        t = {x["symbol"]: x for x in self.run_bt({})["trades"]}
        self.assertEqual(t["CRASH"]["exit"], 88.0)

    def test_earnings_drift_does_not_keep_a_stopped_stock(self):
        ev = [[{"t": "buy", "sym": "CRASH", "px": 100.0, "stopped": True}, {"t": "sell"}], [{"t": "buy", "sym": "OK", "px": 100.0}]]
        with mock.patch.object(S, "backtest", return_value={"days": ["2026-11-03", "2026-11-04"], "events": ev}):
            out = EDS.results_gap_buys("2026-11-01", "2026-11-30")
        self.assertEqual([s for v in out.values() for s, _ in v], ["OK"])


class TestLiveWatch(EngineCase):
    def buy(self):
        E.run(self.db, FakeBroker(quotes(BIG)), self.at(9, 30), set(), self.lookup, send=None)
        return self.db.get_open_positions(E.ACCOUNT)[0]

    def test_sells_at_10_percent_down_with_the_reason(self):
        p = self.buy()
        lines = E.watch(self.db, FakeBroker({}, ltp={"WIN": float(p["entry_price"]) * 0.899}), self.at(13, 0))
        self.assertEqual(self.db.get_open_positions(E.ACCOUNT), [])
        self.assertEqual(self.db.get_trades(account_id=E.ACCOUNT)[0]["exit_reason"], "disaster_stop")
        self.assertTrue(any(ln.startswith("SOLD ") for ln in lines))

    def test_a_smaller_fall_or_no_price_keeps_it(self):
        p = self.buy()
        self.assertEqual(E.watch(self.db, FakeBroker({}, ltp={"WIN": float(p["entry_price"]) * 0.91}), self.at(13, 0)), [])
        self.assertEqual(E.watch(self.db, FakeBroker({}, ltp={}), self.at(13, 5)), [])
        self.assertEqual(len(self.db.get_open_positions(E.ACCOUNT)), 1)

    def test_nothing_held_asks_upstox_nothing(self):
        broker = mock.MagicMock()
        self.assertEqual(E.watch(self.db, broker, self.at(13, 0)), [])
        broker.get_ltp_batch.assert_not_called()

    def test_reason_in_plain_words(self):
        self.assertIn("10%", T.why_text("disaster_stop"))


class TestUnits(unittest.TestCase):
    def test_watch_timer_runs_after_every_5_minute_candle(self):
        from pathlib import Path
        units = Path(__file__).resolve().parents[1] / "deploy" / "systemd"
        timer = (units / "hft-results-gap-watch.timer").read_text()
        service = (units / "hft-results-gap-watch.service").read_text()
        self.assertIn("engine.results_gap --watch", service)
        for t in ("09:35/5:05", "10..14:00/5:05", "15:00,05,10,15:05"):
            self.assertIn(t, timer)


if __name__ == "__main__":
    unittest.main()
