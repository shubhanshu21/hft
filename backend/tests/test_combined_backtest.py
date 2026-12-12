"""engine/combined_backtest.py -- several equity strategies backtested as ONE account (2026-12-10, user: "i should be able to select
multiple strategy at a time to backtest" -> "One account, together"). Strategy backtests are faked here; no archive is read."""
import unittest

from engine import earnings_drift as EDE

from engine import shared_cash_backtest as C_SC
from unittest import mock

from core.backtester import BacktestError
from engine import backtest_api as A
from engine import combined_backtest as C


def part(days, equity, events=None, pos=None, bars=None, benchmark=None):
    n = len(days)
    r = {"days": days, "equity": equity, "events": events or [[] for _ in range(n)], "pos": pos or [[] for _ in range(n)],
         "bars": bars or {}, "unit": "stock", "metrics": {"start_capital": equity[0]}}
    if benchmark:
        r["benchmark"] = benchmark
    return r


def sell(sym, pnl, fees=10.0, slip=5.0, **kw):
    return {"t": "sell", "sym": sym, "q": 1, "px": 100.0, "pnl": pnl, "fees": fees, "slip": slip, **kw}


BODY = {"market": "equity", "strategies": ["momentum_12_1", "results_gap", "earnings_drift"], "capital": 100000,
        "start": "2025-01-01", "end": "2025-06-30", "exposure": 3, "slippage_bp": 5}


class TestValidate(unittest.TestCase):
    def test_live_shares_in_catalog_order(self):
        spec = A.validate(BODY)
        self.assertEqual(spec["strategies"], ["results_gap", "earnings_drift", "momentum_12_1"])
        self.assertEqual(spec["strategy"], "results_gap + earnings_drift + momentum_12_1")
        parts = {x["strategy"]: x["params"] for x in spec["params"]["parts"]}
        self.assertEqual(parts["results_gap"]["capital"], 100000.0)           # 3x of the whole account, like live
        self.assertEqual(parts["results_gap"]["leverage"], 3.0)
        self.assertEqual(parts["earnings_drift"]["capital"], 100000.0 * EDE.ACCOUNT_SHARE)         # half, with momentum ticked (engine.earnings_drift)
        self.assertEqual(parts["momentum_12_1"]["capital"], 75000.0)          # 75% (engine.momentum.SHARE)
        self.assertEqual(spec["params"]["capital"], 100000.0)

    def test_drift_gets_all_without_momentum(self):
        spec = A.validate(BODY | {"strategies": ["earnings_drift", "results_gap"]})
        self.assertEqual({x["strategy"]: x["params"]["capital"] for x in spec["params"]["parts"]},
                         {"results_gap": 100000.0, "earnings_drift": 100000.0})

    def test_one_ticked_is_a_normal_run(self):
        spec = A.validate(BODY | {"strategies": ["earnings_drift"]})
        self.assertEqual(spec["strategy"], "earnings_drift")
        self.assertNotIn("parts", spec["params"])

    def test_refuses_unknown_or_other_market(self):
        with self.assertRaisesRegex(ValueError, "equity"):
            A.validate(BODY | {"market": "crypto", "strategies": ["dip_reversal", "results_gap"]})
        with self.assertRaisesRegex(ValueError, "Unknown"):
            A.validate(BODY | {"strategies": ["results_gap", "breakout_pair"]})
        with self.assertRaisesRegex(ValueError, "capital"):
            A.validate(BODY | {"capital": 5})


