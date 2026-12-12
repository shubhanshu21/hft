"""engine/binance_dip_reversal.py: the crypto strategy on its own Binance demo account, through the engine's broker interface."""
import importlib
import os
import unittest
from unittest import mock

from engine import binance_dip_reversal as BR
from engine import crypto_dip_reversal as E

RULES = {"ZEC": {"step": 0.001, "min_qty": 0.001, "min_notional": 5, "tick": 0.01}, "BTC": {"step": 0.0001, "min_qty": 0.0001, "min_notional": 50, "tick": 0.1},
         "PEPE": {"step": 1, "min_qty": 1, "min_notional": 5, "tick": 1e-7}}


class FakeBinance:
    def __init__(self):
        self.sent, self.held = [], {}

    def rules(self):
        return RULES

    def set_leverage(self, coin, lev=3):
        self.sent.append(("lev", coin, lev))

    def market(self, coin, side, qty, reduce_only):
        self.sent.append((side, coin, round(qty, 6), reduce_only))
        self.held[coin] = self.held.get(coin, 0) + (qty if side == "buy" else -qty)
        return {"avgPrice": "700.5", "executedQty": str(qty), "orderId": 5}

    def protect(self, coin, qty, stop, target, tick):
        self.sent.append(("protect", coin, round(qty, 6), round(stop, 2), round(target, 2)))
        return {"stop": 1, "target": 2}

    def cancel_all(self, coin):
        self.sent.append(("cancel", coin))

    def positions(self):
        return dict(self.held)

    def last_sell(self, coin):
        return 651.0


class TestAdapter(unittest.TestCase):
    def setUp(self):
        self.f = FakeBinance()
        self.a = BR.Adapter(self.f)

    def test_products_are_strategy_coins_with_binance_step(self):
        self.assertEqual(self.a.products(), {"ZEC": ("ZEC", 0.001), "BTC": ("BTC", 0.0001)})

    def test_buy_in_steps_at_3x_with_real_fill(self):
        r = self.a.place_market_order_fit_margin("ZEC", "buy", 1500)
        self.assertEqual(self.f.sent, [("lev", "ZEC", 3), ("buy", "ZEC", 1.5, False)])
        self.assertEqual((r["average_fill_price"], r["size"]), (700.5, 1500))

    def test_target_call_places_target_and_7pct_stop(self):
        self.a.place_limit_order("ZEC", "sell", 1000, 700 * 1.15, reduce_only=True)
        self.assertEqual(self.f.sent, [("protect", "ZEC", 1.0, 651.0, 805.0)])

    def test_close_sells_what_binance_holds_after_cancelling(self):
        self.f.held = {"ZEC": 1.0}
        self.assertEqual(self.a.close_position("ZEC")["average_fill_price"], 700.5)
        self.assertEqual(self.f.sent, [("cancel", "ZEC"), ("sell", "ZEC", 1.0, True)])

    def test_close_after_binance_stop_reports_its_fill_and_sells_nothing(self):
        self.assertEqual(self.a.close_position("ZEC")["average_fill_price"], 651.0)
        self.assertEqual(self.f.sent, [("cancel", "ZEC")])


class TestSetup(unittest.TestCase):
    def tearDown(self):
        importlib.reload(E)                              # undo the account switch for the other tests

    def test_points_the_engine_at_its_own_account_and_state(self):
        with mock.patch.dict(os.environ, {"BINANCE_DEMO_ORDERS": "true"}), mock.patch.object(BR, "Adapter", lambda real=BR.Adapter: real(FakeBinance())):
            a = BR.setup()
        self.assertEqual(E.ACCOUNT_ID, "BINANCE_DEMO")
        self.assertEqual(E.STATE_FILE.name, "binance_dip_reversal_state.json")
        self.assertIs(E._delta(), a)
        self.assertEqual(E.CONTRACT_VALUE["ZEC"], 0.001)

    def test_off_switch_does_nothing_to_paper(self):
        with mock.patch.dict(os.environ, {"BINANCE_DEMO_ORDERS": "false"}):
            self.assertIsNone(BR.setup())
        self.assertIsNot(E._delta, None)


class PositionIds(unittest.TestCase):
    def test_paper_and_binance_never_share_a_position_id(self):
        import importlib
        import engine.crypto_dip_reversal as E
        paper = E.position_id(1797019800000, "LTC")
        self.assertEqual(paper, "POS_DIPREV_1797019800000_LTC")      # unchanged: open paper positions keep matching
        try:
            from unittest import mock
            with mock.patch.object(E, "ACCOUNT_ID", "BINANCE_DEMO"):
                self.assertNotEqual(E.position_id(1797019800000, "LTC"), paper)
        finally:
            importlib.reload(E)


if __name__ == "__main__":
    unittest.main()


class TestKeptApartFromYourMoney(unittest.TestCase):
    def test_demo_trades_are_not_income(self):
        import sqlite3
        import tempfile
        from pathlib import Path
        from engine import tax_estimate as TE
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "p.db"
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE trades (account_id, strategy, qty, entry_price, exit_price, entry_dt, exit_dt, net_pnl, stt)")
            con.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?)", [("BINANCE_DEMO", "dip_reversal", 1, 1, 2, "2026-12-11", "2026-12-11", 500, 0),
                                                                             ("CRYPTO_DIP_REVERSAL", "dip_reversal", 1, 1, 2, "2026-12-11", "2026-12-11", 100, 0)])
            con.commit(); con.close()
            self.assertEqual([r["account_id"] for r in TE.load_rows(db)], ["CRYPTO_DIP_REVERSAL"])

    def test_own_page_but_not_in_desk_totals(self):
        from engine import backtest_api as api
        self.assertIn("BINANCE_DEMO", dict(api.DEMO_ACCOUNTS))
        self.assertNotIn("BINANCE_DEMO", dict(api.PAPER_ACCOUNTS))
        self.assertTrue(api.market_status("BINANCE_DEMO")[0])


class TestTelegram(unittest.TestCase):
    def tearDown(self):
        importlib.reload(E)

    def test_messages_are_labelled_binance_demo(self):
        from services.utils import telegram
        got = []
        with mock.patch.dict(os.environ, {"BINANCE_DEMO_ORDERS": "true"}), mock.patch.object(BR, "Adapter", lambda real=BR.Adapter: real(FakeBinance())), \
             mock.patch.object(telegram, "send", lambda text, parse_mode="HTML": got.append(text) or True), \
             mock.patch.object(E, "main", lambda argv: telegram.send("BOUGHT · Crypto") and 0):
            BR.main([])
        self.assertTrue(got[0].startswith("🟡 <b>Binance demo</b> (fake money)\nBOUGHT"))
