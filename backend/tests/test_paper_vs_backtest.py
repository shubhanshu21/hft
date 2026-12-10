"""engine/paper_vs_backtest.py -- each account's backtest over its own days vs what paper really bought (2026-11-18).
Backtests are faked; temp DB and output file."""
import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from core.backtester import BacktestError
from engine import nightly
from engine import paper_vs_backtest as P
from engine.database import TradingDB

TODAY = date(2026, 11, 18)


def result(days, equity, buys):
    """A website-shaped backtest result: buys = {day: [(sym, px)]}."""
    return {"days": days, "equity": equity, "events": [[{"t": "buy", "sym": s, "px": px} for s, px in buys.get(d, [])] for d in days]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name) / "t.db"
        self.db = TradingDB(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def account(self, aid, capital=100_000, created="2026-11-10T09:00:00+05:30"):
        self.db.init_account(aid, name=aid, capital=capital, leverage=1.0, risk_pct=1.0)
        with sqlite3.connect(self.path) as con:
            con.execute("UPDATE accounts SET created_at = ? WHERE account_id = ?", (created, aid))

    def buy(self, aid, sym, when, px, state=None):
        self.db.open_position(f"P_{sym}_{when}", sym, "long", 1, px, 0.0, 0.0, 0.0, account_id=aid, strategy="x", state=json.dumps(state or {}))
        with sqlite3.connect(self.path) as con:
            con.execute("UPDATE positions SET entry_time = ? WHERE position_id = ?", (f"{when}T09:30:00+05:30", f"P_{sym}_{when}"))

    def check(self, aid, run):
        with sqlite3.connect(self.path) as con:
            return P.check_account(con, aid, TODAY, run)


class TestMatch(Base):
    def test_matched_missed_and_extra(self):
        self.account("RESULTS_GAP")
        self.buy("RESULTS_GAP", "A", "2026-11-12", 101.0)
        self.buy("RESULTS_GAP", "X", "2026-11-13", 50.0)
        days = ["2026-11-12", "2026-11-13"]
        def run(body):                                    # results gap made Rs2,000 and bought A, B; earnings drift bought nothing here
            if body["strategy"] == "results_gap":
                return result(days, [body["capital"], body["capital"] + 2_000], {"2026-11-12": [("A", 100.0)], "2026-11-13": [("B", 20.0)]})
            return result(days, [body["capital"]] * 2, {})
        seen = {}
        def replay(runs, capital, lev, slip):                 # 2026-12-10: the account's strategies are replayed from ONE pot
            seen.update(runs=sorted(runs), capital=capital)
            return runs["results_gap"] | {"equity": [capital, capital + 2_000]}
        with mock.patch("engine.shared_cash_backtest.replay", replay):
            r = self.check("RESULTS_GAP", run)
        self.assertEqual(seen["capital"], 100_000)
        self.assertIn("results_gap", seen["runs"])
        self.assertEqual([(m["sym"], m["gap_pct"]) for m in r["matched"]], [("A", 1.0)])
        self.assertEqual([x["sym"] for x in r["only_paper"]], ["X"])
        self.assertEqual([x["sym"] for x in r["only_backtest"]], ["B"])
        self.assertEqual(r["expected"], {"2026-11-12": 100_000, "2026-11-13": 102_000})
        self.assertEqual(r["start"], "2026-11-10")

    def test_crypto_allows_a_day(self):
        self.account("CRYPTO_DIP_REVERSAL")
        self.buy("CRYPTO_DIP_REVERSAL", "ETH", "2026-11-15", 2000.0)          # IST morning = the previous UTC day in the backtest
        r = self.check("CRYPTO_DIP_REVERSAL", lambda body: result(["2026-11-14"], [100_000], {"2026-11-14": [("ETH", 2001.0)]}))
        self.assertEqual(len(r["matched"]), 1)

    def test_crypto_buy_without_oi_data_yet_is_not_a_difference(self):
        # 2026-12-04: live skipped BTC (OI rising), the backtest bought it -- Binance's OI for that day was not published yet
        self.account("CRYPTO_DIP_REVERSAL")
        bt = result(["2026-11-14", "2026-11-15"], [100_000, 100_000], {"2026-11-14": [("ETH", 2000.0)], "2026-11-15": [("BTC", 50_000.0)]})
        with mock.patch.object(P, "oi_last_day", lambda coin: "2026-11-14"):
            r = self.check("CRYPTO_DIP_REVERSAL", lambda body: bt)
        self.assertEqual([x["sym"] for x in r["only_backtest"]], ["ETH"])      # OI known that day: a real difference
        self.assertEqual([x["sym"] for x in r["oi_pending"]], ["BTC"])
        self.assertNotIn("BTC", " ".join(P.recent_differences(r, TODAY)))

    def test_three_strategies_share_one_pot(self):
        # results gap on the whole account, earnings drift on half (2026-11-22), momentum on 75% (2026-11-23): each adds its own profit
        from engine import momentum as MO
        self.account("RESULTS_GAP")
        runs = {"results_gap": result(["2026-11-24", "2026-11-25"], [100_000, 103_000], {}),
                "earnings_drift": result(["2026-11-25"], [49_000], {}), "momentum_12_1": result(["2026-11-25"], [100_000 * MO.SHARE + 500], {})}
        asked = {}
        def run(body):
            asked[body["strategy"]] = body["capital"]
            return runs[body["strategy"]]
        pot = result(["2026-11-24", "2026-11-25"], [100_000, 102_500], {})
        with mock.patch("engine.shared_cash_backtest.replay", lambda r, c, lev, slip: pot), sqlite3.connect(self.path) as con:
            r = P.check_account(con, "RESULTS_GAP", date(2026, 11, 26), run)
        from engine import shared_cash_backtest as SC
        self.assertEqual(set(asked), {"results_gap", "earnings_drift", "momentum_12_1"})   # all three asked for every trade they want
        self.assertTrue(all(c == SC.BIG for c in asked.values()))
        self.assertEqual(r["expected"], {"2026-11-24": 100_000, "2026-11-25": 102_500})   # the one-pot curve

    def test_a_strategy_added_later_is_backtested_from_its_own_first_day(self):
        """2026-11-23: momentum joined RESULTS_GAP on 23 Nov, but was backtested from the account's 24 Oct start -- its October buys
        showed as 'paper missed' and a month of profit it never had went into the dashed line."""
        self.account("RESULTS_GAP", created="2026-10-24T09:00:00+05:30")
        seen = {}
        def run(body):
            seen[body["strategy"]] = body["start"]
            if body["strategy"] == "momentum_12_1":
                raise AssertionError("momentum starts on 2026-11-23, after this check's day")
            return result([body["start"], "2026-11-18"], [body["capital"]] * 2, {})
        r = self.check("RESULTS_GAP", run)
        self.assertEqual(seen, {"results_gap": "2026-10-24", "earnings_drift": "2026-10-29"})
        self.assertEqual(r["start"], "2026-10-24")
        self.assertNotIn("live_from", P.bodies("RESULTS_GAP", 1.0)[0])     # only strategies that joined later carry a date
        sent = []
        def later(body):
            sent.append(body)
            return result([body["start"]], [body["capital"]], {})
        with sqlite3.connect(self.path) as con:
            P.check_account(con, "RESULTS_GAP", date(2026, 11, 25), later)
        self.assertEqual({b["strategy"]: b["start"] for b in sent}["momentum_12_1"], "2026-11-23")
        self.assertTrue(all("live_from" not in b for b in sent))           # the website backtest gets only its own fields

    def test_new_account_and_live_settings(self):
        self.account("RESULTS_GAP", created="2026-11-17T19:34:00+05:30")
        def too_soon(body):
            raise BacktestError("No trading days in the chosen dates")
        self.assertIn("too few trading days", self.check("RESULTS_GAP", too_soon)["note"])
        b = P.bodies("CRYPTO_DIP_REVERSAL", 100_000)[0]
        from engine import backtest_api as api
        self.assertEqual(api.validate(b | {"start": "2026-11-01", "end": "2026-11-18"})["params"]["tax"], "none")      # paper money is before tax (2026-12-10)
        self.assertEqual(P.bodies("EQUITY_BREAKOUT", 100_000), [])   # breakout removed 2026-12-10
        for aid in ("RESULTS_GAP", "CRYPTO_DIP_REVERSAL"):       # every body passes the website's own validation
            for body in P.bodies(aid, 100_000):
                api.validate(body | {"start": "2026-11-01", "end": "2026-11-18"})

    def test_backtest_with_no_trade_is_flat_money_not_an_error(self):
        """2026-11-19 (seen on MCX at 1x, since removed): a backtest that made no trade crashed the nightly check instead of showing
        paper's own buys as differences."""
        self.account("RESULTS_GAP")
        self.buy("RESULTS_GAP", "SBIN", "2026-11-16", 1148.0)
        def none(body):
            raise BacktestError("No trade in the chosen dates")
        r = self.check("RESULTS_GAP", none)
        self.assertEqual(r["expected"], {"2026-11-10": 100_000, "2026-11-18": 100_000})
        self.assertEqual([x["sym"] for x in r["only_paper"]], ["SBIN"])
        def other(body):
            raise BacktestError("something else broke")
        with self.assertRaises(BacktestError):
            self.check("RESULTS_GAP", other)

    def test_recent_differences_only(self):
        r = {"account": "X", "only_paper": [{"sym": "OLD", "day": "2026-10-30"}, {"sym": "NEW", "day": "2026-11-17"}],
             "only_backtest": [{"sym": "MISS", "day": "2026-11-16"}]}
        self.assertEqual(P.recent_differences(r, TODAY), ["X: paper bought NEW on 2026-11-17, the backtest did not",
                                                          "X: the backtest bought MISS on 2026-11-16, paper did not"])


class TestMain(Base):
    def test_tells_telegram_once_a_day(self):
        out = Path(self.tmp.name) / "pvb.json"
        res = {"as_of": "2026-11-18T06:40:00+05:30", "accounts": {"X": {"account": "X", "note": "n", "only_paper": [{"sym": "NEW", "day": "2026-11-17"}]}}}
        sent = []
        with mock.patch.object(P, "OUT", out), mock.patch.object(P, "run_all", return_value=res), \
             mock.patch("services.utils.telegram.send", side_effect=sent.append):
            P.main(["--telegram"]); P.main(["--telegram"])
        self.assertEqual(len(sent), 1)
        self.assertIn("NEW", sent[0])

    def test_in_the_nightly_job(self):
        self.assertIn("paper vs backtest", [n for n, _, _ in nightly.STEPS])


if __name__ == "__main__":
    unittest.main()


class TestApi(unittest.TestCase):
    def test_account_page_gets_the_trimmed_check(self):
        from engine import backtest_api as api
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "pvb.json"
            f.write_text(json.dumps({"as_of": "2026-11-18T06:40:00+05:30", "accounts": {
                "RESULTS_GAP": {"start": "2026-10-24", "expected": {"2026-11-17": 101000.0}, "matched": [{}] * 5,
                                "only_paper": [{"sym": "KANOHAR", "day": "2026-11-03"}], "only_backtest": [], "avg_fill_gap_pct": 0.0},
                "CRYPTO_DIP_REVERSAL": {"note": "too few trading days yet to compare"}}}))
            r = api.backtest_check("RESULTS_GAP", f)
            self.assertEqual((r["matched"], r["only_paper"][0]["sym"], r["expected"]["2026-11-17"]), (5, "KANOHAR", 101000.0))
            self.assertIn("too few", api.backtest_check("CRYPTO_DIP_REVERSAL", f)["note"])
            self.assertIsNone(api.backtest_check("OTHER", f))
            self.assertIsNone(api.backtest_check("CRYPTO_DIP_REVERSAL", Path(d) / "missing.json"))


class TestApiRun(unittest.TestCase):
    def test_signal_run_above_the_website_limit_is_checked_at_the_limit_then_run_big(self):
        # 2026-12-10: the one-pot check asked validate() for Rs1e10 and got "capital must be between 10000 and 1000000000"
        from engine import shared_cash_backtest as SC
        api = mock.Mock()
        api.validate.side_effect = lambda b: {"market": b["market"], "strategy": b["strategy"], "params": {"capital": b["capital"]}}
        P._api_run(api, {"market": "equity", "strategy": "momentum_12_1", "capital": SC.BIG})
        self.assertEqual(api.validate.call_args[0][0]["capital"], 1e9)
        api.run_strategy.assert_called_once_with("equity", "momentum_12_1", {"capital": SC.BIG})