class TestMerge(unittest.TestCase):
    def setUp(self):
        self.rg = part(["2025-01-02", "2025-01-03", "2025-01-04"], [100000, 110000, 108000],
                       events=[[{"t": "buy", "sym": "AAA", "q": 1, "px": 100.0}], [sell("AAA", 10000, hours=5.8)], [sell("BBB", -2000)]],
                       bars={"AAA": [[1, 2, 0.5, 1.5], [2, 3, 1, 2], [3, 4, 2, 3]]})
        self.ed = part(["2025-01-02", "2025-01-03"], [50000, 51000],                    # no 4 Jan (a Saturday session only results gap saw)
                       events=[[{"t": "buy", "sym": "AAA", "q": 5, "px": 100.0}], []],
                       pos=[[{"sym": "AAA", "q": 5, "e": 100.0, "px": 100.0, "start": 0}], [{"sym": "AAA", "q": 5, "e": 100.0, "px": 120.0, "start": 0}]],
                       bars={"AAA": [[9, 9, 9, 9], [8, 8, 8, 8]], "CCC": [[1, 1, 1, 1], [2, 2, 2, 2]]}, benchmark=[50000, 50500])
        self.r = C.merge({"results_gap": self.rg, "earnings_drift": self.ed}, {"results_gap": 100000, "earnings_drift": 50000}, 100000)

    def test_one_calendar_and_profits_add_up(self):
        self.assertEqual(self.r["days"], ["2025-01-02", "2025-01-03", "2025-01-04"])
        self.assertEqual(self.r["equity"], [100000, 111000, 109000])          # 100k + RG's profit + drift's profit (drift held flat on 4 Jan)

    def test_trades_are_tagged_and_kept_apart(self):
        day0 = self.r["events"][0]
        self.assertEqual(sorted((e["strat"], e["q"]) for e in day0), [("earnings_drift", 5), ("results_gap", 1)])
        self.assertEqual(self.r["events"][1][0]["strat"], "results_gap")
        self.assertNotIn("strat", self.rg["events"][0][0])                    # the parts are not changed

    def test_holdings_carry_over_a_missing_day(self):
        self.assertEqual([[(p["sym"], p["strat"]) for p in d] for d in self.r["pos"]],
                         [[("AAA", "earnings_drift")]] * 3)
        self.assertEqual(self.r["pos"][2][0]["start"], 0)

    def test_bars_on_the_shared_calendar(self):
        self.assertEqual(self.r["bars"]["AAA"], [[1, 2, 0.5, 1.5], [2, 3, 1, 2], [3, 4, 2, 3]])   # first strategy's bars win
        self.assertEqual(self.r["bars"]["CCC"], [[1, 1, 1, 1], [2, 2, 2, 2], None])

    def test_benchmark_scaled_to_the_whole_account(self):
        self.assertEqual(self.r["benchmark"], [100000.0, 101000.0, 101000.0])

    def test_metrics_and_split(self):
        m = self.r["metrics"]
        self.assertEqual((m["start_capital"], m["final_equity"], m["trades"], m["wins"]), (100000, 109000, 2, 1))
        self.assertEqual((m["closed_profit"], m["open_profit"]), (8000, 1000))
        self.assertEqual(m["fees"], 20)
        self.assertIn("results_gap", m["note"])
        self.assertEqual([(s["strategy"], s["capital"], s["profit"], s["trades"]) for s in self.r["parts"]],
                         [("results_gap", 100000, 8000, 2), ("earnings_drift", 50000, 1000, 0)])


class TestRun(unittest.TestCase):
    def test_runs_each_part_with_its_own_money(self):
        spec = A.validate(BODY | {"strategies": ["results_gap", "earnings_drift"]})
        seen = []
        def one(market, strategy, p, progress=None):
            seen.append((strategy, p["capital"]))
            return part(["2025-01-02"], [p["capital"]])
        with mock.patch.object(A, "run_strategy", side_effect=one):
            r = C.run(spec["params"] | {"shared_cash": False}, A.run_strategy)      # the old separate-money sum
        self.assertEqual(seen, [("results_gap", 100000.0), ("earnings_drift", 100000.0)])
        self.assertEqual(r["equity"], [100000])

    def test_a_part_without_trades_is_flat_money(self):
        spec = A.validate(BODY | {"strategies": ["results_gap", "earnings_drift"]})
        def one(market, strategy, p, progress=None):
            if strategy == "earnings_drift":
                raise BacktestError("No trade in the chosen dates")
            return part(["2025-01-02", "2025-01-03"], [p["capital"], p["capital"] + 500])
        r = C.run(spec["params"] | {"shared_cash": False}, one)
        self.assertEqual(r["equity"], [100000, 100500])

    def test_default_is_one_pot_from_signal_runs(self):
        spec = A.validate(BODY | {"strategies": ["results_gap", "earnings_drift"]})
        seen = []
        def one(market, strategy, p, progress=None):
            seen.append(p["capital"])
            return {"days": ["2025-01-02"], "equity": [p["capital"]], "events": [[]], "bars": {}}
        r = C.run(spec["params"], one)
        self.assertEqual(seen, [C_SC.BIG, C_SC.BIG])                       # every wanted trade, then one shared account
        self.assertTrue(r["shared_cash"])
        self.assertEqual(r["equity"], [100000])

    def test_no_trade_anywhere_is_the_usual_message(self):
        spec = A.validate(BODY | {"strategies": ["results_gap", "earnings_drift"]})
        def none(market, strategy, p, progress=None):
            raise BacktestError("No trade in the chosen dates")
        with self.assertRaisesRegex(BacktestError, "No trade"):
            C.run(spec["params"], none)

    def test_through_run_strategy(self):
        spec = A.validate(BODY | {"strategies": ["results_gap", "momentum_12_1"]})
        with mock.patch.object(C, "run", return_value={"ok": 1}) as run:
            self.assertEqual(A.run_strategy("equity", spec["strategy"], spec["params"]), {"ok": 1})
        self.assertIs(run.call_args.args[0], spec["params"])


if __name__ == "__main__":
    unittest.main()
