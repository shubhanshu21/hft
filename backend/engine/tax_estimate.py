"""Your income tax so far, as ONE person across both paper accounts (Upstox equity + Delta crypto), as per law (core/india_tax.py)
-- 2026-12-10, user: tax is per person, not per broker. Every closed paper trade becomes income of its kind (engine/backtest_tax rules):
results gap -> speculative; earnings drift / momentum -> capital gains (STT added back) or business; crypto -> TAX_CRYPTO_RULE.
Losses carry between years as the law says. Settings in backend/.env: TAX_OTHER_INCOME (salary etc. per year, default 0),
TAX_CRYPTO_RULE (business | nonspec | strict, default business), TAX_SWING (capital_gains | business). Paid advance tax is not tracked:
the amounts are what should have been paid in all by each date.

    python3 -m engine.tax_estimate [--telegram]     # --telegram: a reminder 1-3 days before each advance-tax date (once per date)"""
from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import date, datetime, timedelta

import engine.config  # noqa: F401  -- loads .env
from core import india_tax as T
from core.atomic_io import read_json, write_json
from core.paths import CACHE_DIR, DB_DIR
from engine.backtest_tax import CRYPTO_KIND, STT_DELIVERY, _year_later

STATE = CACHE_DIR / "tax_reminder.json"
SWING = ("earnings_drift", "momentum_12_1")


SETTINGS_FILE = DB_DIR / "tax_settings.json"          # 2026-12-10: set from the website's Desk; .env is the fallback, never written


def settings(path=None) -> dict:
    base = {"other_income": float(os.environ.get("TAX_OTHER_INCOME") or 0),
            "crypto": os.environ.get("TAX_CRYPTO_RULE") or "business", "swing": os.environ.get("TAX_SWING") or "capital_gains"}
    return base | {k: v for k, v in read_json(path or SETTINGS_FILE).items() if k in base}


def save_settings(body: dict, path=None) -> dict:
    """Check and store the website's tax settings; raises ValueError on a bad value."""
    try:
        other = float(body.get("other_income") or 0)
    except (TypeError, ValueError):
        raise ValueError("other income must be a number") from None
    crypto, swing = str(body.get("crypto") or ""), str(body.get("swing") or "")
    if not 0 <= other <= 1e9:
        raise ValueError("other income must be between 0 and 100 crore")
    if crypto not in CRYPTO_KIND or swing not in ("capital_gains", "business"):
        raise ValueError("unknown crypto or swing rule")
    out = {"other_income": other, "crypto": crypto, "swing": swing}
    write_json(path or SETTINGS_FILE, out)
    return out


def incomes(rows: list[dict], crypto: str = "business", swing: str = "capital_gains") -> list[T.Income]:
    out = []
    for r in rows:
        sold, bought = date.fromisoformat(r["exit_dt"][:10]), date.fromisoformat(r["entry_dt"][:10])
        net = float(r["net_pnl"])
        if r.get("exit_reason") == "dividend":                      # other sources, slab rate (2026-12-12)
            out.append(T.Income(sold, "div", net))
        elif r["account_id"].startswith("CRYPTO"):
            kind = CRYPTO_KIND[crypto]
            amt = float(r["qty"]) * (float(r["exit_price"]) - float(r["entry_price"])) if kind == "vda" else net
            out.append(T.Income(sold, kind, amt))
        elif r.get("strategy") in SWING:
            if swing == "business":
                out.append(T.Income(sold, "nonspec", net))
            else:
                stt = float(r.get("stt") or 0) or STT_DELIVERY * float(r["qty"]) * (float(r["entry_price"]) + float(r["exit_price"]))
                out.append(T.Income(sold, "lt" if sold > _year_later(bought) else "st", net + stt))
        else:                                                         # results gap and anything else intraday
            out.append(T.Income(sold, "spec", net))
    return out


def load_rows(db=DB_DIR / "paper_trading.db") -> list[dict]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT account_id, strategy, qty, entry_price, exit_price, entry_dt, exit_dt, net_pnl, stt, exit_reason FROM trades")]
    finally:
        con.close()


def due_dates(fy: int) -> list[tuple[date, float]]:
    return [(date(fy + (m <= 3), m, d), pct) for (m, d), pct, _safe, _months in T.DUE]


def estimate(rows: list[dict], today: date, s: dict | None = None) -> dict:
    """This financial year so far: income by kind, the year's tax on it (trading part only), and the next advance-tax date."""
    s = s or settings()
    items = incomes(rows, s["crypto"], s["swing"])
    fy_now = T.fy_of(today)
    carry, row = T.Carry(), None
    for fy in sorted({T.fy_of(i.day) for i in items} | {fy_now}):
        if fy > fy_now:
            break
        row, carry = T.year_tax(fy, [i for i in items if T.fy_of(i.day) == fy and i.day <= today], carry, s["other_income"])
    other = T.year_tax(fy_now, [], T.Carry(), s["other_income"])[0]["tax"] if s["other_income"] > 0 else 0.0
    tax = max(0.0, row["tax"] - other)
    nxt = next(((d, p) for d, p in due_dates(fy_now) if d >= today), None)
    return {"fy": T.fy_name(fy_now), "as_of": str(today), "settings": s, "tax_so_far": round(tax),
            "speculative": round(sum(i.amount for i in items if i.kind == "spec" and T.fy_of(i.day) == fy_now and i.day <= today)), "business": round(row["business"]), "short_term": round(row["short_term"]),
            "long_term": round(row["long_term"]), "crypto_vda": round(row["crypto_vda"]), "carried_losses": row["carried_losses"],
            "advance_tax_needed": tax >= T.ADVANCE_MIN,
            "next_due": None if nxt is None else {"date": str(nxt[0]), "pct": nxt[1], "amount": round(nxt[1] * tax)}}


