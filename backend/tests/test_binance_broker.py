import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.broker import binance_broker as BD


class TestClient(unittest.TestCase):
    def test_off_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BINANCE_DEMO_ORDERS", None)
            self.assertFalse(BD.enabled())

    def test_demo_host_only(self):
        self.assertEqual(BD.HOST, "https://demo-fapi.binance.com")

    def test_price_on_tick_grid(self):
        self.assertEqual((BD.price_str(651.237, 0.01), BD.price_str(46916.04, 0.1), BD.price_str(0.76941, 0.0001)), ("651.24", "46916.0", "0.7694"))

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
    def test_status_shows_binance_figures(self):
        b = BD.BinanceDemo.__new__(BD.BinanceDemo)
        b.usdt = lambda: 5000.0
        def req(m, p, params=None):
            return {"/fapi/v1/userTrades": [{"orderId": 99, "time": 3000, "side": "SELL", "qty": "0.01", "price": "61", "realizedPnl": "-0.5", "commission": "0"}],
                    "/fapi/v1/income": [{"asset": "USDT", "incomeType": "COMMISSION", "income": "-1", "time": 2000, "symbol": "SOLUSDT"},
                                        {"asset": "USDT", "incomeType": "REALIZED_PNL", "income": "10", "time": 1000, "symbol": "SOLUSDT"},
                                        {"asset": "USDT", "incomeType": "TRANSFER", "income": "5000", "time": 500, "symbol": ""}],
                    "/fapi/v1/openOrders": [{"symbol": "ZECUSDT", "type": "LIMIT", "price": "805"}],
                    "/fapi/v1/openAlgoOrders": [{"symbol": "ZECUSDT", "triggerPrice": "651"}],
                    "/fapi/v2/positionRisk": [{"symbol": "ZECUSDT", "positionAmt": "1", "entryPrice": "700", "markPrice": "702", "unRealizedProfit": "2"}]}[p]
        b._req = req
        s = BD.status(b, fx=100)
        self.assertEqual(s["curve"], [[1, 1000.0], [2, 900.0]])            # every profit/fee Binance has, the deposit ignored
        self.assertEqual(s["totals"]["pnl_inr"], 1100.0)                   # + 2 USDT open
        self.assertEqual(s["totals"]["wallet_inr"], 500000.0)
        self.assertEqual(s["waiting"], [{"coin": "ZEC", "type": "target", "price": 805.0}, {"coin": "ZEC", "type": "stop", "price": 651.0}])
        self.assertEqual([f["coin"] for f in s["fills"]], ["SOL", "ZEC"])


if __name__ == "__main__":
    unittest.main()
