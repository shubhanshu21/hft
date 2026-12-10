"""The fair backtest universe for results_gap (2026-10-29): every results-day gap-up in ANY liquid NSE stock, not just the 414 with
5-minute history. Those 414 are today's liquid names -- picking them is hindsight, and the same rule lost money on results-day gap-ups
outside them. One row per (stock, results day) with a gap vs the market >= 6.5%, the 09:15-09:30 and 15:20 prices the rule needs, and
turn20 = the stock's median daily turnover over the 20 trading days BEFORE that day (from var/archive/equity_all), so the backtest can
apply the same >= Rs10 cr liquidity test the live engine uses.

    rows(extra_bars)   build the table: the 414 from their 5-minute archive, other stocks from `extra_bars` -- {(symbol, day): 5-minute
                       DataFrame with timestamp/open/high/low/close/volume}, fetched from Upstox's history API (one request per day)
    load()             the saved table (var/archive/nse/results_gap_liquid_days.pkl), or None

    topup()            add the days since the table's last day (nightly: python3 -m markets.equity.strategies.tf_intraday.results_gap.liquid_days)

Built from the 2026-10-29 research (391 Upstox requests); kept current by topup() since 2026-11-05.
"""
from __future__ import annotations

import pandas as pd

from core.paths import ARCHIVE_ROOT

PATH = ARCHIVE_ROOT / "nse" / "results_gap_liquid_days_v2.pkl"      # v2 (2026-10-29): + v_pre / moved_pre (09:15-09:30 only, no look-ahead)
CHECKED = PATH.with_name("results_gap_liquid_days_checked.txt")   # last day topup() looked at (rows exist only for gap-up days)
COLS = ["sym", "day", "xgap", "o915", "c925", "o930", "h930", "l930", "v930", "c1520", "turn20", "v_pre", "moved_pre"]


def turnover20(sym: str, day: str) -> float | None:
    """Median daily turnover (Rs) over the 20 trading days before `day`, from the all-NSE daily archive."""
    p = ARCHIVE_ROOT / "equity_all" / f"{sym}_daily.csv.gz"
    if not p.exists():
        return None
    d = pd.read_csv(p, usecols=["timestamp", "close", "volume"])
    d["day"] = d["timestamp"].str[:10]
    t = (d["close"] * d["volume"]).rolling(20).median().shift(1)
    hit = t[d["day"] == day]
    return float(hit.iloc[0]) if len(hit) and pd.notna(hit.iloc[0]) else None


def _summarise_extra(bars: pd.DataFrame) -> dict | None:
    b = bars.assign(hm=bars["timestamp"].str[11:16]).set_index("hm")
    if not {"09:15", "09:25", "09:30", "15:20"} <= set(b.index):
        return None
    r = b.loc["09:30"]
    pre = b.loc[[h for h in ("09:15", "09:20", "09:25") if h in b.index]]
    return {"v_pre": float((pre["close"] * pre["volume"]).sum()), "moved_pre": bool(pre["high"].max() > pre["low"].min()),
            "o915": float(b.at["09:15", "open"]), "c925": float(b.at["09:25", "close"]), "o930": float(r["open"]), "h930": float(r["high"]),
            "l930": float(r["low"]), "v930": float(r["open"] * r["volume"]), "c1520": float(b.at["15:20", "close"])}


def rows(extra_bars: dict, extra_gaps: dict, min_gap: float = 0.065) -> pd.DataFrame:
    """extra_gaps: {(symbol, day): gap vs the market (the 414's median, as in day_summary)} for the stocks outside the 414."""
    from markets.equity.strategies.tf_intraday.results_gap import strategy as S
    x = S.day_summary().copy()
    x = x[x["prev_close"].notna() & (x["o915"] > 0)]
    x["gap"] = x["o915"] / x["prev_close"] - 1
    x = x[x["gap"].abs() < 0.25]
    x["xgap"] = x["gap"] - x.groupby("day")["gap"].transform("median")
    days = sorted(x["day"].unique())
    nxt = {d: days[i + 1] for i, d in enumerate(days[:-1])}
    res = S._results_days()
    hit = set(res) | {(s, nxt[d]) for s, d in res if d in nxt}
    old = x[(x["xgap"] >= min_gap) & [(s, d) in hit for s, d in zip(x["sym"], x["day"])]].copy()
    old["turn20"] = [turnover20(s, d) for s, d in zip(old["sym"], old["day"])]
    new = []
    for (s, d), b in extra_bars.items():
        if b is None or len(b) == 0 or (s, d) not in extra_gaps or extra_gaps[(s, d)] < min_gap:
            continue
        r = _summarise_extra(b)
        if r:
            new.append({"sym": s, "day": d, "xgap": extra_gaps[(s, d)], **r, "turn20": turnover20(s, d)})
    out = pd.concat([old[COLS], pd.DataFrame(new, columns=COLS)], ignore_index=True)
    return out.drop_duplicates(["sym", "day"]).sort_values(["day", "sym"]).reset_index(drop=True)


