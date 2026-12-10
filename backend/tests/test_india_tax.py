"""core/india_tax.py: worked examples of the law (new regime, resident individual)."""
import unittest
from datetime import date, timedelta

from core import india_tax as T
from core.india_tax import Carry, Income


def year(fy, items, other=0.0, carry=None):
    return T.year_tax(fy, items, carry or Carry(), other)


class Slabs(unittest.TestCase):
    def test_fy2025_slabs(self):
        self.assertEqual(T.slab_tax(1_200_000, 2025), 60_000)
        self.assertEqual(T.slab_tax(2_000_000, 2025), 200_000)
        self.assertEqual(T.slab_tax(700_000, 2024), 20_000)
        self.assertEqual(T.slab_tax(500_000, 2022), 12_500)

    def test_rebate_wipes_tax_up_to_12_lakh(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "spec", 1_200_000)])
        self.assertEqual(r["tax"], 0)

    def test_marginal_relief_just_above_12_lakh(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "spec", 1_250_000)])
        self.assertAlmostEqual(r["tax"], 50_000 * 1.04)                  # tax capped at the 50k above the limit, + cess

    def test_no_relief_far_above(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "spec", 1_300_000)])
        self.assertAlmostEqual(r["tax"], 75_000 * 1.04)


class CapitalGains(unittest.TestCase):
    def test_stcg_uses_unused_basic_exemption_and_gets_no_rebate(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "st", 500_000)])
        self.assertAlmostEqual(r["tax"], 100_000 * .20 * 1.04)

    def test_stcg_rate_by_sale_date(self):
        other = 2_000_000                                                # exemption already used by salary
        old, _ = year(2024, [Income(date(2024, 7, 22), "st", 100_000)], other)
        new, _ = year(2024, [Income(date(2024, 7, 23), "st", 100_000)], other)
        self.assertAlmostEqual(old["cg_tax"], 15_000)
        self.assertAlmostEqual(new["cg_tax"], 20_000)

    def test_ltcg_allowance(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "lt", 200_000)], 1_000_000)
        self.assertAlmostEqual(r["cg_tax"], 75_000 * .125)
        old, _ = year(2023, [Income(date(2023, 6, 1), "lt", 200_000)], 1_000_000)
        self.assertAlmostEqual(old["cg_tax"], 100_000 * .10)

    def test_st_loss_offsets_lt_gain_but_not_the_other_way(self):
        r, c = year(2025, [Income(date(2025, 6, 1), "st", -50_000), Income(date(2025, 7, 1), "lt", 300_000)], 2_000_000)
        self.assertAlmostEqual(r["long_term"], 300_000 - 50_000)
        self.assertAlmostEqual(r["cg_tax"], (250_000 - 125_000) * .125)
        r, c = year(2025, [Income(date(2025, 6, 1), "lt", -50_000), Income(date(2025, 7, 1), "st", 100_000)], 2_000_000)
        self.assertAlmostEqual(r["short_term"], 100_000)
        self.assertEqual(c.total()["lt"], 50_000)

    def test_capital_loss_never_reduces_speculative_income(self):
        r, c = year(2025, [Income(date(2025, 6, 1), "st", -100_000), Income(date(2025, 7, 1), "spec", 2_000_000)])
        self.assertAlmostEqual(r["speculative"], 2_000_000)
        self.assertEqual(c.total()["st"], 100_000)


class Losses(unittest.TestCase):
    def test_speculative_loss_lasts_four_years(self):
        _, c = year(2022, [Income(date(2022, 6, 1), "spec", -100_000)])
        r, _ = year(2026, [Income(date(2026, 6, 1), "spec", 2_000_000)], carry=c)
        self.assertAlmostEqual(r["speculative"], 1_900_000)
        r, _ = year(2027, [Income(date(2027, 6, 1), "spec", 2_000_000)], carry=c)
        self.assertAlmostEqual(r["speculative"], 2_000_000)

    def test_speculative_loss_never_reduces_gains(self):
        r, c = year(2025, [Income(date(2025, 6, 1), "spec", -100_000), Income(date(2025, 7, 1), "st", 600_000)])
        self.assertAlmostEqual(r["short_term"], 600_000)                 # the loss does not touch it
        self.assertAlmostEqual(r["cg_tax"], 200_000 * .20)                # 600k - 4L basic exemption only
        self.assertEqual(c.total()["spec"], 100_000)

    def test_business_loss_reduces_speculative_then_gains(self):
        r, c = year(2025, [Income(date(2025, 6, 1), "nonspec", -300_000), Income(date(2025, 6, 2), "spec", 100_000),
                           Income(date(2025, 7, 1), "st", 1_000_000)], 2_000_000)
        self.assertAlmostEqual(r["speculative"], 0)
        self.assertAlmostEqual(r["short_term"], 800_000)
        self.assertEqual(c.total()["nonspec"], 0)

    def test_crypto_strict_ignores_losses_and_exemption(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "vda", 100_000), Income(date(2025, 6, 2), "vda", -90_000)])
        self.assertAlmostEqual(r["tax"], 30_000 * 1.04)


