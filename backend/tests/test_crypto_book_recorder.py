"""engine/crypto_book_recorder.py -- Delta order-book snapshots for research (2026-12-06). Record only: no orders, no account."""
import csv
import gzip
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from engine import crypto_book_recorder as R

RESULT = {"symbol": "BTCUSD", "last_updated_at": 1796554455971000,
          "buy": [{"size": 4458, "depth": "4458", "price": "44877.5"}, {"size": 5453, "depth": "9911", "price": "44877.0"}],
          "sell": [{"size": 1956, "depth": "1956", "price": "44878.0"}]}


class Resp:
    def __init__(self, status, body):
        self.status_code, self._b = status, body

    def json(self):
        return self._b


class RecorderTest(unittest.TestCase):
    def test_parse_fills_missing_levels_with_blanks(self):
        row = R.parse_book("BTC", RESULT, 123)
        self.assertEqual((row["t_ms"], row["coin"], row["book_ms"]), (123, "BTC", 1796554455971))
        self.assertEqual((row["bidp_1"], row["bidq_1"], row["askp_1"], row["askq_1"]), (44877.5, 4458, 44878.0, 1956))
        self.assertEqual((row["bidp_2"], row["askp_2"], row["bidp_5"]), (44877.0, "", ""))
        self.assertEqual(set(row), set(R.COLUMNS))

    def test_empty_side_or_failure_gives_no_row(self):
        self.assertIsNone(R.parse_book("BTC", {"buy": RESULT["buy"], "sell": []}, 1))
        self.assertIsNone(R.fetch("BTC", 1, get=lambda *a, **k: Resp(429, {})))
        def boom(*a, **k):
            raise OSError("network down")
        self.assertIsNone(R.fetch("BTC", 1, get=boom))

    def test_ticks_land_5s_after_each_candle_close(self):
        self.assertEqual(R.next_tick(1_000_020.0), 1_000_025)        # 1_000_020 = second 00 of a minute (1_000_020 % 60 == 0)
        self.assertEqual(R.next_tick(1_000_025.0), 1_000_055)
        self.assertEqual(R.next_tick(1_000_056.0), 1_000_085)
        self.assertEqual({int(R.next_tick(t)) % 60 for t in range(1_000_000, 1_000_300, 7)}, {5, 35})

    def test_snapshot_appends_one_row_per_coin_and_gzips_finished_days(self):
        def get(url, params, timeout):
            self.assertEqual(params, {"depth": R.LEVELS})
            return Resp(200, {"result": RESULT}) if "BTC" in url else Resp(500, {})
        with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(2) as pool:
            d = Path(d)
            t = 1_796_554_455.0                                       # 2026-12-06 UTC
            self.assertEqual(R.snapshot(t, pool, get=get, book_dir=d), 1)
            R.snapshot(t + 30, pool, get=get, book_dir=d)
            with (d / "2026-12-06.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["coin"] for r in rows], ["BTC", "BTC"])
            R.gzip_old_days("2026-12-07", book_dir=d)
            self.assertFalse((d / "2026-12-06.csv").exists())
            with gzip.open(d / "2026-12-06.csv.gz", "rt") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 2)
            R.gzip_old_days("2026-12-07", book_dir=d)                # nothing left to do, no error

    def test_today_is_never_gzipped(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "2026-12-06.csv"
            p.write_text("x\n")
            R.gzip_old_days("2026-12-06", book_dir=Path(d))
            self.assertTrue(p.exists())

    def test_disk_guard(self):
        with mock.patch.object(R.shutil, "disk_usage", return_value=mock.Mock(free=1.5e9)):
            self.assertFalse(R.disk_ok(Path("/")))
        with mock.patch.object(R.shutil, "disk_usage", return_value=mock.Mock(free=5e9)):
            self.assertTrue(R.disk_ok(Path("/")))


if __name__ == "__main__":
    unittest.main()
