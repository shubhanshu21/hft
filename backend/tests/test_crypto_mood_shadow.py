"""engine/crypto_mood_shadow.py -- the BTC-mood SHADOW log (2026-12-06): changes no trade, only records what the mood rule would bet.
Pins: no look-ahead (mood of a day uses only earlier days; a quarter's model only buys sold before it), the size rule, the solo-trade
exits the training labels use, and the shadow arithmetic. The model was also checked against hmmlearn 0.3.3 in the research venv
(4 quarters 2023-26: state probabilities within 0.006, same top state every day)."""
import json
import sqlite3
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import numpy as np
import pandas as pd

from engine import crypto_mood_shadow as M


def two_regimes(n=600, seed=0):
    """Calm days (small returns, low vol) then wild days, alternating in long blocks."""
    rs = np.random.RandomState(seed)
    calm = np.c_[rs.normal(0.3, 0.3, n), rs.normal(-1, 0.2, n)]
    wild = np.c_[rs.normal(-0.5, 1.5, n), rs.normal(1.5, 0.3, n)]
    blocks = [calm[i:i + 100] if (i // 100) % 2 == 0 else wild[i:i + 100] for i in range(0, n, 100)]
    return np.vstack(blocks), np.repeat([0, 1] * (n // 200), 100)


def features(days=500, seed=1):
    rs = np.random.RandomState(seed)
    idx = pd.date_range("2022-01-01", periods=days, freq="D")
    return pd.DataFrame({"r": rs.normal(0, 0.03, days), "v": np.abs(rs.normal(0.03, 0.01, days))}, index=idx)


class HmmTest(unittest.TestCase):
    def test_finds_the_two_regimes(self):
        X, truth = two_regimes()
        hm = M.fit_hmm(X, n=2)
        state = np.array([M.filtered(hm, X[:k + 1]).argmax() for k in range(len(X))])
        agree = max((state == truth).mean(), (state != truth).mean())
        self.assertGreater(agree, 0.9)

    def test_filtered_probabilities_sum_to_one_and_ignore_later_rows(self):
        X, _ = two_regimes()
        hm = M.fit_hmm(X, n=3)
        p = M.filtered(hm, X[:250])
        self.assertAlmostEqual(p.sum(), 1.0, places=9)
        np.testing.assert_allclose(p, M._forward(M._log_dens(X, hm["means"], hm["covars"]), hm["start"], hm["trans"])[0][249])


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.F = features()
        hm = M.fit_hmm(((self.F - self.F.mean()) / self.F.std()).to_numpy())
        self.m = M.Model({**{k: np.asarray(v).tolist() for k, v in hm.items()}, "mu": self.F.mean().tolist(), "sd": self.F.std().tolist(),
                          "state_net": [-0.01, 0.0, 0.02], "lo": -0.001, "hi": 0.005})

    def test_mood_uses_only_days_before_the_buy(self):
        t = pd.Timestamp("2022-10-05 13:40")
        before = self.m.probs(self.F, t)
        G = self.F.copy()
        G.loc[G.index >= t.normalize()] *= 50                     # wreck the buy's own day and everything after it
        np.testing.assert_allclose(self.m.probs(G, t), before)
        G.loc[pd.Timestamp("2022-10-04")] *= 50                    # the last complete day before it does count
        self.assertFalse(np.allclose(self.m.probs(G, t), before))

    def test_too_little_history_is_neutral(self):
        np.testing.assert_allclose(self.m.probs(self.F, pd.Timestamp("2022-01-05")), [1 / 3] * 3)

    def test_size_rule(self):
        self.assertEqual([self.m.size(s) for s in (-0.002, -0.001, 0.0, 0.005, 0.01)], [0.5, 1.0, 1.0, 1.5, 1.5])


class SoloExitTest(unittest.TestCase):
    """A buy signalled at bar 0, filled at bar 1's open (100); stop 7% (93), target 15% (115), time stop 4 bars."""
    def run_(self, bars, mid=None):
        o, h, l, c = (np.array(x, float) for x in zip(*bars))
        mid = np.full(len(o), 1e9) if mid is None else np.array(mid, float)
        x = M.solo_exit(o, h, l, c, mid, 0, 0.07, 0.15, 4)
        return x and (x[0], round(float(x[1]), 6), x[2])

    def test_stop_first_and_gap_through_stop_fills_at_open(self):
        self.assertEqual(self.run_([(99, 99, 99, 99), (100, 101, 92, 95), (95,) * 4, (95,) * 4]), (1, 93.0, "stop"))
        self.assertEqual(self.run_([(99,) * 4, (100, 101, 99, 100), (90, 91, 89, 90), (90,) * 4]), (2, 90.0, "stop"))

    def test_target_and_gap_over_target(self):
        self.assertEqual(self.run_([(99,) * 4, (100, 116, 99, 110), (110,) * 4, (110,) * 4]), (1, 115.0, "target"))
        self.assertEqual(self.run_([(99,) * 4, (100, 101, 99, 100), (120, 121, 119, 120), (120,) * 4]), (2, 120.0, "target"))

    def test_close_above_mid_band_sells_at_next_open(self):
        bars = [(99,) * 4, (100, 101, 99, 100), (100, 102, 99, 102), (101.5, 102, 101, 101), (101,) * 4]
        self.assertEqual(self.run_(bars, mid=[1e9, 99, 101, 1e9, 1e9]), (2, 101.5, "exit"))

    def test_time_stop_and_unpriced(self):
        bars = [(99,) * 4] + [(100, 101, 99, 100)] * 4 + [(100, 101, 99, 98.5)] + [(99,) * 4] * 2
        self.assertEqual(self.run_(bars), (5, 98.5, "time"))
        self.assertIsNone(self.run_([(99,) * 4, (np.nan,) * 4, (99,) * 4]))


class FitAndLogTest(unittest.TestCase):
    def setUp(self):
        self.F = features(days=800)
        t = pd.date_range("2022-03-01", "2024-02-01", freq="13h")
        rs = np.random.RandomState(3)
        self.cands = pd.DataFrame({"coin": "BTC", "t": t, "exit_t": t + pd.offsets.Hour(6), "net": rs.normal(0.002, 0.03, len(t))})

    def test_quarter_model_ignores_buys_sold_after_it_starts(self):
        q = pd.Timestamp("2023-07-01")
        prior = list(np.linspace(-0.01, 0.01, 200))
        a = M.fit_quarter(q, self.F, self.cands, prior)
        later = self.cands.copy()
        later.loc[later.exit_t >= q, "net"] = 9.9                   # results only known after the quarter began
        b = M.fit_quarter(q, self.F, later, prior)
        np.testing.assert_allclose(a["state_net"], b["state_net"])
        self.assertAlmostEqual(a["lo"], np.quantile(prior, 0.3))
        self.assertAlmostEqual(a["hi"], np.quantile(prior, 0.7))
        self.assertIn("before 2023-07-01", a["trained_on"])

    def test_fewer_than_100_earlier_scores_means_size_one(self):
        d = M.fit_quarter(pd.Timestamp("2023-04-01"), self.F, self.cands, [0.1] * 99)
        m = M.Model(d)
        self.assertEqual({m.size(x) for x in (-9.0, 0.0, 9.0)}, {1.0})

    def test_cutoffs_use_each_earlier_quarters_own_scores_and_files_are_reused(self):
        real = M.fit_quarter
        seen = {}
        def spy(q, F, cands, prior):
            seen[str(q.date())] = len(prior)
            return real(q, F, cands, prior)
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(M, "fit_quarter", spy):
            q = pd.Timestamp("2023-10-01")
            M.load_or_fit(q, self.F, lambda: self.cands, model_dir=Path(d))
            n = {e: int(((self.cands.t >= pd.Timestamp(e)) & (self.cands.t < pd.Timestamp(e) + M.QUARTER)).sum())
                 for e in ("2023-01-01", "2023-04-01", "2023-07-01")}
            self.assertEqual(seen, {"2023-01-01": 0, "2023-04-01": n["2023-01-01"], "2023-07-01": n["2023-01-01"] + n["2023-04-01"],
                                    "2023-10-01": sum(n.values())})
            m1 = M.Model(json.loads((Path(d) / "2023-07-01.json").read_text()))
            expect = M.quarter_scores(m1, self.F, self.cands, pd.Timestamp("2023-07-01"))
            self.assertEqual(len(expect), n["2023-07-01"])
            seen.clear()
            M.load_or_fit(q, self.F, lambda: self.cands, model_dir=Path(d))
            self.assertEqual(seen, {})                               # read back from the file, nothing refitted

    def test_log_scales_each_trade_and_names_todays_mood(self):
        class Fake:
            d = {"quarter": "2023-07-01"}
            def score(self, F, t):
                return {pd.Timestamp("2023-08-01 20:00"): -1.0, pd.Timestamp("2023-08-02 09:05"): 1.0}.get(t, 0.0)
            def size(self, s):
                return 0.5 if s < 0 else 1.5 if s > 0 else 1.0
            def probs(self, F, t):
                return np.array([0.2, 0.3, 0.5])
        seen = []
        def model_for(q):
            seen.append(q)
            return Fake()
        trades = [{"trade_id": 1, "symbol": "SOL", "entry_dt": "2023-08-02T01:35:08.6+05:30", "net_pnl": -1200.0},   # 20:05:08 UTC
                  {"trade_id": 2, "symbol": "ETH", "entry_dt": "2023-08-02T14:40:05+05:30", "net_pnl": 600.0}]
        log = M.build_log(trades, self.F, model_for, pd.Timestamp("2023-08-03 10:00"))
        self.assertEqual([(r["size"], r["shadow_pnl"]) for r in log["trades"]], [(0.5, -500.0), (1.5, 750.0)])   # x size x 5/6
        self.assertEqual((log["live_total"], log["shadow_total"]), (-600.0, 250.0))
        self.assertEqual(log["today"]["mood"], "middling")
        self.assertEqual(set(seen), {pd.Timestamp("2023-07-01")})
        json.dumps(log)

    def test_live_trades_reads_only_the_crypto_account(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "t.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE trades (trade_id INTEGER, account_id TEXT, symbol TEXT, entry_dt TEXT, exit_dt TEXT, net_pnl REAL)")
                c.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?)", [(1, "CRYPTO_DIP_REVERSAL", "BTC", "2026-11-02T10:00:05+05:30", "x", 5.0),
                                                                           (2, "RESULTS_GAP", "ABC", "2026-11-01T09:30:05+05:30", "x", 9.0)])
            self.assertEqual([t["trade_id"] for t in M.live_trades(db)], [1])


class NightlyTest(unittest.TestCase):
    def test_runs_nightly_after_the_crypto_candles(self):
        from engine import nightly
        names = [n for n, _, _ in nightly.STEPS]
        self.assertIn(("crypto mood shadow", [nightly.PY, "-m", "engine.crypto_mood_shadow"], {0}), nightly.STEPS)
        self.assertLess(names.index("crypto data"), names.index("crypto mood shadow"))


if __name__ == "__main__":
    unittest.main()
