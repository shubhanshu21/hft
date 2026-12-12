"""engine/shared_cash_backtest.py: the equity strategies replayed from ONE pot of money in the live order."""
import unittest

from engine import shared_cash_backtest as SC
from markets.equity.strategies.tf_daily.earnings_drift import strategy as ED
from markets.equity.strategies.tf_intraday.results_gap import strategy as RG

DAYS = ["2025-01-01", "2025-01-02", "2025-01-03"]


def res(events, bars=None):
    return {"days": DAYS, "events": events, "bars": bars or {}}


def buy(sym, px, note=""):
    return {"t": "buy", "sym": sym, "px": px, "note": note}


def sell(sym, px, entry=None, days=40):
    return {"t": "sell", "sym": sym, "px": px, "entry": entry, "days": days}


class Replay(unittest.TestCase):
    def setUp(self):                                    # the worked amounts below use 10 drift slots (live: 5 since 2026-12-12)
        from unittest import mock
        from engine import earnings_drift as EDE                # ... and drift's old half share (live: 75% since 2026-12-12)
        for p in (mock.patch.object(ED, "K", 10), mock.patch.object(EDE, "ACCOUNT_SHARE", 0.5)):
            p.start(); self.addCleanup(p.stop)

    def test_results_gap_alone_is_its_own_backtest(self):
        r = res([[], [buy("A", 100.0), sell("A", 110.0, entry=100.0)], []])
        out = SC.replay({"results_gap": r}, 100_000, 3.0)
        q = int(100_000 * 3 // 100)
        self.assertEqual(out["equity"][-1], round(100_000 + q * 10 - RG.costs(100, 110, q)["total"]))

    def test_drift_cash_leaves_less_for_momentum(self):
        drift = res([[buy(s, 100.0) for s in "ABCDEFGHIJ"], [], []])      # 10 slots x half the account
        mom = res([[buy(f"M{k}", 100.0) for k in range(20)], [], []])       # 20 slots x 75% -> wants Rs75k, only Rs50k is free
        out = SC.replay({"earnings_drift": drift, "momentum_12_1": mom}, 100_000)
        bought = [e for e in out["events"][0] if e["t"] == "buy"]
        self.assertEqual(sum(e["q"] * e["px"] for e in bought if e["strat"] == "earnings_drift"), 50_000)
        self.assertLessEqual(sum(e["q"] * e["px"] for e in bought), 100_000)
        self.assertGreater([p for p in out["parts"] if p["strategy"] == "momentum_12_1"][0]["skipped_for_cash"], 0)
        self.assertEqual({p["strategy"]: p["money"] for p in out["parts"]},
                         {"earnings_drift": "50% of booked money", "momentum_12_1": "75% of booked money"})   # shown on the website

    def test_size_hook_resizes_swing_buys_and_default_is_unchanged(self):
        mom = res([[buy("M", 100.0)], [], []])
        base = SC.replay({"momentum_12_1": mom}, 100_000)
        same = SC.replay({"momentum_12_1": mom}, 100_000, size=lambda n, e, slot, d: slot)
        self.assertEqual(base["equity"], same["equity"])
        dbl = SC.replay({"momentum_12_1": mom}, 100_000, size=lambda n, e, slot, d: slot * 2)
        q = lambda r: [x for x in r["events"][0] if x["t"] == "buy"][0]["q"]
        self.assertEqual((q(base), q(dbl)), (3750 // 100, 7500 // 100))      # 75% x Rs1L / 20 slots, then double

    def test_results_gap_capped_by_pledge_margin(self):
        drift = res([[buy(s, 100.0) for s in "ABCDEFGHIJ"], [], []])
        rg = res([[], [buy("X", 100.0), sell("X", 100.0, entry=100.0)], []])
        mom = res([[], [], []])
        out = SC.replay({"earnings_drift": drift, "results_gap": rg, "momentum_12_1": mom}, 100_000, 5.0)
        x = [e for e in out["events"][1] if e["t"] == "buy" and e["sym"] == "X"][0]
        self.assertEqual(x["q"], int(min(100_000 * 5, (50_000 + 0.75 * 50_000) * 5) // 100))   # margin, not 5x the account

    def test_swing_sale_books_delivery_costs_and_frees_cash(self):
        drift = res([[buy("A", 100.0)], [sell("A", 120.0)], []])
        out = SC.replay({"earnings_drift": drift}, 100_000)
        q = ED.share_qty(100, 100_000 / ED.K, 100_000)
        self.assertEqual(out["equity"][-1], round(100_000 + q * 20 - ED.delivery_costs(100, 120, q)["total"]))
        self.assertEqual(out["pos"][-1], [])

    def test_day_value_uses_closes(self):
        drift = res([[buy("A", 100.0)], [], []], bars={"A": [[100, 100, 100, 100], [100, 130, 100, 130], None]})
        out = SC.replay({"earnings_drift": drift}, 100_000)
        q = ED.share_qty(100, 100_000 / ED.K, 100_000)
        self.assertEqual(out["equity"][1], round(100_000 + q * 30))
        self.assertEqual(out["equity"][2], round(100_000 + q * 30))       # no bar: last close carries


if __name__ == "__main__":
    unittest.main()


class TestListOnly(unittest.TestCase):
    def test_list_only_amount_is_the_replays_big(self):
        # the strategies size at 1x on the listing run; if BIG ever changes, they must change with it
        from markets.equity.strategies.tf_daily.earnings_drift import strategy as EDS
        self.assertEqual(EDS.LIST_ONLY, SC.BIG)
