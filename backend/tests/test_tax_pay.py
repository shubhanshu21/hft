"""Paper accounts pay their income tax out of the account on the advance-tax dates (2026-12-12, user: "I need everything realistic")."""
import unittest
from datetime import date

from engine import tax_estimate as TE

S = {"other_income": 0.0, "crypto": "business", "swing": "capital_gains"}


def row(acct, day, pnl, strat="dip_reversal"):
    return {"account_id": acct, "strategy": strat, "qty": 1, "entry_price": 100, "exit_price": 100 + pnl,
            "entry_dt": day, "exit_dt": day, "net_pnl": pnl, "stt": 0}


ROWS = [row("CRYPTO_DIP_REVERSAL", "2026-05-01", 30_00_000), row("RESULTS_GAP", "2026-05-02", 10_00_000, "results_gap")]


class PayPlan(unittest.TestCase):
    def test_nothing_before_the_first_due_date(self):
        self.assertEqual(TE.pay_plan(ROWS, [], date(2026, 6, 14), S), [])

    def test_pays_the_due_share_split_by_each_accounts_profit(self):
        tax = TE.estimate(ROWS, date(2026, 6, 15), S)["tax_so_far"]
        plan = dict((a, amt) for a, amt, _ in TE.pay_plan(ROWS, [], date(2026, 6, 15), S))
        self.assertAlmostEqual(sum(plan.values()), 0.15 * tax, delta=2)
        self.assertAlmostEqual(plan["CRYPTO_DIP_REVERSAL"], 3 * plan["RESULTS_GAP"], delta=2)

    def test_what_was_already_paid_is_not_paid_again(self):
        plan = TE.pay_plan(ROWS, [], date(2026, 9, 15), S)
        paid = [(a, -amt, note) for a, amt, note in plan]
        self.assertEqual(TE.pay_plan(ROWS, paid, date(2026, 9, 20), S), [])
        self.assertTrue(all(n.startswith("Income tax FY2026-27") for _, _, n in plan))

    def test_small_tax_waits_for_the_year_end(self):
        small = [row("CRYPTO_DIP_REVERSAL", "2026-05-01", 12_05_000)]     # under Rs10k tax: no advance tax
        self.assertLess(TE.estimate(small, date(2026, 12, 15), S)["tax_so_far"], 10_000)
        self.assertGreater(TE.estimate(small, date(2026, 12, 15), S)["tax_so_far"], 0)
        self.assertEqual(TE.pay_plan(small, [], date(2026, 12, 15), S), [])
        self.assertEqual(len(TE.pay_plan(small, [], date(2027, 4, 1), S)), 1)

    def test_last_year_is_settled_in_full_after_31_march(self):
        tax = TE.estimate(ROWS, date(2027, 3, 31), S)["tax_so_far"]
        plan = TE.pay_plan(ROWS, [], date(2027, 4, 1), S)
        self.assertAlmostEqual(sum(a for _, a, _ in plan), tax, delta=2)
        self.assertTrue(all("FY2026-27" in n for _, _, n in plan))

    def test_a_loss_year_pays_nothing(self):
        self.assertEqual(TE.pay_plan([row("CRYPTO_DIP_REVERSAL", "2026-05-01", -50_000)], [], date(2027, 1, 1), S), [])


class Desk(unittest.TestCase):
    def test_shows_paid_per_account_and_what_is_still_due(self):
        from unittest import mock
        with mock.patch.object(TE, "settings", return_value=S):
            d = TE.desk(date(2026, 6, 20), ROWS, [("RESULTS_GAP", -1000.0, "Income tax FY2026-27 (advance)"),
                                                  ("RESULTS_GAP", -500.0, "my own withdrawal")])
            due = sum(a for _, a, _ in TE.pay_plan(ROWS, [], date(2026, 6, 20), S))
        self.assertEqual(d["paid"], {"RESULTS_GAP": 1000.0})
        self.assertEqual(d["paid_total"], 1000)
        self.assertAlmostEqual(d["unpaid_due"], due - 1000, delta=2)


if __name__ == "__main__":
    unittest.main()
