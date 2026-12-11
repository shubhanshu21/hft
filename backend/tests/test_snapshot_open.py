"""2026-12-11: the nightly 'open value' step puts open-trade profit on each account's newest snapshot (account chart = booked + open)."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from engine import backtest_api as A
from engine import nightly as N
from engine.database import TradingDB


class TestSnapshotOpen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name) / "t.db"
        self.db = TradingDB(self.path)
        for aid, _ in A.PAPER_ACCOUNTS:
            self.db.init_account(aid, name=aid, capital=100_000)

    def tearDown(self):
        self.tmp.cleanup()

    def opens(self):
        with sqlite3.connect(self.path) as con:
            return dict(con.execute("SELECT account_id, open_pnl FROM portfolio_snapshots WHERE id IN (SELECT MAX(id) FROM portfolio_snapshots GROUP BY account_id)"))

    def test_newest_snapshot_gets_open_profit_and_unpriced_is_skipped(self):
        crypto, equity = (a for a, _ in A.PAPER_ACCOUNTS)
        self.db.record_snapshot(crypto); self.db.record_snapshot(crypto); self.db.record_snapshot(equity)
        books = {crypto: [{"profit_now": 120.5}, {"profit_now": -20.0}], equity: [{"profit_now": 50.0}, {"profit_now": None}]}
        out = A.snapshot_open(summary=lambda aid: {"positions": books[aid]}, db=self.db)
        self.assertEqual(out[crypto], 100.5)
        self.assertIn("no price", out[equity])
        self.assertEqual(self.opens(), {crypto: 100.5, equity: None})
        with sqlite3.connect(self.path) as con:                          # only the newest crypto row changed
            self.assertEqual(con.execute("SELECT COUNT(*) FROM portfolio_snapshots WHERE open_pnl IS NOT NULL").fetchone()[0], 1)

    def test_no_snapshot_yet(self):
        out = A.snapshot_open(summary=lambda aid: {"positions": []}, db=self.db)
        self.assertTrue(all(v == "no snapshot yet" for v in out.values()))

    def test_nightly_runs_it(self):
        self.assertIn(("open value", [N.PY, "-m", "engine.backtest_api", "--snapshot-open"], {0}), N.STEPS)


if __name__ == "__main__":
    unittest.main()
