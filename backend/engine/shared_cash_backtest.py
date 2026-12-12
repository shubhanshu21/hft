"""Equity strategies backtested from ONE pot of money, as the live RESULTS_GAP account runs them (2026-12-10, user: "go" on the
shared-cash backtest). engine/combined_backtest.merge gave each strategy its own money and added the profits (125%+ of the account,
never short of cash); here they compete for the same cash every day.

How: each strategy first runs on a huge account, so every trade it WANTS appears (its signals do not depend on money). Then one
account replays those trades day by day in the live order, sizing each from the shared money exactly as the live engines do:
  1. swing sales at the open (earnings drift's 40-day exits, momentum's monthly refresh) -> cash back, profit booked;
  2. earnings drift buys: slot = ACCOUNT_SHARE (half; all without momentum) of the booked money / K, capped by free cash (share_qty);
  3. momentum buys: slot = SHARE (75%) of booked money / N, capped by free cash;
  4. results gap: booked money / the day's buys x leverage each, capped by the margin = free cash + 75% of swing holdings (pledged),
     never above 5x that margin; 0.05%/day pledge interest on cash below half the margin used; sold the same day (its own exit price);
  5. results-gap stocks kept for 40 days (KEEP_RESULTS_GAP) as drift buys at 15:20, again only with free cash.
Booked money = start + all booked profit; free cash = booked money - cost of swing holdings (the live ledger). Each day ends valued at
the closes. Real costs: results_gap.costs (intraday) and earnings_drift.delivery_costs (swing) on the replayed quantities.
Limit (shortcut): a buy skipped for lack of cash does not let the strategy pick another stock instead -- the live drift engine would
try its next candidate; this can only make the replay a little worse than live."""
from __future__ import annotations

from core.backtester import BacktestError, metrics

BIG = 1e10                                       # "unlimited" money for the signal runs
STRAT_ORDER = ("earnings_drift", "momentum_12_1", "results_gap")


def _close(bars: dict, sym: str, j: int | None, fallback: float) -> float:
    row = bars.get(sym)
    if row is None or j is None:
        return fallback
    for k in range(min(j, len(row) - 1), -1, -1):
        if row[k] and row[k][3] is not None:
            return float(row[k][3])
    return fallback


