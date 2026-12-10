"""2026-12-10 (user: "there should be an option to add and remove and topup amount in crypto and equity with proper ledger"):
money in and out of either paper account from the website. A withdrawal is a negative row in `deposits`; it lowers the money put in
AND the booked money (profit unchanged), only up to the free cash; every move is backed up first and made under the engine's
account lock. The crypto engine keeps its money in its own state file, so it applies new moves at the start of each run."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import account_money as M
from engine import account_reset as R
from engine import crypto_dip_reversal as C
from engine.database import TradingDB


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name) / "t.db"
        self.db = TradingDB(self.path)
        for a in ("RESULTS_GAP", "CRYPTO_DIP_REVERSAL"):
            self.db.init_account(a, name="x", capital=100_000.0)

    def tearDown(self):
        self.tmp.cleanup()


class TestWithdraw(Base):
    def test_money_put_in_and_booked_money_both_fall_profit_does_not(self):
        self.db.update_capital("RESULTS_GAP", 110_000.0)               # Rs10k profit
        self.db.withdraw_money("RESULTS_GAP", 30_000, note="rent")
        a = self.db.get_account("RESULTS_GAP")
        self.assertEqual((a["initial_capital"], a["current_capital"]), (70_000.0, 80_000.0))
        self.assertEqual(self.db.deposits_total("RESULTS_GAP"), -30_000.0)

    def test_only_positive_amounts_never_more_than_booked(self):
        for bad in (0, -5):
            with self.assertRaises(ValueError):
                self.db.withdraw_money("RESULTS_GAP", bad)
        with self.assertRaises(ValueError):
            self.db.withdraw_money("RESULTS_GAP", 100_001)
        self.assertEqual(self.db.get_account("RESULTS_GAP")["current_capital"], 100_000.0)

    def test_ledger_lists_every_move_with_its_note_in_order(self):
        self.db.add_money("RESULTS_GAP", 20_000, note="salary", at="2026-12-01T10:00:00+05:30")
        self.db.withdraw_money("RESULTS_GAP", 5_000, note="", at="2026-12-05T10:00:00+05:30")
        self.assertEqual([(r["at"][:10], r["amount"], r["note"]) for r in self.db.money_ledger("RESULTS_GAP")],
                         [("2026-12-01", 20_000.0, "salary"), ("2026-12-05", -5_000.0, "")])


class TestMove(Base):
    def move(self, *a, free=50_000.0, **k):
        calls = []
        with mock.patch("engine.backup_db.backup_once", side_effect=lambda *x, **y: calls.append("backup") or "b.db"), \
                mock.patch.object(M, "account_lock", side_effect=lambda aid, **y: (calls.append(f"lock {aid}"), mock.MagicMock())[1]):
            out = M.move_money(*a, db_path=self.path, free_cash=lambda acc: free, **k)
        return out, calls

    def test_add_backs_up_under_the_lock(self):
        out, calls = self.move("CRYPTO_DIP_REVERSAL", "add", 25_000, "top-up")
        self.assertEqual(calls, ["lock CRYPTO_DIP_REVERSAL", "backup"])
        self.assertEqual((out["put_in"], out["booked"]), (125_000.0, 125_000.0))

    def test_withdraw_is_capped_by_free_cash(self):
        with self.assertRaisesRegex(ValueError, "free cash"):
            self.move("RESULTS_GAP", "withdraw", 50_001)
        self.assertEqual(self.db.get_account("RESULTS_GAP")["current_capital"], 100_000.0)
        out, _ = self.move("RESULTS_GAP", "withdraw", 50_000, "")
        self.assertEqual(out["booked"], 50_000.0)

    def test_bad_requests_change_nothing(self):
        for args in (("NOPE", "add", 10), ("RESULTS_GAP", "steal", 10), ("RESULTS_GAP", "add", 0), ("RESULTS_GAP", "add", "abc"),
                     ("RESULTS_GAP", "add", 2e9)):
            with self.assertRaises(ValueError):
                self.move(*args)
        self.assertEqual(self.db.deposits("RESULTS_GAP"), [])

    def test_note_is_trimmed(self):
        self.move("RESULTS_GAP", "add", 1_000, "  x" * 100)
        self.assertLessEqual(len(self.db.money_ledger("RESULTS_GAP")[0]["note"]), 80)


class TestCryptoEngineApplies(Base):
    def test_new_moves_are_applied_once(self):
        st = {"trading_capital": 102_000.0}
        self.db.add_money("CRYPTO_DIP_REVERSAL", 20_000)
        C.apply_money(st, self.db)
        self.assertEqual((st["trading_capital"], st["deposits_applied"]), (122_000.0, 20_000.0))
        C.apply_money(st, self.db)
        self.assertEqual(st["trading_capital"], 122_000.0)
        self.db.withdraw_money("CRYPTO_DIP_REVERSAL", 5_000)
        C.apply_money(st, self.db)
        self.assertEqual((st["trading_capital"], st["deposits_applied"]), (117_000.0, 15_000.0))

    def test_a_state_rebuilt_from_the_database_counts_moves_as_applied(self):
        self.db.add_money("CRYPTO_DIP_REVERSAL", 20_000)
        bad = Path(self.tmp.name) / "state.json"; bad.write_text("{not json")
        with mock.patch.object(C, "STATE_FILE", bad):
            st = C.load_state(self.db)
        self.assertEqual((st["trading_capital"], st["deposits_applied"]), (120_000.0, 20_000.0))
        C.apply_money(st, self.db)
        self.assertEqual(st["trading_capital"], 120_000.0)

    def test_a_reset_counts_moves_as_applied(self):
        self.db.add_money("CRYPTO_DIP_REVERSAL", 20_000)
        with mock.patch("engine.backup_db.backup_once", return_value="b.db"):
            R.reset_account("CRYPTO_DIP_REVERSAL", "CRYPTO_DIP_REVERSAL", db_path=self.path, state_dir=Path(self.tmp.name))
        st = json.loads((Path(self.tmp.name) / R.ACCOUNTS["CRYPTO_DIP_REVERSAL"]).read_text())
        self.assertEqual((st["trading_capital"], st["deposits_applied"]), (120_000.0, 20_000.0))


class TestEndpoint(Base):
    """POST /api/paper/money through the real HTTP handler."""

    def setUp(self):
        super().setUp()
        import threading
        from http.server import ThreadingHTTPServer
        from engine.backtest_api import Handler
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/api/paper/money"
        real = M.move_money
        self.p = mock.patch.object(M, "move_money", side_effect=lambda a, k, amt, note: real(a, k, amt, note, db_path=self.path,
                                                                                            free_cash=lambda acc: 1_000.0))
        self.p.start(); self.b = mock.patch("engine.backup_db.backup_once", return_value="b.db"); self.b.start()

    def tearDown(self):
        self.p.stop(); self.b.stop(); self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def post(self, body):
        import urllib.error, urllib.request
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_add_and_a_too_big_withdrawal(self):
        code, r = self.post({"account": "RESULTS_GAP", "kind": "add", "amount": 20000, "note": "salary"})
        self.assertEqual((code, r["put_in"], r["booked"]), (200, 120_000.0, 120_000.0))
        code, r = self.post({"account": "RESULTS_GAP", "kind": "withdraw", "amount": 5000})
        self.assertEqual(code, 400)
        self.assertIn("free cash", r["error"])


if __name__ == "__main__":
    unittest.main()
