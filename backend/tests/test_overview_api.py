"""engine/backtest_api.py -- GET /api/overview (the website's Today page, 2026-10-29) and the `live` flag on saved runs.
paper_summary is replaced by a fake per account, so no database or live prices are touched."""
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from engine import backtest_api as A

NOW = datetime(2026, 10, 29, 14, 0, tzinfo=A.IST)


def setUpModule():
    # every equity switch on, whatever the live .env says
    global _env
    from core import switches
    _env = mock.patch.dict(os.environ, {f"STRATEGY_{n}": "on" for n in switches.NAMES}); _env.start()


def tearDownModule():
    _env.stop()


def fake_summary(aid):
    base = {"available": True, "account_id": aid, "engine": {"ok": True, "text": "Running"},
            "accounts": [{"id": a, "label": lbl, "strategies": A.ACCOUNT_STRATEGIES[a], "start": 100000.0, "booked": 100000.0, "open": 0,
                          "market_open": True, "market_text": "open"} for a, lbl in A.PAPER_ACCOUNTS]}
    if aid == "RESULTS_GAP":
        return base | {"account": {"initial_capital": 100000.0, "current_capital": 115728.0},
                       "positions": [{"symbol": "ABC", "profit_now": 2000.0, "move_pct": 1.5}],
                       "trades": [{"symbol": "PPLPHARMA", "exit_dt": "2026-10-29T15:20:05+05:30", "net_pnl": 1500.0, "strategy": "results_gap"},
                                  {"symbol": "OLD", "exit_dt": "2026-10-28T15:20:05+05:30", "net_pnl": 15728.0, "strategy": "results_gap"}]}
    return base | {"account": {"initial_capital": 100000.0, "current_capital": 100000.0}, "positions": [], "trades": [],
                   "engine": {"ok": False, "text": "Crypto engine has not run for 40 min"}}


def with_positions(aid, positions):
    def summary(a):
        s = fake_summary(a)
        if a == aid:
            s["positions"] = positions
        return s
    return summary


OLDER = {"symbol": "OLDCO", "direction": "long", "entry_time": "2026-10-26T09:10:17+05:30", "units": 10,
         "price_now": 9700.0, "prev_close": 9650.0, "profit_now": 1060.0, "move_pct": 1.1}      # a swing holding bought on 26 Oct


def rg_of(o):
    return next(a for a in o["accounts"] if a["id"] == "RESULTS_GAP")


class TestOverview(unittest.TestCase):
    def setUp(self):
        self.o = A.overview(now=NOW, summary=fake_summary)

    def test_every_paper_account_in_order(self):
        self.assertEqual([a["id"] for a in self.o["accounts"]], [a for a, _ in A.PAPER_ACCOUNTS])
        self.assertEqual([a for a, _ in A.PAPER_ACCOUNTS], ["CRYPTO_DIP_REVERSAL", "RESULTS_GAP"])    # breakout removed 2026-12-10

    def test_value_is_booked_plus_open_profit(self):
        self.assertEqual((rg_of(self.o)["booked"], rg_of(self.o)["open_pnl"], rg_of(self.o)["value"]), (115728.0, 2000.0, 117728.0))

    def test_today_counts_only_trades_sold_today_plus_open_profit(self):
        self.assertEqual(rg_of(self.o)["today_pnl"], 3500.0)       # 1500 sold today + 2000 open; yesterday's 15,728 is not today

    def test_unpriced_position_counts_as_zero(self):
        o = A.overview(now=NOW, summary=with_positions("CRYPTO_DIP_REVERSAL", [{"symbol": "BTC", "profit_now": None, "move_pct": None}]))
        c = next(a for a in o["accounts"] if a["id"] == "CRYPTO_DIP_REVERSAL")       # no live price: not counted, not a crash
        self.assertEqual((c["open_pnl"], c["value"], c["open_count"], c["unpriced"]), (0.0, 100000.0, 1, 1))

    def test_totals(self):
        self.assertEqual(self.o["totals"], {"start": 200000.0, "value": 217728.0, "today_pnl": 3500.0, "open_count": 1})

    def test_an_older_position_counts_only_todays_move(self):
        """2026-10-30: 'today' used to add a position's whole profit since entry, so a holding bought on 26 Oct showed four days of gain
        as today's. A position from before today now counts (price now - yesterday's close) x units; one opened today, its gain since entry."""
        today = {"symbol": "ABC", "direction": "long", "entry_time": "2026-10-29T09:30:05+05:30", "units": 100,
                 "price_now": 120.0, "prev_close": 110.0, "profit_now": 2000.0, "move_pct": 1.5}
        o = A.overview(now=NOW, summary=with_positions("RESULTS_GAP", [today, OLDER]))
        self.assertEqual((rg_of(o)["open_pnl"], rg_of(o)["today_pnl"]), (3060.0, 4000.0))   # 1500 sold + 2000 since entry + (9700-9650) x 10
        self.assertEqual(o["totals"]["today_pnl"], 4000.0)

    def test_older_position_without_yesterdays_close_counts_nothing_for_today(self):
        o = A.overview(now=NOW, summary=with_positions("RESULTS_GAP", [OLDER | {"prev_close": None}]))
        self.assertEqual(rg_of(o)["today_pnl"], 1500.0)             # only the trade sold today

    def test_no_trade_today_counts_nothing_for_today(self):
        """2026-12-06 (Sunday): Upstox's net_change still holds Friday's move, so the Desk showed 'today -Rs22' with NSE shut.
        A position whose last trade was before today (weekend, holiday, before 09:15) adds nothing to today."""
        o = A.overview(now=NOW, summary=with_positions("RESULTS_GAP", [OLDER | {"price_time": "2026-10-28T15:29:59+05:30"}]))
        self.assertEqual((rg_of(o)["open_pnl"], rg_of(o)["today_pnl"]), (1060.0, 1500.0))

    def test_engine_problem_is_passed_through(self):
        crypto = next(a for a in self.o["accounts"] if a["id"] == "CRYPTO_DIP_REVERSAL")
        self.assertFalse(crypto["engine"]["ok"])

    def test_recent_trades_newest_first_with_account(self):
        self.assertEqual([(t["symbol"], t["account"]) for t in self.o["recent"]], [("PPLPHARMA", "RESULTS_GAP"), ("OLD", "RESULTS_GAP")])

    def test_one_broken_account_does_not_break_the_page(self):
        def flaky(aid):
            if aid == "RESULTS_GAP":
                raise OSError("db locked")
            return fake_summary(aid)
        o = A.overview(now=NOW, summary=flaky)
        self.assertIn("unavailable", rg_of(o)["error"])
        self.assertEqual(o["totals"]["value"], 100000.0)            # the other one still adds up


