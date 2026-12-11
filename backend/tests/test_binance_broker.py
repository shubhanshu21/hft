import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.broker import binance_broker as BD

RULES = {"BTC": {"step": 0.001, "min_qty": 0.001, "min_notional": 100}, "ZEC": {"step": 0.01, "min_qty": 0.01, "min_notional": 5}}


class FakeBroker:
    def __init__(self, held):
        self.held, self.sent = held, []

    def positions(self):
        return self.held

    def rules(self):
        return RULES

    def set_leverage(self, coin, lev=3):
        self.lev = lev

    def market(self, coin, side, qty, ro):
        self.sent.append((coin, side, qty, ro))
        return {"orderId": 1, "avgPrice": "700"}


class TestPlan(unittest.TestCase):
    def test_buy_new_paper_position_rounded_down(self):
        self.assertEqual(BD.plan({"ZEC": 1.237}, {}, RULES, {"ZEC": 700}), [("ZEC", "buy", 1.23, False)])

    def test_sell_what_paper_closed(self):
        self.assertEqual(BD.plan({}, {"ZEC": 1.23}, RULES, {}), [("ZEC", "sell", 1.23, True)])

    def test_nothing_when_matched(self):
        self.assertEqual(BD.plan({"ZEC": 1.23}, {"ZEC": 1.23}, RULES, {"ZEC": 700}), [])

    def test_too_small_and_unlisted_skipped(self):
        self.assertEqual(BD.plan({"BTC": 0.0015, "XYZ": 5}, {}, RULES, {"BTC": 40000}), [])   # 0.001 BTC = $40 < $100 min


class TestSync(unittest.TestCase):
    def test_orders_and_log(self):
        with tempfile.TemporaryDirectory() as d:
            log, b = Path(d) / "o.jsonl", FakeBroker({"BTC": 0.002})
            lines = BD.sync({"open_positions": {"ZEC": {"qty": 1, "entry_price": 711.7}}}, b, log)
            self.assertEqual(b.sent, [("BTC", "sell", 0.002, True), ("ZEC", "buy", 1.0, False)])
            self.assertEqual(len(lines), 2)
            rows = [json.loads(x) for x in log.read_text().splitlines()]
            self.assertEqual(rows[1]["paper_px"], 711.7)

    def test_buy_over_rs1l_margin_budget_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            b = FakeBroker({})          # 1,000 ZEC at $700 / 3x = $233k margin >> Rs1L / 90 = $1,111
            lines = BD.sync({"open_positions": {"ZEC": {"qty": 1000, "entry_price": 700}}}, b, Path(d) / "o.jsonl", fx=90)
            self.assertEqual(b.sent, [])
            self.assertIn("budget", lines[0])
            b2 = FakeBroker({})         # 4 ZEC = $933 margin fits
            BD.sync({"open_positions": {"ZEC": {"qty": 4, "entry_price": 700}}}, b2, Path(d) / "o.jsonl", fx=90)
            self.assertEqual(b2.sent, [("ZEC", "buy", 4.0, False)])
            self.assertEqual(b2.lev, 3)

    def test_off_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BINANCE_DEMO_ORDERS", None)
            self.assertFalse(BD.enabled())

    def test_demo_host_only(self):
        self.assertEqual(BD.HOST, "https://demo-fapi.binance.com")


if __name__ == "__main__":
    unittest.main()


class TestFillPrice(unittest.TestCase):
    def test_market_order_waits_for_the_real_fill_price(self):
        b = BD.BinanceDemo.__new__(BD.BinanceDemo)
        calls = []
        def req(m, path, params=None):
            calls.append((m, path))
            return {"orderId": 7, "avgPrice": "0.00"} if m == "POST" or len(calls) < 3 else {"orderId": 7, "avgPrice": "0.7694", "status": "FILLED"}
        b._req = req
        with mock.patch.object(BD.time, "sleep"):
            r = b.market("XRP", "buy", 20, False)
        self.assertEqual(float(r["avgPrice"]), 0.7694)
        self.assertEqual(calls[0], ("POST", "/fapi/v1/order"))


