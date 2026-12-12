"""Indian income tax for a resident individual on trading income, year by year, as the law stands (2026-12-10, user: "i need
everything as per law"; research: var/reports/India trading income tax rules.md).

New tax regime (the default since FY 2023-24; FY 2022-23 uses its new-regime slabs too). A financial year (FY) runs April-March and is
named by the year it starts in: FY 2025 = 1 Apr 2025 - 31 Mar 2026.

Kinds of income (`Income.kind`):
  "spec"    speculative business: intraday equity (s.43(5) / new Act s.66(31)); crypto futures in the base case. Slab rate. Every cost
            incl. STT is already off. Loss: only against speculative profit, carried 4 years.
  "nonspec" non-speculative business: delivery shares under the CBDT Circular 6/2016 business choice; crypto in the optimistic case.
            Slab rate. Loss: against any head but salary the same year (other_income counts as salary), carried 8 years against business.
  "st"      short-term capital gain on listed shares held <= 12 months (s.111A / s.196): 15% for sales before 23 Jul 2024, 20% after.
            STT is NOT a cost here -- the caller adds it back. Loss: against ST or LT gains, carried 8 years.
  "lt"      long-term (> 12 months, s.112A / s.198): 10% above Rs1L before 23 Jul 2024, 12.5% above Rs1.25L after (Rs1.25L for all of
            FY 2024). Loss: only against LT gains, carried 8 years.
  "div"     dividends (income from other sources, 2026-12-12): slab rate, no deduction, no loss against it here.
  "vda"     crypto under the strict s.115BBH reading: 30% of each winning trade's price gain, nothing deductible, losses ignored.
Cess 4% on tax + surcharge; surcharge 10% / 15% / 25% above Rs50L / 1Cr / 2Cr of total income (FY 2022 new regime also 37% above 5Cr),
at most 15% on the capital-gains tax, with marginal relief. s.87A rebate: FY 2022 income <= 5L (Rs12.5k), FY 2023-24 <= 7L (Rs25k),
FY 2025+ <= 12L (Rs60k), with marginal relief from FY 2023; from FY 2025 it does not cover the special-rate (111A/112A/115BBH) tax.
Unused basic exemption reduces ST then LT gains (resident). Advance tax: 15/45/75/100% of the year's tax so far by 15 Jun / Sep / Dec /
Mar, the rest on 31 March; s.234C interest (1% a month, capital gains excluded) when an instalment fell short of the final tax.

Assumptions, said out loud: losses are carried only if the return is filed on time (assumed yes); an over-paid year is refunded on
31 March (really months later); FY 2023-24 rebate covers the 111A tax (ITAT view) but never the 115BBH tax; a CA should confirm."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

INF = float("inf")
CESS = 0.04
SLABS = {2022: [(250_000, 0), (500_000, .05), (750_000, .10), (1_000_000, .15), (1_250_000, .20), (1_500_000, .25), (INF, .30)],
         2023: [(300_000, 0), (600_000, .05), (900_000, .10), (1_200_000, .15), (1_500_000, .20), (INF, .30)],
         2024: [(300_000, 0), (700_000, .05), (1_000_000, .10), (1_200_000, .15), (1_500_000, .20), (INF, .30)],
         2025: [(400_000, 0), (800_000, .05), (1_200_000, .10), (1_600_000, .15), (2_000_000, .20), (2_400_000, .25), (INF, .30)]}
REBATE = {2022: (500_000, 12_500, False), 2023: (700_000, 25_000, True), 2024: (700_000, 25_000, True), 2025: (1_200_000, 60_000, True)}
SURCHARGE = [(5_000_000, .10), (10_000_000, .15), (20_000_000, .25), (50_000_000, .37)]
CG_SURCHARGE_CAP = .15
RATE_CHANGE = date(2024, 7, 23)                     # Finance (No. 2) Act 2024: STCG 15 -> 20%, LTCG 10 -> 12.5%
DUE = [((6, 15), .15, .12, 3), ((9, 15), .45, .36, 3), ((12, 15), .75, .75, 3), ((3, 15), 1.0, 1.0, 1)]   # date, due, safe, months
CARRY_YEARS = {"spec": 4, "nonspec": 8, "st": 8, "lt": 8}
ADVANCE_MIN = 10_000                                # s.208: no advance tax (so no 234C) below this


def fy_of(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def fy_name(fy: int) -> str:
    return f"{fy}-{(fy + 1) % 100:02d}"


def _law(fy: int, table: dict):
    return table[max(k for k in table if k <= fy)] if fy >= min(table) else table[min(table)]


def slab_tax(income: float, fy: int) -> float:
    tax, lo = 0.0, 0.0
    for hi, rate in _law(fy, SLABS):
        if income > lo:
            tax += (min(income, hi) - lo) * rate
        lo = hi
    return tax


def st_rate(sold: date) -> float:
    return .15 if sold < RATE_CHANGE else .20


def lt_rate(sold: date) -> float:
    return .10 if sold < RATE_CHANGE else .125


def lt_exempt(fy: int) -> float:
    return 100_000 if fy < 2024 else 125_000


@dataclass
class Income:
    day: date
    kind: str            # spec | nonspec | st | lt | vda | div
    amount: float


@dataclass
class Carry:
    """Losses carried into later years: kind -> [[fy the loss was made, rupees left], ...] (oldest first)."""
    left: dict = field(default_factory=lambda: {k: [] for k in CARRY_YEARS})

    def copy(self) -> "Carry":
        return Carry({k: [list(x) for x in v] for k, v in self.left.items()})

    def use(self, kind: str, upto: float) -> float:
        used = 0.0
        for x in self.left[kind]:
            take = min(x[1], upto - used); x[1] -= take; used += take
        self.left[kind] = [x for x in self.left[kind] if x[1] > 0.005]
        return used

    def add(self, kind: str, fy: int, loss: float) -> None:
        if loss > 0.005:
            self.left[kind].append([fy, loss])

    def expire(self, fy: int) -> None:
        """Before year `fy`: drop losses that may no longer be used in it."""
        for k, n in CARRY_YEARS.items():
            self.left[k] = [x for x in self.left[k] if fy - x[0] <= n]

    def total(self) -> dict:
        return {k: round(sum(x[1] for x in v)) for k, v in self.left.items()}


def _take(buckets: dict, amount: float) -> float:
    """Reduce gain buckets {rate: rupees}, highest rate first (the taxpayer's best order); returns what was used."""
    used = 0.0
    for r in sorted(buckets, reverse=True):
        take = min(buckets[r], amount - used); buckets[r] -= take; used += take
    return used


def _before_cess(normal: float, st: dict, lt: dict, vda: float, fy: int, total: float) -> tuple[float, float, float]:
    """(tax before rebate on slab+VDA part, tax on the 111A/112A part, surcharge rate) -- no rebate, no relief."""
    sc = 0.0
    for lim, r in SURCHARGE:
        if total > lim and (r < .37 or fy < 2023):
            sc = r
    return slab_tax(normal, fy) + .30 * vda, sum(r * v for r, v in st.items()) + sum(r * v for r, v in lt.items()), sc


def _tax(normal: float, st: dict, lt: dict, vda: float, lt_gross: float, fy: int) -> dict:
    total = normal + sum(st.values()) + lt_gross + vda
    a, cg, sc = _before_cess(normal, st, lt, vda, fy, total)
    limit, most, relief = _law(fy, REBATE)
    eligible = a - .30 * vda + (cg if fy < 2025 else 0.0)        # FY 2025+: no rebate on special-rate tax; never on 115BBH
    rebate = 0.0
    if total <= limit:
        rebate = min(eligible, most)
    elif relief:                                                  # marginal relief: the tax may not exceed the income above the limit
        rebate = max(0.0, min(eligible, eligible - (total - limit)))
    base = a + cg - rebate
    surcharge = sc * a + min(sc, CG_SURCHARGE_CAP) * cg           # no rebate this high up
    crossed = [lim for lim, r in SURCHARGE if total > lim and (r < .37 or fy < 2023)]
    if crossed:                                                   # marginal relief at the surcharge step just crossed
            lim = crossed[-1]; cut = total - lim
            n2 = max(0.0, normal - cut); left = cut - (normal - n2)
            st2 = dict(st); lt2 = dict(lt); left -= _take(st2, left); left -= _take(lt2, left)
            a2, cg2, sc2 = _before_cess(n2, st2, lt2, vda, fy, lim)
            at_lim = a2 + cg2 + sc2 * a2 + min(sc2, CG_SURCHARGE_CAP) * cg2
            surcharge = max(0.0, min(surcharge, at_lim + (total - lim) - base))
    cess = CESS * (base + surcharge)
    return {"total_income": total, "slab_tax": a - .30 * vda, "cg_tax": cg, "vda_tax": .30 * vda, "rebate": rebate,
            "surcharge": surcharge, "cess": cess, "tax": base + surcharge + cess}


def year_tax(fy: int, items: list[Income], carry: Carry, other_income: float = 0.0) -> tuple[dict, Carry]:
    """Tax for one FY on `items` (its trades) + `other_income` (salary etc., already net of its own deductions). `carry` = losses from
    earlier years (not changed); returns (the year's numbers, the losses carried out)."""
    c = carry.copy(); c.expire(fy)
    spec = sum(i.amount for i in items if i.kind == "spec")
    nonspec = sum(i.amount for i in items if i.kind == "nonspec")
    vda = sum(max(0.0, i.amount) for i in items if i.kind == "vda")
    div = sum(max(0.0, i.amount) for i in items if i.kind == "div")
    st: dict = {}; lt: dict = {}
    for i in items:
        if i.kind == "st":
            st[st_rate(i.day)] = st.get(st_rate(i.day), 0.0) + i.amount
        elif i.kind == "lt":
            lt[lt_rate(i.day)] = lt.get(lt_rate(i.day), 0.0) + i.amount
    st_loss = -sum(v for v in st.values() if v < 0); st = {r: v for r, v in st.items() if v > 0}
    lt_loss = -sum(v for v in lt.values() if v < 0); lt = {r: v for r, v in lt.items() if v > 0}
    # this year's set-offs (s.70 / s.71): ST loss -> ST then LT gains; LT loss -> LT gains; business loss -> speculative, then gains
    st_loss -= _take(st, st_loss); st_loss -= _take(lt, st_loss)
    lt_loss -= _take(lt, lt_loss)
    if nonspec < 0:
        use = min(-nonspec, max(spec, 0.0)); spec -= use; nonspec += use
        if nonspec < 0:
            left = -nonspec; left -= _take(st, left); left -= _take(lt, left); nonspec = -left
    if spec < 0:
        c.add("spec", fy, -spec); spec = 0.0
    if nonspec < 0:
        c.add("nonspec", fy, -nonspec); nonspec = 0.0
    # losses brought forward (s.72 / s.73 / s.74), oldest first
    spec -= c.use("spec", spec)
    nonspec -= c.use("nonspec", nonspec)
    spec -= c.use("nonspec", spec)
    left = sum(st.values()); _take(st, c.use("st", left))
    left = sum(lt.values()); _take(lt, c.use("st", left))
    left = sum(lt.values()); _take(lt, c.use("lt", left))
    c.add("st", fy, st_loss); c.add("lt", fy, lt_loss)
    lt_gross = sum(lt.values()); st_gross = sum(st.values())
    _take(lt, lt_exempt(fy))                                      # s.112A allowance (Rs1.25L for all of FY 2024)
    normal = max(other_income, 0.0) + spec + nonspec + div
    short = max(0.0, _law(fy, SLABS)[0][0] - normal)              # unused basic exemption -> ST then LT gains (resident)
    short -= _take(st, short); _take(lt, short)
    out = _tax(normal, st, lt, vda, lt_gross, fy)
    other = _tax(max(other_income, 0.0), {}, {}, 0.0, 0.0, fy)["tax"] if other_income > 0 else 0.0
    out |= {"fy": fy_name(fy), "speculative": spec, "business": nonspec, "short_term": st_gross, "long_term": lt_gross,
            "crypto_vda": vda, "dividends": div, "other_income": other_income, "trading_tax": out["tax"] - other, "carried_losses": c.total()}
    return out, c


def _cg_free(items: list[Income]) -> list[Income]:
    return [i for i in items if i.kind not in ("st", "lt")]


def after_tax(days: list[date], equity: list[float], capital: float, items: list[Income], other_income: float = 0.0,
              ) -> tuple[list[float], list[dict]]:
    """The account after paying its income tax. `equity` = the pre-tax value each day (one per `days`), `items` = income from that
    pre-tax run. Positions are sized from the account, so after tax every trade is scaled by (after-tax / pre-tax) value of the day
    before. Advance tax leaves the account on its four due dates, the rest on 31 March (or the run's last day). Only the trading part of
    the tax is paid from the account (the tax on `other_income` alone is the person's anyway). Returns (values, one row per FY)."""
    by_day: dict = {}
    for i in items:
        by_day.setdefault(i.day, []).append(i)
    A, prev_pre, carry, rows = float(capital), float(capital), Carry(), []
    out, ytd, paid, fy, inst = [], [], 0.0, None, []
    other_tax = lambda y: _tax(max(other_income, 0.0), {}, {}, 0.0, 0.0, y)["tax"] if other_income > 0 else 0.0

    def owed(y, its):
        return year_tax(y, its, carry, other_income)[0]["tax"] - other_tax(y)

    def close(y, last_day):
        nonlocal A, carry, paid
        row, carry_new = year_tax(y, ytd, carry, other_income)
        final = row["tax"] - other_tax(y)
        interest = 0.0
        if final >= ADVANCE_MIN:                                       # s.234C; capital gains left out (they get their own relief)
            base = owed(y, _cg_free(ytd))
            for (_, due, safe, months), p in zip(DUE, inst):           # p = non-capital-gains tax paid by that date
                if base > 0 and p < safe * base:
                    interest += .01 * months * max(0.0, due * base - p)
        A -= final - paid + interest
        row |= {"paid_in_advance": round(paid), "interest_234c": round(interest), "trading_tax": final, "last_day": str(last_day)}
        rows.append({k: (round(v) if isinstance(v, float) else v) for k, v in row.items()})
        carry = carry_new

    for k, d in enumerate(days):
        y = fy_of(d)
        if fy is not None and y != fy:
            close(fy, days[k - 1]); ytd, paid, inst = [], 0.0, []
        fy = y
        scale = A / prev_pre if prev_pre else 1.0
        A += (float(equity[k]) - prev_pre) * scale
        ytd += [Income(i.day, i.kind, i.amount * scale) for i in by_day.get(d, [])]
        prev_pre = float(equity[k])
        dues = [date(y + (m <= 3), m, dd) for (m, dd), *_ in DUE]
        while len(inst) < 4 and d >= dues[len(inst)]:                  # an advance-tax date reached (paid on the first day on/after it)
            pay = max(0.0, owed(y, ytd) - paid)
            A -= pay; paid += pay; inst.append(min(paid, max(0.0, owed(y, _cg_free(ytd)))))
        out.append(A)
    if fy is not None:
        close(fy, days[-1]); out[-1] = A
    return out, rows