class TestLiveFlag(unittest.TestCase):
    def test_saved_runs_say_whether_their_strategy_is_paper_traded(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(A, "RUNS_DIR", Path(d)):
            for i, strat in enumerate(("results_gap", "pairs_cash")):
                (Path(d) / f"r{i}.json").write_text(json.dumps({"id": f"r{i}", "status": "done", "created": f"2026-10-2{i}", "market": "equity",
                                                                "strategy": strat, "params": {}}))
            flags = {r["strategy"]: r["live"] for r in A.summaries()}
        self.assertEqual(flags, {"results_gap": True, "pairs_cash": False})


class TestEndpoint(unittest.TestCase):
    def test_get_overview(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), A.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with mock.patch.object(A, "paper_summary", fake_summary), \
                 urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/overview") as r:
                body = json.loads(r.read())
        finally:
            srv.shutdown(); srv.server_close()
        self.assertEqual(len(body["accounts"]), len(A.PAPER_ACCOUNTS))
        self.assertIn("totals", body)


if __name__ == "__main__":
    unittest.main()


class TestNeedsAttention(unittest.TestCase):
    def test_only_recent_differences_reach_the_desk(self):
        vs = {"only_paper": [{"sym": "DOT", "day": "2026-10-30"}], "only_backtest": [{"sym": "KALYANKJIL", "day": "2026-11-13"}]}
        now = datetime(2026, 11, 18, 12, 0, tzinfo=A.IST)
        self.assertEqual(A._recent_differ(vs, now), [{"sym": "KALYANKJIL", "day": "2026-11-13", "side": "only_backtest"}])
        self.assertEqual(A._recent_differ(None, now), [])

    def test_open_positions_carry_their_qty(self):
        # 2026-12-11: the Desk shows how many shares / coins each open position holds
        o = A.overview(now=NOW, summary=with_positions("RESULTS_GAP", [{"symbol": "GLAND", "qty": 3, "profit_now": -217.0, "move_pct": -2.1}]))
        acc = next(a for a in o["accounts"] if a["id"] == "RESULTS_GAP")
        self.assertEqual(acc["open"], [{"symbol": "GLAND", "qty": 3, "profit_now": -217.0, "move_pct": -2.1}])

    def test_expected_now_is_the_backtests_last_day(self):
        self.assertEqual(A._expected_now({"expected": {"2026-12-08": 100_000, "2026-12-09": 101_234.567}}), {"day": "2026-12-09", "value": 101_234.57})
        self.assertIsNone(A._expected_now(None))
        self.assertIsNone(A._expected_now({"note": "started today"}))

    def test_overview_carries_them_per_account(self):
        def summary(aid):
            return fake_summary(aid) | ({"vs_backtest": {"only_paper": [], "only_backtest": [{"sym": "X", "day": "2026-10-28"}]}} if aid == "RESULTS_GAP" else {})
        o = A.overview(now=NOW, summary=summary)
        rg = next(a for a in o["accounts"] if a["id"] == "RESULTS_GAP")
        self.assertEqual(rg["differ"], [{"sym": "X", "day": "2026-10-28", "side": "only_backtest"}])


class TestPaperDeposits(unittest.TestCase):
    """2026-12-04: the account chart shows profit / loss by day; a top-up must count from its own day, so the page gets them."""
    def test_deposits_with_their_time(self):
        import sqlite3
        from engine.database import TradingDB
        with tempfile.TemporaryDirectory() as d:
            db = TradingDB(Path(d) / "t.db")
            db.init_account("RESULTS_GAP", 100000.0)
            db.add_money("RESULTS_GAP", 20000, at="2026-12-02T10:00:00+05:30")
            con = sqlite3.connect(Path(d) / "t.db")
            self.assertEqual(A._deposits(con, "RESULTS_GAP"), [["2026-12-02T10:00:00+05:30", 20000.0]])
            self.assertEqual(A._deposits(con, "CRYPTO_DIP_REVERSAL"), [])
            con.close()

    def test_an_old_db_without_the_table_gives_none(self):
        import sqlite3
        self.assertEqual(A._deposits(sqlite3.connect(":memory:"), "X"), [])