class Surcharge(unittest.TestCase):
    def test_ten_percent_above_50_lakh(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "spec", 6_000_000)])
        self.assertAlmostEqual(r["surcharge"], 138_000)

    def test_marginal_relief_just_above_50_lakh(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "spec", 5_050_000)])
        self.assertAlmostEqual(r["surcharge"], 1_080_000 + 50_000 - 1_095_000)

    def test_capital_gains_surcharge_capped_at_15(self):
        r, _ = year(2025, [Income(date(2025, 6, 1), "st", 30_000_000)], 400_000)
        self.assertAlmostEqual(r["surcharge"], .15 * r["cg_tax"])


def days(a, b):
    out, d = [], a
    while d <= b:
        out.append(d); d += timedelta(days=1)
    return out


class AfterTax(unittest.TestCase):
    def test_early_profit_paid_in_advance_no_interest(self):
        ds = days(date(2025, 4, 1), date(2026, 3, 31))
        eq = [1_000_000 if d < date(2025, 5, 1) else 3_000_000 for d in ds]
        out, rows = T.after_tax(ds, eq, 1_000_000, [Income(date(2025, 5, 1), "spec", 2_000_000)])
        self.assertAlmostEqual(out[-1], 3_000_000 - 208_000)
        self.assertEqual(rows[0]["interest_234c"], 0)
        self.assertEqual(rows[0]["paid_in_advance"], 208_000)

    def test_late_profit_pays_234c_interest(self):
        ds = days(date(2025, 4, 1), date(2026, 3, 31))
        eq = [1_000_000 if d < date(2026, 2, 1) else 3_000_000 for d in ds]
        out, rows = T.after_tax(ds, eq, 1_000_000, [Income(date(2026, 2, 1), "spec", 2_000_000)])
        interest = 208_000 * (.15 * .03 + .45 * .03 + .75 * .03)
        self.assertAlmostEqual(rows[0]["interest_234c"], round(interest))
        self.assertAlmostEqual(out[-1], 3_000_000 - 208_000 - interest)

    def test_tax_shrinks_later_trades(self):
        ds = days(date(2025, 4, 1), date(2026, 6, 30))
        eq = [1_000_000 if d < date(2025, 5, 1) else 3_000_000 if d < date(2026, 5, 1) else 6_000_000 for d in ds]
        out, rows = T.after_tax(ds, eq, 1_000_000, [Income(date(2025, 5, 1), "spec", 2_000_000),
                                                    Income(date(2026, 5, 1), "spec", 3_000_000)])
        kept = (3_000_000 - 208_000) / 3_000_000
        self.assertAlmostEqual(rows[1]["speculative"], 3_000_000 * kept, delta=1)
        self.assertEqual(len(rows), 2)

    def test_other_income_raises_the_slab_but_its_own_tax_is_not_charged(self):
        ds = days(date(2025, 4, 1), date(2026, 3, 31))
        eq = [1_000_000 if d < date(2025, 5, 1) else 1_100_000 for d in ds]
        out, _ = T.after_tax(ds, eq, 1_000_000, [Income(date(2025, 5, 1), "spec", 100_000)], other_income=3_000_000)
        self.assertAlmostEqual(out[-1], 1_100_000 - 100_000 * .30 * 1.04)
        out, _ = T.after_tax(ds, eq, 1_000_000, [Income(date(2025, 5, 1), "spec", 100_000)])
        self.assertAlmostEqual(out[-1], 1_100_000)                       # alone it is under the Rs12L rebate


if __name__ == "__main__":
    unittest.main()