class TestStatus(unittest.TestCase):
    def test_round_trips_pair_buys_and_sells(self):
        orders = [{"coin": "ZEC", "side": "buy", "qty": 1, "fill": 700, "at": "a"}, {"coin": "BTC", "side": "buy", "qty": 1, "fill": 0, "at": "b", "error": "x"},
                  {"coin": "ZEC", "side": "sell", "qty": 1, "fill": 710, "at": "c"}]
        self.assertEqual(BD.round_trips(orders), [{"coin": "ZEC", "bought": "a", "sold": "c", "qty": 1.0, "entry": 700.0, "exit": 710, "pnl_usdt": 10.0}])

    def test_status_synced_with_binance(self):
        b = FakeBroker({})
        b.usdt = lambda: 5000.0
        def req(m, p, params=None):
            if p == "/fapi/v1/userTrades":
                if params["symbol"] == "AUSDT":
                    return [{"orderId": 1, "time": 0, "side": "BUY", "qty": "1", "price": "1", "realizedPnl": "0", "commission": "0"}]
                return [{"orderId": 99, "time": 3000, "side": "SELL", "qty": "0.01", "price": "61", "realizedPnl": "-0.5", "commission": "0"}]
            if p == "/fapi/v1/income":
                return [{"asset": "USDT", "incomeType": "COMMISSION", "income": "-1", "time": 2000, "symbol": "SOLUSDT"},
                        {"asset": "USDT", "incomeType": "REALIZED_PNL", "income": "10", "time": 1000, "symbol": "SOLUSDT"},
                        {"asset": "USDT", "incomeType": "TRANSFER", "income": "5000", "time": 500, "symbol": ""}]
            return [{"symbol": "ZECUSDT", "positionAmt": "1", "entryPrice": "711", "markPrice": "720", "unRealizedProfit": "2"}]
        b._req = req
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "o.jsonl"
            log.write_text('{"coin": "A", "side": "buy", "qty": 1, "fill": 1, "order_id": 1, "at": "x"}\n')
            s = BD.status(b, log, fx=100)
        self.assertEqual(s["curve"], [[1, 1000.0], [2, 900.0]])            # every profit/fee Binance has, the deposit ignored
        self.assertEqual(s["totals"]["pnl_inr"], 1100.0)                   # + 2 USDT open
        self.assertEqual(s["totals"]["wallet_inr"], 500000.0)
        self.assertEqual(sorted((f["coin"], f["mirror"]) for f in s["fills"]), [("A", True), ("SOL", False), ("ZEC", False)])

    def test_our_account_is_rs1l_plus_mirror_trades_only(self):
        b = FakeBroker({})
        b.usdt = lambda: 5000.0
        def req(m, p, params=None):
            if p == "/fapi/v1/income":
                return [{"asset": "USDT", "incomeType": "REALIZED_PNL", "income": "-2", "time": 500, "symbol": "SOLUSDT"},     # manual, before
                        {"asset": "USDT", "incomeType": "REALIZED_PNL", "income": "3", "time": 2000, "symbol": "ZECUSDT"}]     # mirror
            if p == "/fapi/v1/userTrades":
                return []
            return [{"symbol": "ZECUSDT", "positionAmt": "3", "entryPrice": "100", "markPrice": "101", "unRealizedProfit": "3"}]
        b._req = req
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "o.jsonl"
            log.write_text('{"coin": "ZEC", "side": "buy", "qty": 3, "fill": 100, "order_id": 1, "at": "1970-01-01T00:00:01+00:00"}\n')
            s = BD.status(b, log, fx=100)
        self.assertEqual(s["ours"], {"value_inr": 100600.0, "pnl_inr": 600.0, "margin_inr": 10000.0, "free_inr": 90300.0})
