"""2026-12-12: cash dividends on swing holdings (markets/equity/dividends.py) -- parsed from NSE corporate actions, paid in the one-pot
replay and live, taxed as income from other sources (slab rate)."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from core import india_tax as T
from markets.equity import dividends as DV

TAB = {"ITC": [("2024-05-10", 6.25), ("2024-08-01", 7.5)]}


class Parse(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(DV.amount("Dividend - Rs 12 Per Share"), 12.0)
        self.assertEqual(DV.amount("Annual General Meeting/Dividend - Re 0.50 Per Share"), 0.5)
        self.assertEqual(DV.amount("Interim Dividend - Rs 5 Per Share And Special Dividend - Rs 3.50 Per Share"), 8.5)
        self.assertEqual(DV.amount("Bonus 1:1"), 0.0)

    def test_rows_eq_only_with_cash(self):
        rows = [{"symbol": "ITC", "series": "EQ", "exDate": "10-May-2024", "subject": "Dividend - Rs 6.25 Per Share"},
                {"symbol": "X", "series": "BE", "exDate": "10-May-2024", "subject": "Dividend - Rs 1 Per Share"},
                {"symbol": "Y", "series": "EQ", "exDate": "10-May-2024", "subject": "Face Value Split"}]
        df = DV.parse(rows)
        self.assertEqual(df.to_dict("records"), [{"sym": "ITC", "ex_date": "2024-05-10", "amount": 6.25}])


class Window(unittest.TestCase):
    def test_ex_dates_after_the_buy_up_to_the_sale(self):
        self.assertEqual(DV.paid("ITC", "2024-05-10", "2024-08-01", TAB), 7.5)    # bought ON the ex-date: no first dividend
        self.assertEqual(DV.paid("ITC", "2024-05-09", "2024-08-01", TAB), 13.75)  # sold at the open of the ex-date: still paid
        self.assertEqual(DV.paid("ITC", "2024-05-09", "2024-07-31", TAB), 6.25)
        self.assertEqual(DV.paid("NONE", "2024-01-01", "2025-01-01", TAB), 0.0)


class Replay(unittest.TestCase):
    def test_swing_sale_gets_its_dividend(self):
        from engine import shared_cash_backtest as SC
        res = {"earnings_drift": {"days": ["2024-05-09", "2024-08-01"], "equity": [1, 1], "metrics": {}, "trades": [],
                                  "events": [[{"t": "buy", "sym": "ITC", "px": 400.0}], [{"t": "sell", "sym": "ITC", "px": 400.0, "days": 60}]]}}
        with mock.patch.object(DV, "table", return_value=TAB):
            out = SC.replay(res, 100_000)
        sale = [e for evs in out["events"] for e in evs if e.get("t") == "sell"][0]
        self.assertAlmostEqual(sale["div"], sale["q"] * 13.75, places=2)
        self.assertGreater(sale["pnl"], 0)                       # flat price, costs paid, dividend more than covers them

    def test_tax_treats_it_as_other_income(self):
        from engine import backtest_tax as BT
        r = {"days": ["2024-08-01"], "events": [[{"t": "sell", "sym": "ITC", "q": 10, "px": 400, "entry": 400, "pnl": 100.0, "div": 137.5,
                                                   "days": 60, "strat": "earnings_drift"}]]}
        inc = BT.incomes(r, "equity", ["earnings_drift"])
        self.assertEqual([(i.kind, round(i.amount, 2)) for i in inc if i.kind == "div"], [("div", 137.5)])
        self.assertAlmostEqual(sum(i.amount for i in inc if i.kind == "st"), 100.0 - 137.5 + 0.001 * 10 * 800, places=2)

    def test_div_taxed_at_slab(self):
        row, _ = T.year_tax(2025, [T.Income(date(2025, 6, 1), "div", 100_000)], T.Carry(), other_income=2_000_000)
        base, _ = T.year_tax(2025, [], T.Carry(), other_income=2_000_000)
        self.assertAlmostEqual(row["tax"] - base["tax"], 100_000 * 0.25 * 1.04, delta=1)   # FY 2025: Rs20-24L slab 25% + cess


class Live(unittest.TestCase):
    def test_pays_once_and_skips_day_trades(self):
        from engine.database import TradingDB
        from engine import tax_estimate as TE
        db = TradingDB(Path(tempfile.mkdtemp()) / "t.db")
        db.init_account("RESULTS_GAP", capital=100_000)
        db.open_position("POS_ED_ITC", "ITC", "long", 10, 400.0, 0.0, 0.0, 400.0, account_id="RESULTS_GAP", strategy="earnings_drift",
                         state=json.dumps({"entry_date": "2024-05-09"}))
        db.open_position("POS_RG_ITC", "ITC", "long", 50, 400.0, 0.0, 0.0, 400.0, account_id="RESULTS_GAP", strategy="results_gap", state="{}")
        lines = DV.pay(db, date(2024, 5, 20), t=TAB)
        self.assertEqual(len(lines), 1)
        self.assertAlmostEqual(db.get_account("RESULTS_GAP")["current_capital"], 100_062.5)
        self.assertEqual(DV.pay(db, date(2024, 5, 21), t=TAB), [])                   # not paid twice
        DV.pay(db, date(2024, 8, 2), t=TAB)
        self.assertAlmostEqual(db.get_account("RESULTS_GAP")["current_capital"], 100_137.5)
        self.assertEqual(int(db.get_position("POS_ED_ITC")["qty"]), 10)              # holding unchanged
        self.assertEqual({i.kind for i in TE.incomes(TE.load_rows(db.db_path))}, {"div"})


if __name__ == "__main__":
    unittest.main()
