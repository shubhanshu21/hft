"""engine/backtest_tax.py: every sale becomes the right kind of taxable income; the website result gets the after-tax curve."""
import unittest
from datetime import date

from engine import backtest_tax as BT


def sell(**k):
    return {"t": "sell", "q": 10, "px": 110.0, "entry": 100.0, "pnl": 90.0} | k


class Incomes(unittest.TestCase):
    def test_kinds(self):
        r = {"days": ["2025-06-02", "2026-08-03"],
             "events": [[sell(strat="results_gap"), sell(strat="earnings_drift", days=60), {"t": "buy"}],
                        [sell(strat="momentum_12_1", days=400)]]}
        got = BT.incomes(r, "equity", ["results_gap", "earnings_drift", "momentum_12_1"])
        self.assertEqual([(i.kind, round(i.amount, 2)) for i in got], [("spec", 90), ("st", 92.1), ("lt", 92.1)])  # + STT 0.1% x 2,100
        biz = BT.incomes(r, "equity", ["earnings_drift"], swing="business")
        self.assertEqual([i.kind for i in biz], ["spec", "nonspec", "nonspec"])

    def test_twelve_months_exactly_is_short_term(self):
        r = {"days": ["2026-06-01"], "events": [[sell(days=365)]]}           # bought 2025-06-01
        self.assertEqual(BT.incomes(r, "equity", ["momentum_12_1"])[0].kind, "st")
        r = {"days": ["2026-06-02"], "events": [[sell(days=366)]]}
        self.assertEqual(BT.incomes(r, "equity", ["momentum_12_1"])[0].kind, "lt")

    def test_crypto_rules(self):
        r = {"days": ["2025-06-02"], "events": [[sell(pnl=80.0)]]}
        self.assertEqual(BT.incomes(r, "crypto", ["dip_reversal"], "business")[0].kind, "spec")
        strict = BT.incomes(r, "crypto", ["dip_reversal"], "strict")[0]
        self.assertEqual((strict.kind, strict.amount), ("vda", 100.0))          # price gain, fees not deducted


class Apply(unittest.TestCase):
    def result(self):
        days = [f"2025-{m:02d}-01" for m in range(4, 13)]
        eq = [1_000_000] + [3_000_000] * 8
        return {"days": days, "equity": eq, "events": [[], [sell(strat="results_gap", pnl=2_000_000)]] + [[]] * 7,
                "metrics": {"trading_days": 9, "closed_profit": 2_000_000, "start_capital": 1_000_000}}

    def test_after_tax_curve_and_rows(self):
        r = BT.apply(self.result(), "equity", ["results_gap"], {"capital": 1_000_000})
        self.assertEqual(r["equity_pretax"][-1], 3_000_000)
        self.assertEqual(r["equity"][-1], 3_000_000 - 208_000)
        self.assertEqual(r["metrics"]["final_pretax"], 3_000_000)
        self.assertEqual(r["metrics"]["tax_paid"], 208_000)
        self.assertEqual(r["tax"]["years"][0]["fy"], "2025-26")

    def test_none_leaves_it(self):
        r = BT.apply(self.result(), "equity", ["results_gap"], {"capital": 1_000_000, "tax": "none"})
        self.assertNotIn("tax", r)
        self.assertEqual(r["equity"][-1], 3_000_000)


class Validate(unittest.TestCase):
    def test_choices(self):
        from engine.backtest_api import tax_params
        self.assertEqual(tax_params({}, "equity"), {"tax": "law", "swing": "capital_gains", "other_income": 0.0})
        self.assertEqual(tax_params({}, "crypto")["tax"], "business")
        for bad in ({"tax": "strict"}, {"swing": "x"}, {"other_income": -1}):
            with self.assertRaises(ValueError):
                tax_params(bad, "equity")


if __name__ == "__main__":
    unittest.main()
