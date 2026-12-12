"""NSE's daily bhavcopy (sec_bhavdata_full) since 2022, all EQ stocks with OHLC and volume -> var/archive/nse/bhav_full/<day>.csv.gz,
and from it the daily candles of stocks that stopped trading (delisted, merged, collapsed) -> var/archive/equity_all/<SYM>_daily.csv.gz.

2026-12-12 (user: "fix all issues"): Upstox only lists today's stocks, so the swing backtests never saw HDFC, MINDTREE, FRETAIL ...
(~5-10% of the busy stocks of 2022-24) -- survivorship bias. A stock that only CHANGED ITS NAME is already in the archive under the
new name (Upstox keys by ISIN), so a gone symbol whose last day's close and volume equal an archived stock's that day is skipped.

    python3 -m markets.equity.bhav_history --download [--from 2022-01-01]   # polite, resumable; ~1,200 files
    python3 -m markets.equity.bhav_history --build                          # writes the gone stocks' daily files
"""
from __future__ import annotations

import argparse
import io
import time
from datetime import date, timedelta

import pandas as pd

from core.paths import ARCHIVE_ROOT
from services.utils import nse_urls

FULL_DIR = ARCHIVE_ROOT / "nse" / "bhav_full"
DAILY_DIR = ARCHIVE_ROOT / "equity_all"
MIN_TURNOVER = 1e7            # only stocks that once traded >= Rs1 cr a day (median) -- the strategies need >= Rs10 cr anyway
COLS = {"SYMBOL": "sym", "OPEN_PRICE": "open", "HIGH_PRICE": "high", "LOW_PRICE": "low", "CLOSE_PRICE": "close", "TTL_TRD_QNTY": "volume",
        "TURNOVER_LACS": "turnover"}


def parse(text: str) -> pd.DataFrame:
    """sec_bhavdata_full -> EQ rows (sym, open, high, low, close, volume, turnover in rupees); anything else -> empty."""
    try:
        df = pd.read_csv(io.StringIO(text), skipinitialspace=True)
        df.columns = [c.strip() for c in df.columns]
        df = df[df["SERIES"].astype(str).str.strip() == "EQ"][list(COLS)].rename(columns=COLS)
    except Exception:
        return pd.DataFrame(columns=list(COLS.values()))
    df["sym"] = df["sym"].astype(str).str.strip()
    for c in ("open", "high", "low", "close", "volume", "turnover"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["turnover"] *= 1e5
    return df.dropna(subset=["close"]).reset_index(drop=True)


def download(start: date, end: date | None = None, get=None, root=None, pause: float = 0.6, log=print) -> int:
    import requests
    from engine.research_data import NSE_API_HEADERS
    get = get or (lambda url: requests.get(url, headers=NSE_API_HEADERS, timeout=30))
    root = root or FULL_DIR
    root.mkdir(parents=True, exist_ok=True)
    end, d, new = end or date.today() - timedelta(days=1), start, 0
    while d <= end:
        if d.weekday() < 5 and not (root / f"{d}.csv.gz").exists() and not (root / f"{d}.none").exists():
            try:
                r = get(f"{nse_urls.archives()}/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv")
                df = parse(r.text) if r.status_code == 200 else pd.DataFrame()
                if len(df):
                    df.to_csv(root / f"{d}.csv.gz", index=False); new += 1
                elif r.status_code == 404:
                    (root / f"{d}.none").write_text("")              # a holiday
                elif r.status_code in (401, 403, 429):
                    log(f"NSE refused ({r.status_code}) at {d} -- stopping; run again later"); return new
            except Exception as e:
                log(f"{d}: {type(e).__name__}")
            time.sleep(pause)
        d += timedelta(days=1)
    return new


def gone_stocks(root=None, daily=None) -> dict[str, pd.DataFrame]:
    """{symbol: its daily candles} for EQ symbols in the bhavcopies that are not in the daily archive, were busy (median turnover >=
    MIN_TURNOVER), and are not just renamed (their last day's close + volume do not match any archived stock's that day)."""
    root, daily = root or FULL_DIR, daily or DAILY_DIR
    have = {p.name.split("_daily")[0] for p in daily.glob("*_daily.csv*")}
    x = pd.concat([pd.read_csv(p).assign(day=p.name[:10]) for p in sorted(root.glob("*.csv.gz"))], ignore_index=True)
    x = x[~x["sym"].isin(have) & x["sym"].isin(_companies()) & ~x["sym"].isin(_old_names())]
    busy = x.groupby("sym")["turnover"].median()
    x = x[x["sym"].isin(busy.index[busy >= MIN_TURNOVER])]
    groups = {sym: g.sort_values("day") for sym, g in x.groupby("sym")}
    seen = _archived_prints({g["day"].iloc[-1] for g in groups.values()}, daily)
    return {sym: g for sym, g in groups.items()
            if (g["day"].iloc[-1], round(float(g["close"].iloc[-1]), 2), int(g["volume"].iloc[-1])) not in seen}


def _companies() -> set:
    """Symbols that ever announced a board meeting (results) -- funds / ETFs never do, so they are left out like in the archive."""
    f = ARCHIVE_ROOT / "nse" / "board_meetings_all.csv.gz"
    return set(pd.read_csv(f, usecols=["bm_symbol"], dtype=str)["bm_symbol"]) if f.exists() else set()


def _old_names(get=None) -> set:
    """Old symbols from NSE's rename list (SRTRANSFIN -> SHRIRAMFIN ...): their history is archived under the new name."""
    from engine.research_data import nse_get
    r = (get or nse_get)(nse_urls.archives("/content/equities/symbolchange.csv"))
    if r.status_code != 200:
        raise RuntimeError(f"NSE symbol-change list: HTTP {r.status_code}")
    return {ln.split(",")[-3].strip() for ln in r.text.splitlines()[1:] if ln.count(",") >= 3}


def _archived_prints(days: set, daily) -> set:
    """(day, close, volume) of every archived stock on the given days -- one pass over the archive. A gone symbol whose last day is
    in here is the same company under a new name (Upstox keys by ISIN, so its history sits under the new symbol)."""
    want, out = {f"{d}T00:00:00" for d in days}, set()
    for p in daily.glob("*_daily.csv*"):
        try:
            d = pd.read_csv(p, usecols=["timestamp", "close", "volume"])
        except Exception:
            continue
        d = d[d["timestamp"].astype(str).str[:19].isin(want)]
        out |= {(t[:10], round(float(c), 2), int(v)) for t, c, v in d.itertuples(index=False)}
    return out


def build(root=None, daily=None, log=print) -> int:
    daily = daily or DAILY_DIR
    gone = gone_stocks(root, daily)
    for sym, g in gone.items():
        out = pd.DataFrame({"timestamp": g["day"] + "T00:00:00+05:30", "open": g["open"], "high": g["high"], "low": g["low"],
                            "close": g["close"], "volume": g["volume"].astype("int64"), "oi": ""})
        out.to_csv(daily / f"{sym.replace('/', '_')}_daily.csv.gz", index=False)
    log(f"{len(gone)} gone stocks written: {', '.join(sorted(gone))}")
    return len(gone)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--from", dest="start", default="2022-01-01")
    a = ap.parse_args()
    if a.download:
        print(f"{download(date.fromisoformat(a.start))} new bhavcopies")
    if a.build:
        build()


if __name__ == "__main__":
    main()
