"""Income tax on a website backtest, as per Indian law (core/india_tax.py) -- 2026-12-10, user: "i need everything as per law".

Every sale in the result becomes taxable income of its kind:
  results gap (intraday)        -> speculative business, net profit (all costs incl. STT are deductible)
  earnings drift / momentum     -> capital gains (default): net profit + the STT paid (STT is not deductible), short / long term by the
                                   12-month holding; or, with swing="business" (CBDT Circular 6/2016), non-speculative business, net profit
  dividends on swing holdings    -> income from other sources (slab rate), booked on the sale day
  crypto futures                -> tax="business" speculative business (base case), "nonspec" (optimistic), "strict" s.115BBH 30% of each
                                   winning trade's price gain (no fees, no funding, losses ignored), or "none"
The account curve is then rebuilt after the tax leaves it (advance tax on its due dates, the rest on 31 March), metrics follow it, and
result["tax"] holds one row per financial year. Equity tax="none" leaves the result before tax."""
from __future__ import annotations

from datetime import date, timedelta

from core import india_tax as T

CRYPTO_KIND = {"business": "spec", "nonspec": "nonspec", "strict": "vda"}
STT_DELIVERY = 0.001                              # 0.1% on the buy and on the sale (earnings_drift.delivery_costs)


def _day(d) -> date:
    return date.fromisoformat(str(d)[:10])


def _year_later(d: date) -> date:
    return d.replace(year=d.year + 1) if (d.month, d.day) != (2, 29) else date(d.year + 1, 3, 1)


def incomes(result: dict, market: str, strategies: list[str], tax: str = "business", swing: str = "capital_gains") -> list[T.Income]:
    out = []
    for d, evs in zip(result.get("days") or [], result.get("events") or []):
        for e in evs or []:
            if e.get("t") != "sell" or e.get("pnl") is None:
                continue
            day, pnl = _day(d), float(e["pnl"])
            if e.get("div"):                              # dividends: other sources at slab rate, not part of the gain
                out.append(T.Income(day, "div", float(e["div"]))); pnl -= float(e["div"])
            if market == "crypto":
                kind = CRYPTO_KIND[tax]
                amount = float(e["q"]) * (float(e["px"]) - float(e["entry"])) if kind == "vda" else pnl
                out.append(T.Income(day, kind, amount))
            elif (e.get("strat") or strategies[0]) == "results_gap":
                out.append(T.Income(day, "spec", pnl))
            elif swing == "business":
                out.append(T.Income(day, "nonspec", pnl))
            else:
                bought = day - timedelta(days=int(e.get("days") or 0))
                long_term = day > _year_later(bought)
                stt = STT_DELIVERY * float(e["q"]) * (float(e["entry"]) + float(e["px"]))
                out.append(T.Income(day, "lt" if long_term else "st", pnl + stt))
    return out


def apply(result: dict, market: str, strategies: list[str], p: dict) -> dict:
    """Put the tax into `result` (in place): equity = after tax, equity_pretax = before, metrics.final_pretax / tax_mode, result.tax."""
    tax = p.get("tax") or ("business" if market == "crypto" else "law")
    if tax == "none" or not result.get("days"):
        return result
    swing = p.get("swing") or "capital_gains"
    other = float(p.get("other_income") or 0)
    capital = float(p["capital"])
    days = [_day(d) for d in result["days"]]
    items = incomes(result, market, strategies, tax if market == "crypto" else "business", swing)
    after, rows = T.after_tax(days, [float(v) for v in result["equity"]], capital, items, other)
    m = result.setdefault("metrics", {})
    pre_final = float(result["equity"][-1])
    result["equity_pretax"], result["equity"] = result["equity"], [round(v) for v in after]
    final, peak, dd = result["equity"][-1], result["equity"][0], 0.0
    for v in result["equity"]:
        peak = max(peak, v); dd = min(dd, v / peak - 1) if peak > 0 else dd
    years = max(float(m.get("trading_days") or len(days)) / 250, 1e-9)
    m |= {"final_equity": final, "final_pretax": round(pre_final), "return_pct": round((final / capital - 1) * 100, 2),
          "cagr_pct": round(((final / capital) ** (1 / years) - 1) * 100, 2) if final > 0 else -100.0, "max_drawdown_pct": round(dd * 100, 2)}
    if "closed_profit" in m:
        m["open_profit"] = round(pre_final - capital - m["closed_profit"])
    m["tax_mode"] = tax if market == "crypto" else f"law_{swing}"
    m["tax_paid"] = round(sum(r["trading_tax"] + r["interest_234c"] for r in rows))
    m["other_income"] = other
    result["tax"] = {"mode": m["tax_mode"], "other_income": other, "years": rows}
    return result
