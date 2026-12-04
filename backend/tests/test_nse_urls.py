"""services/utils/nse_urls (2026-12-04, user: "remove .com only use .in", "the url should be configurable in env"): NSE moved from
nseindia.com to nseindia.in; the two hosts live in backend/.env (NSE_WWW_URL, NSE_ARCHIVES_URL) so the next move needs no code change."""
import os
import unittest
from pathlib import Path
from unittest import mock

from services.utils import nse_urls as U

BACKEND = Path(__file__).resolve().parents[1]


class TestNseUrls(unittest.TestCase):
    def test_defaults_are_the_new_in_hosts(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NSE_WWW_URL", None); os.environ.pop("NSE_ARCHIVES_URL", None)
            self.assertEqual(U.www("/api/fiidiiTradeReact"), "https://www.nseindia.in/api/fiidiiTradeReact")
            self.assertEqual(U.archives("/content/equities/bulk.csv"), "https://nsearchives.nseindia.in/content/equities/bulk.csv")

    def test_env_wins_and_a_trailing_slash_is_fine(self):
        with mock.patch.dict(os.environ, {"NSE_WWW_URL": "https://example.test/", "NSE_ARCHIVES_URL": "https://arch.example.test"}):
            self.assertEqual(U.www("/api/x"), "https://example.test/api/x")
            self.assertEqual(U.archives("/a.csv"), "https://arch.example.test/a.csv")

    def test_no_code_uses_the_old_com_hosts(self):
        old = [f"{p.relative_to(BACKEND)}:{i}" for d in ("engine", "markets", "services", "core")
               for p in (BACKEND / d).rglob("*.py") for i, line in enumerate(p.read_text().splitlines(), 1) if "nseindia.com" in line]
        self.assertEqual(old, [])


if __name__ == "__main__":
    unittest.main()