def replay(results: dict[str, dict], capital: float, leverage: float = 3.0, slip_bp: float = 5.0, size=None) -> dict:
    """size (2026-12-11, sizing research): optional size(strategy, buy_event, slot, day) -> rupees for a swing buy; None = the live rule."""
    from engine import earnings_drift as EDE, momentum as MOE
    from engine import results_gap as RGE
    from markets.equity.strategies.tf_daily.earnings_drift import strategy as ED
    from markets.equity.strategies.tf_intraday.results_gap import strategy as RG
    from markets.equity import dividends as DV
    divs = DV.table()                                          # shortcut: paid at the sale, not on the ex-date; open holdings get none
    names = [n for n in STRAT_ORDER if n in results]
    drift_share = EDE.ACCOUNT_SHARE if "momentum_12_1" in names else 1.0
    cal = sorted({str(d)[:10] for r in results.values() for d in r.get("days") or []})
    if not cal:
        raise BacktestError("No trade in the chosen dates")
    by_day = {n: {str(d)[:10]: evs for d, evs in zip(r.get("days") or [], r.get("events") or [])} for n, r in results.items()}
    idx = {n: {str(d)[:10]: j for j, d in enumerate(r.get("days") or [])} for n, r in results.items()}
    booked, hold = float(capital), {}                          # (strat, sym) -> {q, e, start}
    equity, events, pos, closed = [], [], [], []
    split = {n: {"strategy": n, "profit": 0.0, "trades": 0, "wins": 0, "skipped": 0} for n in names}
    last_j = {n: None for n in names}

    def locked():
        return sum(h["q"] * h["e"] for h in hold.values())

    def book(n, sym, q, e, x, net, fees, slip, days, why, out):
        nonlocal booked
        booked += net
        split[n]["profit"] += net; split[n]["trades"] += 1; split[n]["wins"] += net > 0
        closed.append({"net": net, "gross": q * (x - e), "fees": fees, "slip": slip, "days": days})
        out.append({"t": "sell", "side": "long", "sym": sym, "q": q, "px": round(x, 2), "entry": round(e, 2), "pnl": round(net, 2),
                    "fees": round(fees, 2), "slip": round(slip, 2), "days": days, "why": why, "strat": n})

    for c, d in enumerate(cal):
        out = []
        day_ev = {n: by_day[n].get(d, []) for n in names}
        for n in names:
            if d in idx[n]:
                last_j[n] = idx[n][d]
        for n in ("earnings_drift", "momentum_12_1"):           # 1. swing sales at the open
            for e in day_ev.get(n, []):
                h = hold.get((n, e.get("sym")))
                if e.get("t") == "sell" and h:
                    x = float(e["px"]); k = ED.delivery_costs(h["e"], x, h["q"], slip_bp)
                    div = h["q"] * DV.paid(e["sym"], cal[h["start"]], d, divs)      # dividends of ex-dates held over (2026-12-12)
                    book(n, e["sym"], h["q"], h["e"], x, h["q"] * (x - h["e"]) - k["total"] + div, k["total"] - k["slippage"], k["slippage"],
                         e.get("days", 0), e.get("why", ""), out)
                    if div:
                        out[-1]["div"] = round(div, 2)
                    hold.pop((n, e["sym"]))

        def swing_buy(n, e, slot):
            if (n, e["sym"]) in hold:
                return
            px = float(e["px"]); free = booked - locked()
            if size:
                slot = size(n, e, slot, d)
            q = ED.share_qty(px, slot * float(e.get("calm") or 1.0), free)   # calm-scaled slot, one dear share within 2 slots (2026-12-11)
            if q < 1:
                split[n]["skipped"] += 1; return
            hold[(n, e["sym"])] = {"q": q, "e": px, "start": c}
            out.append({"t": "buy", "side": "long", "sym": e["sym"], "q": q, "px": round(px, 2), "entry": round(px, 2), "note": e.get("note", ""), "strat": n})

        kept = [e for e in day_ev.get("earnings_drift", []) if e.get("t") == "buy" and str(e.get("note", "")).startswith("results-day jump")]
        for e in day_ev.get("earnings_drift", []):                # 2. drift buys at the open
            if e.get("t") == "buy" and e not in kept:
                swing_buy("earnings_drift", e, drift_share * booked / ED.K)
        for e in day_ev.get("momentum_12_1", []):                 # 3. momentum buys
            if e.get("t") == "buy":
                from markets.equity.strategies.tf_daily.momentum_12_1 import strategy as MO
                swing_buy("momentum_12_1", e, MOE.SHARE * booked / MO.N)
        sells = [e for e in day_ev.get("results_gap", []) if e.get("t") == "sell"]
        if sells:                                                 # 4. results gap, one day trade per signal
            lk = locked(); free = booked - lk
            margin = max(free, 0.0) + (1 - RGE.PLEDGE_HAIRCUT) * lk
            n_buys = len(sells)
            for e in sells:
                ent, x = float(e["entry"]), float(e["px"])
                q = int(min(booked / n_buys * leverage, margin / n_buys * 5.0) // ent)
                if e.get("turn20"):                               # at most RG.MAX_PART of the stock's normal day (2026-12-12)
                    q = min(q, int(RG.MAX_PART * float(e["turn20"]) // ent))
                if q < 1:
                    split["results_gap"]["skipped"] += 1; continue
                k = RG.costs(ent, x, q)
                pi = RGE.SHORTFALL_RATE * max(0.0, RGE.CASH_SHARE * q * ent / 5.0 - max(free, 0.0) / n_buys)
                out.append({"t": "buy", "side": "long", "sym": e["sym"], "q": q, "px": round(ent, 2), "entry": round(ent, 2), "strat": "results_gap"})
                book("results_gap", e["sym"], q, ent, x, q * (x - ent) - k["total"] - pi, k["total"] - k["slippage"] + pi, k["slippage"], 0,
                     e.get("why", ""), out)
        for e in kept:                                            # 5. results-gap slots kept as drift holdings
            swing_buy("earnings_drift", e, drift_share * booked / ED.K)
        held_value = 0.0; today_pos = []
        for (n, sym), h in hold.items():
            px = _close(results[n].get("bars") or {}, sym, last_j[n], h["e"])
            held_value += h["q"] * px
            today_pos.append({"sym": sym, "q": h["q"], "e": round(h["e"], 2), "px": round(px, 2), "start": h["start"], "strat": n})
        equity.append(round(booked - locked() + held_value)); events.append(out); pos.append(today_pos)
    bars: dict[str, list] = {}
    for n, r in results.items():
        days = [str(x)[:10] for x in r.get("days") or []]
        where = {dd: i for i, dd in enumerate(cal)}
        for sym, bs in (r.get("bars") or {}).items():
            row = bars.setdefault(sym, [None] * len(cal))
            for j, b in enumerate(bs):
                if row[where[days[j]]] is None:
                    row[where[days[j]]] = b
    money = {"results_gap": f"{leverage:g}x the whole account", "earnings_drift": f"{drift_share:.0%} of booked money",
             "momentum_12_1": f"{MOE.SHARE:.0%} of booked money"}             # the live shares, shown as words on the website
    parts = [{"strategy": n, "capital": round(capital), "money": money.get(n), "profit": round(s["profit"]), "trades": s["trades"],
              "wins": int(s["wins"]), "skipped_for_cash": s["skipped"], "max_drawdown_pct": None} for n, s in split.items()]
    skipped = sum(s["skipped"] for s in split.values())
    m = metrics(equity, capital, closed, len(cal), len(hold)) | {
        "note": f"One pot of Rs{capital:,.0f} shared by {', '.join(names)} in the live order (swing sales, drift buys, momentum buys, "
                f"results gap {leverage:g}x on pledge margin, kept results-gap slots). {skipped} wanted buys were skipped for lack of cash."}
    return {"days": cal, "equity": equity, "events": events, "pos": pos, "bars": bars, "unit": "stock", "parts": parts,
            "skipped_symbols": [], "metrics": m, "shared_cash": True}
