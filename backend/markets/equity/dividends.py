"""Cash dividends of NSE stocks since 2022 (NSE corporate actions) -> var/archive/nse/dividends.csv.gz (sym, ex_date, amount per share).

2026-12-12 (user: "fix all issues minor also"): the swing backtests used price only, so a holding over an ex-date lost the price drop and
never got the cash (~1-2% a year for momentum). Now the one-pot replay and the live account pay qty x dividend for every ex-date
between the buy day (exclusive: bought at the open of the ex-date = no dividend) and the sale day (inclusive: held the evening before).

    python3 -m markets.equity.dividends            # downloads month by month since 2022, then tops up the last 2 months
"""
from __future__ import annotations

import re
import time
from datetime import date, timedelta

import pandas as pd

from core.paths import ARCHIVE_ROOT
from services.utils import nse_urls

FILE = ARCHIVE_ROOT / "nse" / "dividends.csv.gz"
AMOUNT = re.compile(r"dividend\s*-\s*r[se]\.?\s*([\d.]+)", re.I)


def amount(subject: str) -> float:
    """'Interim Dividend - Rs 5 Per Share And Special Dividend - Re 0.50 Per Share' -> 5.5; no cash dividend -> 0."""
    return round(sum(float(x.rstrip(".")) for x in AMOUNT.findall(subject or "") if x.rstrip(".")), 4)


def parse(rows: list[dict]) -> pd.DataFrame:
    out = [{"sym": r.get("symbol"), "ex_date": str(pd.to_datetime(r.get("exDate"), format="%d-%b-%Y").date()), "amount": a}
           for r in rows if r.get("series") == "EQ" and (a := amount(r.get("subject", ""))) > 0 and r.get("exDate") not in (None, "", "-")]
    return pd.DataFrame(out, columns=["sym", "ex_date", "amount"])


def download(start: date = date(2022, 1, 1), get=None, pause: float = 1.0) -> int:
    from engine.research_data import nse_get
    get = get or nse_get
    old = load_raw()
    if len(old):                                                   # top up: the last 2 months again (late notices)
        start = max(start, (date.fromisoformat(old["ex_date"].max()) - timedelta(days=62)).replace(day=1))
    parts, d = ([old] if len(old) else []), start
    while d <= date.today() + timedelta(days=31):
        nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
        r = get(nse_urls.www(f"/api/corporates-corporateActions?index=equities&from_date={d:%d-%m-%Y}&to_date={nxt - timedelta(days=1):%d-%m-%Y}"))
        if r.status_code != 200:
            raise RuntimeError(f"NSE corporate actions {d:%Y-%m}: HTTP {r.status_code}")
        parts.append(parse(r.json()))
        d = nxt
        time.sleep(pause)
    df = pd.concat(parts).drop_duplicates(["sym", "ex_date"], keep="last").sort_values(["ex_date", "sym"])
    FILE.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(FILE, index=False)
    return len(df) - len(old)


def load_raw() -> pd.DataFrame:
    return pd.read_csv(FILE, dtype={"ex_date": str}) if FILE.exists() else pd.DataFrame(columns=["sym", "ex_date", "amount"])


_CACHE: dict = {}


def table() -> dict:
    """sym -> [(ex_date, amount), ...] (cached per file version)."""
    key = FILE.stat().st_mtime if FILE.exists() else None
    if _CACHE.get("key") != key or "t" not in _CACHE:
        t: dict = {}
        for s, d, a in load_raw()[["sym", "ex_date", "amount"]].itertuples(index=False):
            t.setdefault(s, []).append((str(d)[:10], float(a)))
        _CACHE.update(key=key, t=t)
    return _CACHE["t"]


def paid(sym: str, bought: str, sold: str, t: dict | None = None) -> float:
    """Rupees per share paid to a holder bought at the open of `bought` and sold at/after the open of `sold`: ex-dates in (bought, sold]."""
    return sum(a for d, a in (t if t is not None else table()).get(sym, []) if str(bought)[:10] < d <= str(sold)[:10])


def pay(db, today: date, account: str = "RESULTS_GAP", t: dict | None = None) -> list[str]:
    """Live (nightly, after the download): each open swing holding (not results gap's day trades) gets qty x dividend for every ex-date
    in (its buy day, today] not paid before -- one trade row, exit_reason 'dividend', profit = the cash (taxed as other income).
    shortcut: credited on the ex-date, really paid ~2-4 weeks later; fine for paper."""
    import json
    t = t if t is not None else table()
    lines = []
    for p in db.get_open_positions(account):
        if p.get("strategy") == "results_gap":
            continue
        st = json.loads(p.get("state") or "{}")
        bought, done = str(st.get("entry_date") or p["entry_time"])[:10], set(st.get("divs_paid") or [])
        new = [(d, a) for d, a in t.get(p["symbol"], []) if bought < d <= str(today) and d not in done]
        if not new:
            continue
        cash = round(float(p["qty"]) * sum(a for _, a in new), 2)
        cap = float(db.get_account(account)["current_capital"]) + cash
        when = f"{max(d for d, _ in new)}T15:30:00+05:30"
        db.record_trade(p["position_id"], p["symbol"], "long", p["qty"], 0.0, 0.0, when, when, 0.0, "dividend", cash, {"total": 0.0}, cash,
                        cap, account_id=account, strategy=p.get("strategy"), keep_qty=p["qty"],
                        state_updates={"divs_paid": sorted(done | {d for d, _ in new})})
        lines.append(f"{p['symbol']}: dividend Rs{cash:,.2f} ({int(p['qty'])} shares, ex {', '.join(d for d, _ in new)})")
    return lines


if __name__ == "__main__":
    print(f"dividends: +{download()} rows -> {FILE}")
    from engine.account_reset import account_lock
    from engine.database import TradingDB
    from core.paths import DB_DIR
    with account_lock("RESULTS_GAP", lock_dir=DB_DIR):
        for ln in pay(TradingDB(DB_DIR / "paper_trading.db"), date.today()):
            print(ln)
