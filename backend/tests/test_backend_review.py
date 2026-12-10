"""Fixes from the 2026-10-29 backend review (security-reviewer + code-reviewer skills)."""
import json
import unittest
import warnings
from datetime import date

import pandas as pd

from engine import backtest_api as A


class FakeHandler:
    """Just enough of BaseHTTPRequestHandler for Handler._send."""
    def __init__(self, exc):
        self.exc, self.headers_sent = exc, []
        self.wfile = self
    def send_response(self, code): self.code = code
    def send_header(self, k, v): self.headers_sent.append((k, v))
    def end_headers(self): pass
    def write(self, body): raise self.exc


class TestClientGone(unittest.TestCase):
    def test_browser_closing_early_is_not_a_crash(self):
        # 2026-10-28 journal: a closed tab raised BrokenPipeError inside _send, then the 503 fallback hit the same dead socket
        for exc in (BrokenPipeError(), ConnectionResetError()):
            A.Handler._send(FakeHandler(exc), 200, {"ok": True})          # must not raise

    def test_other_errors_still_surface(self):
        with self.assertRaises(OSError):
            A.Handler._send(FakeHandler(OSError("disk")), 200, {})


class TestNoDeprecatedTimedelta(unittest.TestCase):
    def test_futures_eod_rows_concat_without_future_warning(self):
        from markets.commodity import futures_eod as F
        old = pd.DataFrame([{c: None for c in F.COLS} | {"date": pd.Timestamp("2026-10-01"), "oi": 5.0, "source": "bhavcopy"}], columns=F.COLS)
        new = F.rows_frame([{c: None for c in F.COLS} | {"date": pd.Timestamp("2026-10-02"), "source": "upstox"}])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            out = pd.concat([old.astype({"oi": "float64"}), new], ignore_index=True)
        self.assertEqual(len(out), 2)


class TestEquityMarginShown(unittest.TestCase):
    def pos(self, state):
        return {"symbol": "X", "qty": 100, "entry_price": 500.0, "state": json.dumps(state), "instrument_key": "NSE_EQ|X"}

    def test_margin_follows_upstox_leverage_for_that_stock(self):
        p = self.pos({"upstox_leverage": 1.0}); A._value_results_gap(p, {})
        self.assertEqual(p["margin_used"], 50000.0)                      # a 1x stock blocks the full Rs50,000
        p = self.pos({"upstox_leverage": 5.0}); A._value_results_gap(p, {})
        self.assertEqual(p["margin_used"], 10000.0)
        p = self.pos({}); A._value_results_gap(p, {})                    # older positions without the field: Upstox's usual 5x
        self.assertEqual(p["margin_used"], 10000.0)

    def test_momentum_holding_is_cash_and_shown_as_a_swing(self):
        """2026-12-04: momentum holdings were shown as results-gap day trades ("sold at 15:20 today", 5x margin, intraday fees)."""
        from markets.equity.strategies.tf_daily.earnings_drift.strategy import delivery_costs
        from markets.equity.strategies.tf_daily.momentum_12_1 import strategy as M
        p = {**self.pos({"entry_date": "2026-12-01"}), "strategy": M.NAME}
        A._value_results_gap(p, {"NSE_EQ|X": {"ltp": 510.0}})
        self.assertEqual(p["margin_used"], 50000.0)                      # cash only: the full cost is in it
        self.assertAlmostEqual(p["fees_if_sold"], delivery_costs(500.0, 510.0, 100)["total"], places=2)
        self.assertNotIn("15:20", p["size_text"])
        self.assertIn("top 20", p["size_text"])
        self.assertEqual(p["size_text"], "100 shares · kept while in the month's top 20")   # 2026-12-10: short; the buy date is in Since


if __name__ == "__main__":
    unittest.main()


class TestBackupsArePrivate(unittest.TestCase):
    def test_new_backup_file_is_readable_by_its_owner_only(self):
        # 2026-10-29 review: the DB and its 99 backups were world-readable (644); existing files were chmod 600, new ones must be too
        import os
        import sqlite3
        import stat
        import tempfile
        from pathlib import Path
        from engine import backup_db
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "t.db"
            sqlite3.connect(db).close()
            out = backup_db.backup_once(db, Path(d) / "b", kind="hourly")
            self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)


class TestCryptoIfSoldNow(unittest.TestCase):
    def test_fees_match_what_the_engine_books_on_a_market_exit(self):
        # 2026-10-29 review: the page used a flat 0.02% a side; the engine books (taker + slippage) on the buy AND on a market sell
        from markets.crypto.strategies.tf_5min.dip_reversal import strategy as DR
        p = {"symbol": "SOL", "qty": 10.0, "entry_price": 100.0, "direction": "long", "current_stop": 93.0, "state": "{}"}
        A._value_crypto(p, {"crypto": {"prices": {"SOL": 110.0}, "usdtinr": 90.0, "timestamp": "t"}})
        per_side = DR.TAKER + DR.SLIP.get("SOL", 0.00015)
        self.assertAlmostEqual(p["fees_if_sold"], round(100.0 * 10 * 2 * per_side * 90.0, 2))
        self.assertAlmostEqual(p["net_if_sold"], round((110.0 - 100.0) * 10 * 90.0 - p["fees_if_sold"], 2))