def reminder(est: dict, today: date, sent: dict) -> str | None:
    """A Telegram text 1-3 days before an advance-tax date when advance tax applies and it was not sent yet for that date."""
    nd = est.get("next_due")
    if not nd or not est["advance_tax_needed"] or nd["date"] in sent:
        return None
    if not 1 <= (date.fromisoformat(nd["date"]) - today).days <= 3:
        return None
    from services.utils.telegram import message, rupees
    return message("🧾", f"Advance tax due {datetime.fromisoformat(nd['date']):%d %b}", [
        f"Tax on this year's trading so far ({est['fy']}): <b>{rupees(est['tax_so_far'])}</b>",
        f"By {datetime.fromisoformat(nd['date']):%d %b} you should have paid {nd['pct']:.0%} of it in all: <b>{rupees(nd['amount'])}</b> "
        "(less what you already paid). Late = 1% a month interest.",
        "Pay at incometax.gov.in → e-Pay Tax → Advance Tax (100). Estimate from paper trades; confirm with a CA."])


PAID_NOTE = "Income tax FY"


def pay_plan(rows: list[dict], paid: list[tuple], today: date, s: dict | None = None) -> list[tuple[str, float, str]]:
    """Tax to take out of the paper accounts now (2026-12-12, user: "I need everything realistic"): this year's advance-tax share once its
    date has passed (only when the year's tax is >= Rs10k, s.208), and last year's full tax on the first run after 31 March. Split by
    each account's profit in that year. `paid` = (account, amount, note) withdrawals already made (amount negative).
    shortcut: tax paid that later losses make too much is not given back (a refund only comes after filing)."""
    s = s or settings()
    fy_now, out = T.fy_of(today), []
    for fy, as_of in ((fy_now - 1, date(fy_now, 3, 31)), (fy_now, today)):
        tax = estimate(rows, as_of, s)["tax_so_far"]
        if fy == fy_now:
            pct = max([p for d, p in due_dates(fy) if d <= today], default=0.0) if tax >= T.ADVANCE_MIN else 0.0
        else:
            pct = 1.0
        note = f"{PAID_NOTE}{T.fy_name(fy)}"
        need = pct * tax - sum(-float(a) for _, a, n in paid if str(n or "").startswith(note))
        if need < 1:
            continue
        prof = {}
        for r in rows:
            d = date.fromisoformat(r["exit_dt"][:10])
            if T.fy_of(d) == fy and d <= as_of:
                prof[r["account_id"]] = prof.get(r["account_id"], 0.0) + float(r["net_pnl"])
        prof = {a: v for a, v in prof.items() if v > 0}
        total = sum(prof.values())
        out += [(a, round(need * v / total, 2), f"{note} (advance)" if fy == fy_now else note) for a, v in sorted(prof.items()) if total]
    return out


def load_paid(db=DB_DIR / "paper_trading.db") -> list[tuple]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return list(con.execute("SELECT account_id, amount, note FROM deposits WHERE amount < 0 AND note LIKE ?", (PAID_NOTE + "%",)))
    finally:
        con.close()


def desk(today: date, rows=None, paid=None) -> dict:
    """The Desk's tax card: estimate + tax already paid from each account this year and what is due but not paid yet."""
    rows = load_rows() if rows is None else rows
    paid = load_paid() if paid is None else paid
    note = f"{PAID_NOTE}{T.fy_name(T.fy_of(today))}"
    by = {}
    for a, amt, n in paid:
        if str(n or "").startswith(note):
            by[a] = round(by.get(a, 0.0) - float(amt), 2)
    return estimate(rows, today) | {"paid": by, "paid_total": round(sum(by.values())),
                                    "unpaid_due": round(sum(x for _, x, _ in pay_plan(rows, paid, today)))}


def pay(today: date) -> list[str]:
    """Take the tax out now, at most each account's free cash (the rest is retried on the next nightly run). Returns lines for Telegram."""
    from engine.account_money import _free_cash, move_money
    lines = []
    for acct, amt, note in pay_plan(load_rows(), load_paid(), today):
        take = round(min(amt, max(_free_cash(acct), 0.0)), 2)
        if take >= 1:
            move_money(acct, "withdraw", take, note=note)
        lines.append(f"{acct}: paid Rs{take:,.0f} ({note})" + (f", Rs{amt - take:,.0f} waits for free cash" if amt - take >= 1 else ""))
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true")
    ap.add_argument("--pay", action="store_true", help="take the due tax out of the paper accounts")
    a = ap.parse_args()
    today = date.today()
    est = estimate(load_rows(), today)
    print(est)
    if a.pay:
        lines = pay(today)
        print("\n".join(lines) or "no tax due now")
        if lines and a.telegram:
            from services.utils.telegram import message, send
            send(message("🧾", "Income tax paid from the paper accounts", lines))
    if a.telegram:
        sent = read_json(STATE)
        text = reminder(est, today, sent)
        if text:
            from services.utils.telegram import send
            if send(text):
                sent[est["next_due"]["date"]] = str(today)
                write_json(STATE, sent)


if __name__ == "__main__":
    main()
