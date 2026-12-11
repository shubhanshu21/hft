"""2026-12-11: the Desk shows Telegram status -- the engine monitor's open problems and the last messages sent (services/utils/telegram)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import backtest_api as A
from services.utils import telegram as TG


class TestTelegramLog(unittest.TestCase):
    def test_keeps_last_20_first_lines_without_html(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "telegram_log.json"
            for k in range(25):
                TG.remember(f"<b>SOLD</b> ETH #{k}\nsecond line", k % 2 == 0, path=p)
            items = json.loads(p.read_text())["items"]
            self.assertEqual(len(items), 20)
            self.assertEqual(items[-1]["text"], "SOLD ETH #24")
            self.assertTrue(items[-1]["ok"])

    def test_send_records_the_result(self):
        seen = []
        with mock.patch.object(TG, "ENABLED", True), mock.patch.object(TG, "remember", lambda t, ok: seen.append(ok)), \
                mock.patch.object(TG.requests, "post", return_value=mock.Mock(status_code=500, text="x")):
            self.assertFalse(TG.send("hi"))
        self.assertEqual(seen, [False])


class TestAlerts(unittest.TestCase):
    def test_open_problems_and_newest_messages_first(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "engine_monitor_state.json").write_text(json.dumps({"crypto_stale": "2026-12-11T10:00:00+05:30"}))
            for k in range(10):
                TG.remember(f"msg {k}", True, path=d / "telegram_log.json")
            out = A.alerts(cache=d, db_dir=d)
        self.assertEqual(out["problems"], [{"key": "crypto_stale", "since": "2026-12-11T10:00:00+05:30"}])
        self.assertEqual([x["text"] for x in out["recent"]], [f"msg {k}" for k in range(9, 1, -1)])

    def test_nothing_saved_yet(self):
        with tempfile.TemporaryDirectory() as d:
            out = A.alerts(cache=Path(d), db_dir=Path(d))
        self.assertEqual((out["problems"], out["recent"]), ([], []))


if __name__ == "__main__":
    unittest.main()