def new_rows(O: pd.DataFrame, C: pd.DataFrame, hit: set, panel: list[str], after: str, fetch, min_gap: float = 0.065) -> list[dict]:
    """Rows for the days after `after`: O/C are all-NSE daily opens/closes, hit = (symbol, day) with results out, fetch(symbol, day) = its
    5-minute bars. The market's gap is the panel's median, as in day_summary; only stocks that gapped enough cost an Upstox request."""
    gap = O / C.shift(1) - 1
    gap = gap.where(gap.abs() < 0.25)
    xgap = gap.sub(gap[[s for s in panel if s in gap]].median(axis=1), axis=0)
    out = []
    for ts in xgap.index[xgap.index > pd.Timestamp(after)]:
        day = ts.strftime("%Y-%m-%d")
        row = xgap.loc[ts]
        for s in row[row >= min_gap].index:
            if (s, day) not in hit:
                continue
            b = fetch(s, day)
            r = _summarise_extra(b) if b is not None and len(b) else None
            if r:
                out.append({"sym": s, "day": day, "xgap": float(row[s]), **r, "turn20": turnover20(s, day)})
    return out


def path_of(bars) -> list | None:
    """One day's 5-minute closes 09:30..15:15 as [(hh:mm, close)] -- what the 10% disaster stop checks (strategy.stop_exit)."""
    if bars is None or not len(bars):
        return None
    b = bars.assign(hm=bars["timestamp"].str[11:16]).sort_values("hm")
    b = b[(b["hm"] >= "09:30") & (b["hm"] <= "15:15")]
    return [(h, float(c)) for h, c in zip(b["hm"], b["close"])]


def save_path(sym: str, day: str, path: list) -> None:
    from markets.equity.strategies.tf_intraday.results_gap import strategy as S
    d = S.load_paths()
    d[(sym, day)] = path
    pd.to_pickle(d, S.PATHS)


def topup() -> int:
    """Add the days since the table's last day (nightly, engine/nightly.py). The 414's 5-minute archive stopped at 2026-10-15, so these come
    from the all-NSE daily archive + one Upstox request per candidate. Returns the rows added."""
    from markets.commodity.data import _get_broker
    from markets.equity.strategies.tf_daily.earnings_drift import strategy as ED
    from markets.equity.strategies.tf_intraday.results_gap import strategy as S
    from services.broker.instruments import get_instrument_key
    from services.data.candles import fetch_intraday_candles_range
    old = load()
    ind, broker = ED.cached_indicators(), _get_broker()
    days = [d.strftime("%Y-%m-%d") for d in ind["C"].index]
    nxt = dict(zip(days, days[1:]))
    res = S._results_days()
    hit = res | {(s, nxt[d]) for s, d in res if d in nxt}

    got = {}

    def fetch(sym, day):
        key = get_instrument_key(sym)
        got[(sym, day)] = pd.DataFrame(fetch_intraday_candles_range(broker, key, 5, day, day)) if key else None
        return got[(sym, day)]

    new = new_rows(ind["O"], ind["C"], hit, S.market_panel(), old["day"].max(), fetch)
    for r in new:                                       # the day's 5-minute closes for the disaster-stop backtest (2026-12-10)
        path = path_of(got.get((r["sym"], r["day"])))
        if path:
            save_path(r["sym"], r["day"], path)
    if new:
        save(pd.concat([old, pd.DataFrame(new, columns=COLS)], ignore_index=True).drop_duplicates(["sym", "day"]).sort_values(["day", "sym"]).reset_index(drop=True))
    CHECKED.write_text(days[-1])
    return len(new)


def save(df: pd.DataFrame) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_pickle(PATH)


def checked() -> str | None:
    return CHECKED.read_text().strip() if CHECKED.exists() else None


def load() -> pd.DataFrame | None:
    return pd.read_pickle(PATH) if PATH.exists() else None


if __name__ == "__main__":
    import engine.config  # noqa: F401  -- loads backend/.env (Upstox login)
    print(f"results_gap table: {topup()} rows added")
