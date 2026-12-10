"""Money in and out of a paper account from the website (2026-12-10, user: "add and remove and topup amount in crypto and equity with
proper ledger"). A top-up raises the money put in and the booked money; a withdrawal lowers both (profit unchanged), at most the free
cash (money not blocked in open trades). Every move takes the engine's account lock (never between an engine's read and write of the
money) and backs up the database first. The crypto engine applies the move at the start of its next run (its money lives in its state
file); the equity engines read the database, so they size from it at their next run."""
from __future__ import annotations

from pathlib import Path

from engine.account_reset import ACCOUNTS, DB_PATH, account_lock

MAX_AMOUNT = 1e9


def _free_cash(account: str) -> float:
    from engine.backtest_api import paper_summary
    return float(paper_summary(account)["account"]["free_cash"])


def move_money(account: str, kind: str, amount, note: str = "", db_path: Path | None = None, free_cash=_free_cash) -> dict:
    from engine import backup_db
    from engine.database import TradingDB
    if account not in ACCOUNTS:
        raise ValueError(f"Unknown paper account: {account}")
    if kind not in ("add", "withdraw"):
        raise ValueError("Choose add or withdraw")
    try:
        amount = round(float(amount), 2)
    except (TypeError, ValueError):
        raise ValueError("The amount must be a number") from None
    if not 0 < amount <= MAX_AMOUNT:
        raise ValueError("The amount must be more than 0")
    note = " ".join(str(note or "").split())[:80]
    db_path = Path(db_path or DB_PATH)
    db = TradingDB(db_path)
    with account_lock(account, lock_dir=db_path.parent):
        if kind == "withdraw":
            free = free_cash(account)
            if amount > free:
                raise ValueError(f"You can take out at most the free cash, Rs{max(free, 0):,.0f} (the rest is in open trades)")
        saved = backup_db.backup_once(db_path, kind=f"pre_money_{account.lower()}")
        if not saved:
            raise ValueError("Could not back up the database, so no money was moved")
        (db.add_money if kind == "add" else db.withdraw_money)(account, amount, note=note)
    a = db.get_account(account)
    return {"account": account, "kind": kind, "amount": amount, "put_in": float(a["initial_capital"]), "booked": float(a["current_capital"]),
            "backup": str(saved)}
