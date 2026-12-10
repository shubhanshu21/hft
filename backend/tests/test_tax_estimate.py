"""engine/tax_estimate.py: one person's tax across both paper accounts, and the advance-tax reminder."""
import unittest
from datetime import date

from engine import tax_estimate as TE

S = {"other_income": 0.0, "crypto": "business", "swing": "capital_gains"}


def trade(acc, strat, net, sold="2026-06-10", bought=None, qty=10, entry=100.0, exit_=110.0, stt=0.0):
    return {"account_id": acc, "strategy": strat, "qty": qty, "entry_price": entry, "exit_price": exit_, "net_pnl": net, "stt": stt,
            "entry_dt": (bought or sold) + "T09:30:00+05:30", "exit_dt": sold + "T15:20:00+05:30"}


class Estimate(unittest.TestCase):
    def test_crypto_loss_nets_against_intraday_profit(self):
        rows = [trade("RESULTS_GAP", "results_gap", 1_500_000), trade("CRYPTO_DIP_REVERSAL", "dip_reversal", -600_000)]
        e = TE.estimate(rows, date(2026, 12, 1), S)
        self.assertEqual(e["speculative"], 900_000)
        self.assertEqual(e["tax_so_far"], 0)                       # 9L is under the Rs12L rebate

    def test_both_accounts_share_one_slab(self):
        alone = TE.estimate([trade("RESULTS_GAP", "results_gap", 800_000)], date(2026, 12, 1), S)["tax_so_far"]
        both = TE.estimate([trade("RESULTS_GAP", "results_gap", 800_000), trade("CRYPTO_DIP_REVERSAL", "dip_reversal", 800_000)],
                           date(2026, 12, 1), S)["tax_so_far"]
        self.assertEqual(alone, 0)
        self.assertGreater(both, 0)                                  # 16L together loses the rebate

    def test_swing_gain_adds_back_stt_and_stays_apart(self):
        rows = [trade("RESULTS_GAP", "earnings_drift", 1000, bought="2026-04-10", stt=50), trade("RESULTS_GAP", "results_gap", -5000)]
        e = TE.estimate(rows, date(2026, 12, 1), S)
        self.assertEqual(e["short_term"], 1050)
        self.assertEqual(e["carried_losses"]["spec"], 5000)
        self.assertEqual(e["speculative"], -5000)                  # the year's real net, not the taxable 0

    def test_strict_crypto_rule_taxes_price_gain(self):
        rows = [trade("CRYPTO_DIP_REVERSAL", "dip_reversal", 50, qty=1000, entry=100, exit_=200)]
        e = TE.estimate(rows, date(2026, 12, 1), S | {"crypto": "strict"})
        self.assertEqual(e["crypto_vda"], 100_000)
        self.assertEqual(e["tax_so_far"], 31_200)

    def test_future_trades_and_years_ignored(self):
        rows = [trade("RESULTS_GAP", "results_gap", 9_000_000, sold="2027-05-01")]
        self.assertEqual(TE.estimate(rows, date(2026, 12, 1), S)["tax_so_far"], 0)


class Reminder(unittest.TestCase):
    est = {"fy": "2026-27", "tax_so_far": 100_000, "advance_tax_needed": True, "next_due": {"date": "2026-12-15", "pct": 0.75, "amount": 75_000}}

    def test_sent_1_to_3_days_before_once(self):
        self.assertIsNone(TE.reminder(self.est, date(2026, 12, 10), {}))
        self.assertIn("75,000", TE.reminder(self.est, date(2026, 12, 13), {}))
        self.assertIsNone(TE.reminder(self.est, date(2026, 12, 13), {"2026-12-15": "2026-12-12"}))

    def test_no_reminder_below_advance_tax_limit(self):
        self.assertIsNone(TE.reminder(self.est | {"advance_tax_needed": False}, date(2026, 12, 13), {}))


if __name__ == "__main__":
    unittest.main()


class TestWebsiteSettings(unittest.TestCase):
    """2026-12-10: tax settings saved from the Desk override .env; bad values are refused and nothing is written."""
    def test_saved_settings_win_over_env_and_bad_ones_are_refused(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"TAX_OTHER_INCOME": "500000", "TAX_CRYPTO_RULE": "", "TAX_SWING": ""}):
            p = Path(d) / "tax_settings.json"
            self.assertEqual(TE.settings(p), {"other_income": 500_000.0, "crypto": "business", "swing": "capital_gains"})
            TE.save_settings({"other_income": "1200000", "crypto": "strict", "swing": "business"}, p)
            self.assertEqual(TE.settings(p), {"other_income": 1_200_000.0, "crypto": "strict", "swing": "business"})
            for bad in ({"other_income": -1, "crypto": "business", "swing": "business"}, {"crypto": "magic", "swing": "business"},
                        {"other_income": "abc", "crypto": "business", "swing": "business"}):
                with self.assertRaises(ValueError):
                    TE.save_settings(bad, p)
            self.assertEqual(TE.settings(p)["crypto"], "strict")
