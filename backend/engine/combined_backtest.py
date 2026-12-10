"""Several equity strategies backtested as ONE account (2026-12-10, user: "i should be able to select multiple strategy at a time to
backtest" -> chose "One account, together").

Each ticked strategy runs its own backtest with the share of the money it gets live in RESULTS_GAP: results gap 3x (the size box) of
the WHOLE account, earnings drift half (all of it when momentum is not ticked, as engine.earnings_drift does), momentum 75%
(engine.momentum.SHARE). The parts are then put on one calendar: account value = start money + every strategy's profit so far, all
trades in one list tagged with their strategy ("strat"), and a per-strategy split ("parts").
Approximation (the same as the nightly paper-vs-backtest check): each strategy compounds on its own money, so they never compete for
cash on a busy day."""
from __future__ import annotations

from core.backtester import BacktestError, metrics

ORDER = ("results_gap", "earnings_drift", "momentum_12_1")     # catalog order; also the order of the split table


def shares(names: list[str]) -> dict[str, float]:
    from engine import earnings_drift as EDE, momentum as MOE
    out = {"results_gap": 1.0, "earnings_drift": EDE.ACCOUNT_SHARE if "momentum_12_1" in names else 1.0, "momentum_12_1": MOE.SHARE}
    return {n: out[n] for n in names}


def validate(body: dict, validate_one) -> dict:
    """`validate_one` = backtest_api.validate for a single strategy. Returns the run spec; params["parts"] holds each part's own params."""
    names = list(dict.fromkeys(str(n) for n in body.get("strategies") or []))
    if body.get("market") != "equity":
        raise ValueError("Only equity strategies can be tested together")
    if any(n not in ORDER for n in names):
        raise ValueError("Unknown market or strategy")
    names = [n for n in ORDER if n in names]
    capital = float(body.get("capital", 100_000))
    parts = []
    for n, share in shares(names).items():
        one = validate_one({k: v for k, v in body.items() if k != "strategies"} | {"strategy": n, "capital": capital * share})
        parts.append({"strategy": n, "share": share, "params": one["params"]})
    p = {"capital": capital, "start": body["start"], "end": body["end"], "parts": parts}
    return {"market": "equity", "strategy": " + ".join(names), "strategies": names, "params": p}


def run(p: dict, run_one, progress=lambda i, n: None) -> dict:
    """Run every part (`run_one` = backtest_api.run_strategy) and merge them. A part with no trade in the dates is flat money.
    Default since 2026-12-10: ONE pot of money in the live order (engine/shared_cash_backtest.py); shared_cash=False = the old
    separate-money sum."""
    if p.get("shared_cash", True):
        from engine import shared_cash_backtest as SC
        results, k = {}, len(p["parts"])
        for i, x in enumerate(p["parts"]):
            try:
                results[x["strategy"]] = run_one("equity", x["strategy"], x["params"] | {"capital": SC.BIG},
                                                 lambda a, b, i=i: progress(i * b + a, k * b))
            except BacktestError as e:
                if "No trade in the chosen dates" not in str(e):
                    raise
        lev = next((x["params"].get("leverage", 3.0) for x in p["parts"] if x["strategy"] == "results_gap"), 3.0)
        slip = next((x["params"].get("slippage_bp", 5.0) for x in p["parts"] if x["strategy"] != "results_gap"), 5.0)
        return SC.replay(results, p["capital"], lev, slip)
    results, caps = {}, {}
    k = len(p["parts"])
    for i, x in enumerate(p["parts"]):
        n, q = x["strategy"], x["params"]
        try:
            results[n] = run_one("equity", n, q, lambda a, b, i=i: progress(i * b + a, k * b))
        except BacktestError as e:
            if "No trade in the chosen dates" not in str(e):
                raise
            results[n] = {"days": [], "equity": [], "events": [], "pos": []}      # flat money, adds no days of its own
        caps[n] = q["capital"]
    return merge(results, caps, p["capital"])


def _at(days: list[str], cal: list[str]) -> list[int | None]:
    """For each calendar day, the index of the part's last day on or before it (None before its first day)."""
    out, j = [], -1
    for d in cal:
        while j + 1 < len(days) and days[j + 1] <= d:
            j += 1
        out.append(j if j >= 0 else None)
    return out


def merge(results: dict[str, dict], caps: dict[str, float], capital: float) -> dict:
    cal = sorted({str(d)[:10] for r in results.values() for d in r["days"]})
    if not cal:
        raise BacktestError("No trade in the chosen dates")
    equity = [float(capital)] * len(cal)
    events: list[list] = [[] for _ in cal]
    pos: list[list] = [[] for _ in cal]
    bars: dict[str, list] = {}
    bench = None
    closed, split, still_open, skipped = [], [], 0, []
    for n, r in results.items():
        days = [str(d)[:10] for d in r["days"]]
        idx, where = _at(days, cal), {d: i for i, d in enumerate(cal)}
        for c, j in enumerate(idx):
            equity[c] += float(r["equity"][j] if j is not None else caps[n]) - caps[n]
            if j is not None:
                pos[c] += [x | {"strat": n, "start": where[days[x["start"]]] if x.get("start") is not None else None}
                           for x in (r.get("pos") or [[]] * len(days))[j]]
        for j, d in enumerate(days):
            events[where[d]] += [e | {"strat": n} for e in (r.get("events") or [[]] * len(days))[j]]
        for sym, bs in (r.get("bars") or {}).items():
            row = bars.setdefault(sym, [None] * len(cal))
            for j, b in enumerate(bs):
                if row[where[days[j]]] is None:
                    row[where[days[j]]] = b
        if bench is None and r.get("benchmark"):
            b = r["benchmark"]
            bench = [None if j is None else float(b[j]) * capital / float(b[0]) for j in idx]
        sells = [e for day in r.get("events") or [] for e in day if e.get("t") == "sell"]
        closed += [{"net": float(e["pnl"]), "gross": float(e["pnl"] + (e.get("fees") or 0) + (e.get("slip") or 0)), "fees": float(e.get("fees") or 0),
                    "slip": float(e.get("slip") or 0), "days": float(e.get("days") or 0)} for e in sells]
        last = (r.get("pos") or [[]])[-1] if r.get("pos") else []
        still_open += len(last)
        skipped += r.get("skipped_symbols") or []
        split.append({"strategy": n, "capital": round(caps[n]), "profit": round(float((r["equity"] or [caps[n]])[-1]) - caps[n]), "trades": len(sells),
                      "wins": int(sum(e["pnl"] > 0 for e in sells)), "max_drawdown_pct": (r.get("metrics") or {}).get("max_drawdown_pct")})
    eq = [round(v) for v in equity]
    names = ", ".join(f"{s['strategy']} on Rs{s['capital']:,}" for s in split)
    out = {"days": cal, "equity": eq, "events": events, "pos": pos, "bars": bars, "unit": "stock", "parts": split, "skipped_symbols": skipped,
           "metrics": metrics(eq, capital, closed, len(cal), still_open) | {
               "note": f"One account of Rs{capital:,.0f}, strategies sized as in the live equity account: {names} (results gap trades a "
                       "multiple of the whole account). Each strategy's profit is added to the account; they do not compete for cash."}}
    if bench:
        first = next(v for v in bench if v is not None)
        out["benchmark"], prev = [], first
        for v in bench:
            prev = v if v is not None else prev
            out["benchmark"].append(prev)
    return out
