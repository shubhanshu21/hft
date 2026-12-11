"""Backtest service for the web frontend (the "New backtest" page).  Run:  python3 -m engine.backtest_api   (systemd: hft-backtest-api.service)

    GET  /api/strategies         what can be run: market, name, timeframe, whether the web backtester supports it, symbols
    GET  /api/backtests          saved runs, newest first (summary only)
    GET  /api/backtests/<id>     one run: status, params, and the full replay result when finished
    POST /api/backtests          start a run (JSON body; optional label)
    POST /api/backtests/<id>/label   rename a saved run (JSON body with label)
    GET  /api/paper              the paper-trading account (read-only): balance, open positions, trades, daily account value
    GET  /api/overview           every paper account at once (the Today page): value, today's profit, open trades, engine status
    DELETE /api/backtests/<id>   delete one saved run;  DELETE /api/backtests  delete every saved run (the one running now is kept)

It only reads archived candles and runs the strategy code; it never talks to Upstox, touches the paper-trading database or places an order.
Fees (the strategy's cost model) and slippage are always charged. One run at a time; results are saved in var/backtests/<id>.json.
Binds to 127.0.0.1 -- nginx publishes /api/.

Authentication: none since 2026-11-18 (user: "remove this token thing i dont want it", told the risk). The site has had no login since
2026-10-31, so anyone who opens it can rename / delete saved runs and reset a paper account -- a reset still backs up the DB first and
needs the account name typed; a deleted saved run is gone. Reading and starting a backtest are limited to one at a time and one start per
address every COOLDOWN_S seconds; saved runs are never auto-deleted.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import threading
import time
import traceback
import uuid
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


from core.backtester import BacktestError
from core.paths import BACKEND_ROOT, VAR_DIR
from markets.equity.universe import NIFTY50_SYMBOLS

RUNS_DIR = VAR_DIR / "backtests"
CURRENCY = ["USDINR", "EURINR", "GBPINR"]
LIMITS = {"capital": (10_000, 1_000_000_000), "slippage_bp": (0, 100), "risk_pct": (0.1, 10), "max_positions": (1, 10), "leverage": (1, 40),
          "trail_stop_pct": (0, 30), "trail_after_pct": (0, 50), "profit_trail_pct": (0, 20)}
COOLDOWN_S = 5
MAX_TRACKED_ADDRESSES = 2000
_lock = threading.Lock()
_running: dict | None = None
_last_start: dict[str, float] = {}


def universe(market: str) -> list[str]:
    return list(NIFTY50_SYMBOLS) if market == "equity" else CURRENCY


def _rg_range() -> dict:
    """results_gap's data range for the Backtest page: first row, the last day the nightly top-up checked (the table only has
    gap-up days, so its last row can be weeks old in a quiet season) and that last row (`last_trade`)."""
    try:
        from markets.equity.strategies.tf_intraday.results_gap import liquid_days
        d = liquid_days.load()["day"]
        last = str(d.max())[:10]
        return {"from": str(d.min())[:10], "to": max(liquid_days.checked() or last, last), "last_trade": last}
    except Exception:
        return {"from": None, "to": None}


def catalog() -> list[dict]:
    from markets.equity.strategies.tf_intraday.results_gap import strategy as rg
    results_gap = {"market": "equity", "name": "results_gap", "timeframe": "5 minutes", "supported": True, "symbols": [], "auto_universe": True,
                   "summary": "equity / results_gap -- intraday: buy results-day gap-ups (7%+ above the market, still rising at 09:30), sell at 15:20.",
                   "intraday": True, "default_risk_pct": None, "exposure": rg.LEVERAGE, "exposure_min": 1.0, "exposure_max": 5.0, "default_capital": 100_000,
                   "data": {"text": "5-minute candles of every liquid NSE stock on its results day (09:15-09:30 for the buy, 15:20 for the sale)", **_rg_range()}}
    from markets.equity.strategies.tf_daily.earnings_drift import strategy as ed
    earnings_drift = {"market": "equity", "name": "earnings_drift", "timeframe": "1 days", "supported": True, "symbols": [], "auto_universe": True,
                      "summary": "equity / earnings_drift -- swing: buy stocks whose results jumped 4%+ vs the market on 2x volume, up to 10 at a time, sell 40 trading days later.",
                      "intraday": False, "default_risk_pct": None, "default_capital": ed.SLEEVE_CAPITAL,
                      "data": {"text": "daily candles of every NSE stock (about 4,250), refreshed nightly; NSE results dates", **ed.data_range()}}
    from markets.crypto.strategies.tf_5min.dip_reversal import strategy as dr
    dip_reversal = {"market": "crypto", "name": "dip_reversal", "timeframe": "5 minutes", "supported": True, "symbols": dr.available(), "crypto": True, "scalp": True,
                     "default_symbols": list(dr.COINS), "summary": (dr.__doc__ or "").strip().split("\n")[0], "intraday": True, "default_risk_pct": dr.RISK_PCT * 100,
                     "exposure": 3.0, "exposure_min": 1.0, "exposure_max": 5.0, "default_capital": 100_000}
    momentum_12_1 = {"market": "equity", "name": "momentum_12_1", "timeframe": "1 days", "supported": True, "symbols": [], "auto_universe": True,
                     "summary": "equity / momentum_12_1 -- swing: each month the 20 stocks with the best 12-month return (skipping the latest month) "
                                "among the 300 most-traded NSE stocks; kept while in the top 20. Part of the RESULTS_GAP account since 2026-11-22.",
                     "intraday": False, "default_risk_pct": 2, "default_capital": 100_000,
                     "data": {"text": "daily candles of every NSE stock (about 4,250), refreshed nightly; needs a year of history, so from 2023", **ed.data_range()}}
    return [dip_reversal, results_gap, earnings_drift, momentum_12_1]


def save(run: dict) -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RUNS_DIR / f"{run['id']}.json.tmp"
    tmp.write_text(json.dumps(run, separators=(",", ":"), default=str))
    tmp.replace(RUNS_DIR / f"{run['id']}.json")


def load(run_id: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{12}", run_id):
        return None
    f = RUNS_DIR / f"{run_id}.json"
    return json.loads(f.read_text()) if f.exists() else None


def summaries() -> list[dict]:
    out = []
    for f in RUNS_DIR.glob("*.json") if RUNS_DIR.exists() else []:
        try:
            r = json.loads(f.read_text())
        except ValueError:
            continue
        out.append({k: r.get(k) for k in ("id", "status", "created", "market", "strategy", "params", "error", "label")}
                   | {"metrics": (r.get("result") or {}).get("metrics"), "live": r.get("strategy") in LIVE_STRATEGIES})
    if _running:
        out = [r for r in out if r["id"] != _running["id"]] + [{k: _running.get(k) for k in ("id", "status", "created", "market", "strategy", "params", "error", "progress")} | {"metrics": None}]
    return sorted(out, key=lambda r: r["created"] or "", reverse=True)


def validate(body: dict) -> dict:
    spec = _validate(body)
    spec["params"] |= tax_params(body, spec["market"])
    return spec


def tax_params(body: dict, market: str) -> dict:
    """Income tax choices (engine/backtest_tax.py): tax rule, the person's other yearly income, how swing trades are taxed."""
    tax = str(body.get("tax") or ("business" if market == "crypto" else "law"))
    if tax not in (("business", "nonspec", "strict", "none") if market == "crypto" else ("law", "none")):
        raise ValueError("Unknown tax rule")
    swing = str(body.get("swing") or "capital_gains")
    if swing not in ("capital_gains", "business"):
        raise ValueError("Swing trades are taxed as capital_gains or business")
    other = float(body.get("other_income") or 0)
    if not 0 <= other <= 1e9:
        raise ValueError("Other income must be between 0 and 100 crore")
    return {"tax": tax, "swing": swing, "other_income": other}


def _validate(body: dict) -> dict:
    picked = body.get("strategies")
    if isinstance(picked, list) and len(set(map(str, picked))) > 1:   # several strategies as one account (2026-12-10)
        from engine import combined_backtest as CB
        return CB.validate(body, _validate)
    if isinstance(picked, list) and picked:
        body = {k: v for k, v in body.items() if k != "strategies"} | {"strategy": str(picked[0])}
    market, name = str(body.get("market", "")), str(body.get("strategy", ""))
    known = {(r["market"], r["name"]): r for r in catalog()}
    if (market, name) not in known:
        raise ValueError("Unknown market or strategy")
    if not known[(market, name)]["supported"]:
        raise ValueError(f"{market}/{name} uses {known[(market, name)]['timeframe']} bars; the web backtester runs daily-bar strategies")
    if known[(market, name)].get("crypto"):                      # calm_coins: 5 coins' futures; leverage 1-3x and the tax rule are the choices
        row = known[(market, name)]
        chosen = [str(s).upper() for s in body.get("symbols") or row["symbols"]]
        if any(s not in row["symbols"] for s in chosen):
            raise ValueError("Coins must come from the list")
        p = {"symbols": chosen if (row.get("scalp") or name == "trend_breakout") else list(row["symbols"]), "slippage_bp": 0.0, "pyramid_pct": None,
             }
        lo, hi = LIMITS["capital"]; p["capital"] = float(body.get("capital", 100_000))
        if not lo <= p["capital"] <= hi:
            raise ValueError(f"capital must be between {lo} and {hi}")
        p["leverage"] = float(body.get("exposure", 1.0))
        if not row["exposure_min"] <= p["leverage"] <= row["exposure_max"]:
            raise ValueError(f"Leverage must be between {row['exposure_min']:g}x and {row['exposure_max']:g}x")
        if row.get("default_risk_pct") is not None:                 # dip_reversal: its own risk-per-trade knob, as a % (e.g. 8 = 8%)
            lo, hi = 0.1, 20                                         # wider than the stock knob: the shipped default is 13%
            p["risk_pct"] = float(body.get("risk_pct", row["default_risk_pct"]))
            if not lo <= p["risk_pct"] <= hi:
                raise ValueError(f"Risk per trade must be between {lo}% and {hi}%")
        for key in ("start", "end"):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(body.get(key, ""))):
                raise ValueError("Dates must look like 2024-01-31")
            p[key] = body[key]
        return {"market": market, "strategy": name, "params": p}
    if (market, name) == ("equity", "results_gap"):              # its own fixed 414-stock list; the choices are money, size and dates
        row = known[(market, name)]
        p = {"symbols": [], "slippage_bp": 10.0, "pyramid_pct": None}
        lo, hi = LIMITS["capital"]; p["capital"] = float(body.get("capital", 100_000))
        if not lo <= p["capital"] <= hi:
            raise ValueError(f"capital must be between {lo} and {hi}")
        p["leverage"] = float(body.get("exposure", row["exposure"]))
        if not row["exposure_min"] <= p["leverage"] <= row["exposure_max"]:
            raise ValueError(f"Size must be between {row['exposure_min']:g}x and {row['exposure_max']:g}x the account (Upstox intraday allows 5x)")
        for key in ("start", "end"):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(body.get(key, ""))):
                raise ValueError("Dates must look like 2024-01-31")
            p[key] = body[key]
        return {"market": market, "strategy": name, "params": p}
    if known[(market, name)].get("auto_universe"):              # earnings_drift picks from the day's 200 most-traded NSE stocks itself
        p = {"symbols": [], "leverage": 1.0, "pyramid_pct": None, "max_positions": 8.0}
        for key in ("capital", "slippage_bp", "risk_pct"):
            lo, hi = LIMITS[key]
            v = float(body.get(key, {"capital": 100_000, "slippage_bp": 5, "risk_pct": 2}[key]))
            if not lo <= v <= hi:
                raise ValueError(f"{key} must be between {lo} and {hi}")
            p[key] = v
        for key in ("start", "end"):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(body.get(key, ""))):
                raise ValueError("Dates must look like 2024-01-31")
            p[key] = body[key]
        return {"market": market, "strategy": name, "params": p}
    allowed = known[(market, name)]["symbols"]                     # a strategy may name its own instruments (trend_ema_cross: NIFTY 50 + US/HK ETFs)
    symbols = [str(s).upper() for s in body.get("symbols") or allowed]
    if not symbols or any(s not in allowed for s in symbols):
        raise ValueError("Symbols must come from the market's list")
    p = {"symbols": symbols}
    for key, (lo, hi) in LIMITS.items():
        v = float(body.get(key, {"capital": 100_000, "slippage_bp": 5, "risk_pct": 2, "max_positions": 3, "leverage": 1, "trail_stop_pct": 0, "trail_after_pct": 0, "profit_trail_pct": 0}[key]))
        if not lo <= v <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
        p[key] = v
    raise ValueError("Unknown market or strategy")


IST = timezone(timedelta(hours=5, minutes=30))
_LIVE_TTL = 30.0
_live_cache: dict = {"at": 0.0, "keys": (), "prices": {}}


def _live_prices(keys: list[str]) -> dict:
    """Upstox market quote per instrument key -> {"ltp", "trade_time" (IST, of the last trade), "bid", "ask"}: one batch call at most every
    30 s (the page polls each minute; Upstox allows 2,000 calls per 30 minutes). Thin contracts (EURINR / GBPINR futures trade a few hundred
    lots a day) can keep the same last price for many minutes while the bid and ask still move. Empty when there is no valid token or
    Upstox is unreachable; the caller then falls back to the last daily close."""
    keys = tuple(sorted(set(keys)))
    if not keys:
        return {}
    now = time.time()
    with _lock:
        if _live_cache["keys"] == keys and now - _live_cache["at"] < _LIVE_TTL:
            return _live_cache["prices"]
    prices: dict = {}
    try:
        import requests
        from engine.config import _load_access_token
        token = _load_access_token()
        if token:
            r = requests.get("https://api.upstox.com/v2/market-quote/quotes", params={"instrument_key": ",".join(keys)},
                             headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, timeout=10)
            r.raise_for_status()
            for v in (r.json().get("data") or {}).values():
                depth = v.get("depth") or {}
                bid = next((x["price"] for x in depth.get("buy") or [] if x.get("price")), None)
                ask = next((x["price"] for x in depth.get("sell") or [] if x.get("price")), None)
                ltt = v.get("last_trade_time")
                lp, chg = v.get("last_price"), v.get("net_change")
                prices[v.get("instrument_token")] = {
                    "ltp": lp or None, "bid": bid, "ask": ask, "prev_close": round(lp - chg, 4) if lp and chg is not None else None,
                    "trade_time": datetime.fromtimestamp(int(ltt) / 1000, IST).isoformat(timespec="seconds") if ltt else None}
    except Exception:
        traceback.print_exc()
    with _lock:
        _live_cache.update(at=now, keys=keys, prices=prices)
    return prices


PAPER_ACCOUNTS = [("CRYPTO_DIP_REVERSAL", "Crypto dip-reversal"), ("RESULTS_GAP", "Equity: results gap, drift, momentum")]
# 2026-12-11: the crypto strategy's own account on Binance's futures DEMO (fake money): its own page, but not in the Desk totals, tax or
# paper-vs-backtest (those are the user's money)
DEMO_ACCOUNTS = [("BINANCE_DEMO", "Crypto on Binance demo")]
ACCOUNT_STRATEGIES = {"CRYPTO_DIP_REVERSAL": "dip_reversal", "RESULTS_GAP": "results_gap, earnings_drift, momentum_12_1", "BINANCE_DEMO": "dip_reversal"}
LIVE_STRATEGIES = {n.strip() for v in ACCOUNT_STRATEGIES.values() for n in v.split(",")}      # RESULTS_GAP runs two (2026-10-29)


def market_status(account: str) -> tuple[bool, str]:
    """Is this account's market open right now (IST)? Crypto never closes; NSE: weekdays 09:15-15:30, not on a trading holiday."""
    if account in ("CRYPTO_CALM", "CRYPTO_DIP_REVERSAL", "BINANCE_DEMO"):
        return True, "Crypto trades 24 hours, every day"
    start, end, name = "09:15", "15:30", "NSE"
    now = datetime.now(IST)
    hours = f"{name} {start}-{end} IST, Mon-Fri"
    if now.weekday() >= 5:
        return False, f"{hours}: closed for the weekend"
    try:
        from services.utils.market_holidays import get_trading_holidays
        if now.date() in get_trading_holidays():
            return False, f"{hours}: closed today (trading holiday)"
    except Exception:
        pass
    is_open = start <= now.strftime("%H:%M") < end
    return is_open, f"{hours}: {'open now' if is_open else 'closed now'}"


def _value_results_gap(p: dict, live: dict) -> None:
    """An open RESULTS_GAP position, 'if sold now' with its strategy's own Upstox cost model: results_gap = shares bought intraday (MIS,
    margin = cost / Upstox leverage); earnings_drift (same account since 2026-10-29) = delivery, the full cost is blocked."""
    from markets.equity.strategies.tf_daily.earnings_drift import strategy as ED
    from markets.equity.strategies.tf_intraday.results_gap import strategy as RG
    from markets.equity.strategies.tf_daily.momentum_12_1 import strategy as MO
    mom = p.get("strategy") == MO.NAME                             # 2026-12-04: momentum holdings are cash swings too, not day trades
    swing = mom or p.get("strategy") == ED.NAME
    try:                                                           # margin = what Upstox blocks for THIS stock (1x stocks: everything)
        st = json.loads(p.get("state") or "{}")
        lev = 1.0 if swing else max(1.0, float(st.get("upstox_leverage") or 5.0))
    except (ValueError, TypeError):
        st, lev = {}, 1.0 if swing else 5.0
    p.pop("state", None)
    q = live.get(p.get("instrument_key")) or {}
    price = q.get("ltp")
    size = (f"{int(p['qty'])} shares · kept while in the month's top 20" if mom          # the buy date is in the Since column (2026-12-10)
            else f"{int(p['qty'])} shares · sold after {ED.HOLD_DAYS} trading days" if swing
            else f"{int(p['qty'])} shares · sold at 15:20 today")
    p.update(market="equity", lot_size=1, units=p["qty"], size_text=size, price_now=price, prev_close=q.get("prev_close"),
             price_source="live" if price else None, price_time=q.get("trade_time"), bid=q.get("bid"), ask=q.get("ask"),
             checked_at=datetime.now(IST).isoformat(timespec="seconds") if q else None, margin_used=round(p["entry_price"] * p["qty"] / lev, 2), risk_to_stop=None)
    p.pop("instrument_key", None)
    if price is None:
        p.update(profit_now=None, fees_if_sold=None, net_if_sold=None, move_pct=None); return
    c = (ED.delivery_costs if swing else RG.costs)(p["entry_price"], price, int(p["qty"]))
    gross = (price - p["entry_price"]) * p["qty"]
    p.update(profit_now=round(gross, 2), net_if_sold=round(gross - c["total"], 2), fees_if_sold=c["total"], move_pct=round((price / p["entry_price"] - 1) * 100, 3))


def _read_state(name: str, state_dir=None) -> dict:
    from core.paths import DB_DIR
    try:
        return json.loads(((state_dir or DB_DIR) / name).read_text())
    except (OSError, ValueError):
        return {}


def _health(breadth) -> str:
    return f"market health {breadth:.0f}% of the 200 most-traded stocks above their 50-day average (needs 50%)"


def today_plan(account: str, now: datetime | None = None, state_dir=None) -> list[str]:
    """Plain sentences for the account page's "Today" box: what the engine decided this morning and WHY (2026-11-18), read from the
    engines' own state files. [] when there is nothing from today (weekend, before the morning run)."""
    today = str((now or datetime.now(IST)).date())
    out: list[str] = []
    if account == "RESULTS_GAP":
        rg = _read_state("results_gap_state.json", state_dir)
        chk = rg.get("last_check") or {}
        if rg.get("entry_date") == today or rg.get("entered_on") == today:
            n, sig = chk.get("candidates"), chk.get("signals") or []
            if chk.get("market_gap") is None:
                out.append("Results gap: no usable prices at 09:30, so no stock could be checked.")
            elif sig:
                out.append("Results gap: bought " + ", ".join(str(x.get("symbol", x)) if isinstance(x, dict) else str(x) for x in sig) + " at 09:30, sold at 15:20.")
            else:
                out.append(f"Results gap: {n or 0} liquid stock(s) had results; none opened 7%+ above the market and kept rising, so no buy.")
        ed = _read_state("earnings_drift_state.json", state_dir)
        if ed.get("day") == today:
            b = ed.get("breadth")
            if ed.get("fresh") is False:
                out.append("Earnings drift: price data not up to date, no new buys today.")
            elif b is not None and b < 50:
                out.append(f"Earnings drift: no new buys, {_health(b)}.")
            elif ed.get("buy"):
                out.append("Earnings drift: buying at the open " + ", ".join(ed["buy"]) + ".")
            else:
                out.append("Earnings drift: no stock beat the market by 4%+ on 2x volume after results, so no buy.")
        mo = _read_state("momentum_state.json", state_dir)              # 2026-11-22: momentum (75% of the account since 2026-11-23)
        if mo.get("day") == today:
            if mo.get("fresh") is False:
                out.append("Momentum: price data not up to date, no orders today.")
            elif mo.get("due"):
                n = len(mo.get("sell") or {})
                out.append("Momentum (75% of the account): monthly refresh at the open -- top 20 by 12-month return: "
                           + (", ".join(mo.get("targets") or []) or "none") + (f". Selling {n} that dropped out." if n else "."))
            elif mo.get("buy"):
                out.append("Momentum: buying the rest of this month's top 20 at the open as cash frees up: " + ", ".join(mo["buy"]) + ".")
            else:
                out.append("Momentum: holding this month's top 20; the next refresh is the first session of next month.")
    return out


def backtest_check(account: str, path=None) -> dict | None:
    """The nightly paper-vs-backtest result for this account (engine/paper_vs_backtest.py), trimmed for the page; None if not run yet."""
    from engine.paper_vs_backtest import OUT
    try:
        res = json.loads((path or OUT).read_text())
        r = res["accounts"][account]
    except (OSError, ValueError, KeyError):
        return None
    if "expected" not in r:
        return {"as_of": res.get("as_of"), "note": r.get("note") or r.get("error")}
    return {"as_of": res.get("as_of"), "start": r["start"], "expected": r["expected"], "matched": len(r["matched"]),
            "only_paper": r["only_paper"][-10:], "only_backtest": r["only_backtest"][-10:], "avg_fill_gap_pct": r.get("avg_fill_gap_pct")}


def _safe(fn):
    try:
        return fn()
    except Exception:                                               # the Desk must load even if a status file is odd
        return None


def alerts(cache=None, db_dir=None) -> dict:
    """Telegram status for the Desk (2026-12-11): problems the engine monitor has open now (and since when), the last messages sent."""
    from core.atomic_io import read_json
    from core.paths import CACHE_DIR, DB_DIR
    from services.utils import telegram as TG
    problems = read_json((db_dir or DB_DIR) / "engine_monitor_state.json")
    recent = (read_json((cache or CACHE_DIR) / "telegram_log.json").get("items") or [])[-8:][::-1]
    return {"on": TG.ENABLED, "problems": [{"key": k, "since": v} for k, v in problems.items()], "recent": recent}


def _expected_now(vs: dict | None) -> dict | None:
    """The backtest's account value on its last checked day, for the Desk's paper-vs-backtest line (2026-12-10)."""
    exp = (vs or {}).get("expected") or {}
    if not exp:
        return None
    day = max(exp)
    return {"day": day, "value": round(float(exp[day]), 2)}


def _value_crypto(p: dict, live: dict) -> None:
    """An open crypto position in USD, profit in rupees at the USD/INR reference rate, 'if sold now'."""
    from engine.crypto_dip_reversal import fetch_live_prices
    st = json.loads(p.get("state") or "{}")
    q = live.get("crypto") or live.setdefault("crypto", fetch_live_prices())
    price, fx = q.get("prices", {}).get(p["symbol"]), q.get("usdtinr")      # no invented rate: no FX means no rupee valuation
    size = f"{p['direction']} · stop {p.get('current_stop', 0):,.4g}"
    p.update(market="crypto", lot_size=1, units=p["qty"], size_text=f"{p['qty']:g} {p['symbol']} · {size}", price_now=price,
             price_source="live" if price else None, price_time=q.get("timestamp"), bid=None, ask=None, checked_at=q.get("timestamp"),
             margin_used=float(st.get("margin_inr") or 0.0), risk_to_stop=None)
    p.pop("state", None); p.pop("instrument_key", None)
    if not (price and fx):
        p.update(profit_now=None, fees_if_sold=None, net_if_sold=None, move_pct=None); return
    entry = float(p["entry_price"])
    qty = float(p["qty"])
    d = 1 if p["direction"] == "long" else -1
    gross = (price - entry) * qty * d * fx
    from markets.crypto.strategies.tf_5min.dip_reversal import strategy as DR   # same (taker + slippage) a side the engine books on a
    fee = entry * qty * 2 * (DR.TAKER + DR.SLIP.get(p["symbol"], 0.00015)) * fx   # market exit (2026-10-29); funding only known at the close
    net = gross - fee
    p.update(profit_now=round(gross, 2), net_if_sold=round(net, 2), fees_if_sold=round(fee, 2), move_pct=round((price / entry - 1) * 100 * d, 3),
             pretax_if_sold=round(net, 2))


def _deposits(con, account: str) -> list:
    """[[time, amount]] the user added; the account chart counts each from its own time (2026-12-04; full time since 2026-12-11:
    a top-up at 18:49 must not count in that day's 15:26 snapshot)."""
    try:
        return [[str(r[0]), float(r[1])] for r in con.execute("SELECT at, amount FROM deposits WHERE account_id = ? ORDER BY at, id", (account,))]
    except Exception:                                             # an older DB without the table
        return []


def _next_session(d: date, holidays) -> date:
    d += timedelta(days=1)
    while d.weekday() >= 5 or d in holidays:
        d += timedelta(days=1)
    return d


def sell_plan(p: dict, today: date, holidays) -> dict | None:
    """When and why an equity holding will be sold, by its strategy's own rule (2026-12-12, account page)."""
    strat = p.get("strategy")
    if strat == "earnings_drift":
        from engine.earnings_drift import _entry_day
        from markets.equity.strategies.tf_daily.earnings_drift.strategy import HOLD_DAYS
        d = _entry_day(p)
        for _ in range(HOLD_DAYS):
            d = _next_session(d, holidays)
        return {"date": str(d), "why": f"earnings drift: sold at the open after {HOLD_DAYS} trading days"}
    if strat == "momentum_12_1":
        first = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        return {"date": str(_next_session(first - timedelta(days=1), holidays)),
                "why": "momentum: monthly check -- sold only if it drops out of the top 20"}
    if strat == "results_gap":
        return {"date": str(today), "why": "results gap: sold at 15:20 today, or at a 10% fall"}
    return None


def paper_summary(account: str = "CRYPTO_DIP_REVERSAL") -> dict:
    """A paper-trading account, read-only (SQLite opened mode=ro). Open positions are valued at the live Upstox price (else the last close)."""
    import sqlite3
    from core.paths import DB_DIR
    path = DB_DIR / "paper_trading.db"
    if not path.exists():
        return {"available": False}
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        if account not in dict(PAPER_ACCOUNTS + DEMO_ACCOUNTS):
            account = "CRYPTO_DIP_REVERSAL"
        tabs = []
        for aid, label in PAPER_ACCOUNTS:                         # the Binance demo account has its own tab, not a pill here
            r = con.execute("SELECT initial_capital, current_capital FROM accounts WHERE account_id = ?", (aid,)).fetchone()
            n = con.execute("SELECT COUNT(*) FROM positions WHERE account_id = ? AND status = 'OPEN'", (aid,)).fetchone()[0]
            if r:
                mo, mtext = market_status(aid)
                tabs.append({"id": aid, "label": label, "strategies": ACCOUNT_STRATEGIES.get(aid, ""), "start": r[0], "booked": r[1], "open": n,
                             "market_open": mo, "market_text": mtext})
        acc = con.execute("SELECT * FROM accounts WHERE account_id = ?", (account,)).fetchone()
        pos = [dict(r) for r in con.execute("SELECT symbol, direction, qty, entry_price, current_stop, best_price, entry_time, strategy, instrument_key, state FROM positions "
                                              "WHERE account_id = ? AND status = 'OPEN' ORDER BY entry_time", (account,))]
        trades = [dict(r) for r in con.execute("SELECT symbol, direction, qty, entry_price, exit_price, entry_dt, exit_dt, exit_reason, gross_pnl, total_friction, net_pnl, strategy "
                                                 "FROM trades WHERE account_id = ? ORDER BY exit_dt DESC LIMIT 500", (account,))]
        snaps = [dict(r) for r in con.execute("SELECT date, MAX(timestamp) AS ts, current_capital, open_pnl FROM portfolio_snapshots WHERE account_id = ? "
                                                "GROUP BY date ORDER BY date", (account,))]
        deposits = _deposits(con, account)
        try:                                                      # the money in / out ledger (2026-12-10), oldest first
            ledger = [{"at": r[0], "amount": float(r[1]), "note": r[2] or ""} for r in
                      con.execute("SELECT at, amount, note FROM deposits WHERE account_id = ? ORDER BY at, id", (account,))]
        except Exception:
            ledger = []
    finally:
        con.close()
    live = {} if account in ("CRYPTO_CALM", "CRYPTO_DIP_REVERSAL", "BINANCE_DEMO") else _live_prices([p["instrument_key"] for p in pos if p.get("instrument_key")])   # crypto: Delta Exchange India prices
    value = {"RESULTS_GAP": _value_results_gap, "CRYPTO_CALM": _value_crypto, "CRYPTO_DIP_REVERSAL": _value_crypto, "BINANCE_DEMO": _value_crypto}[account]
    for p in pos:
        value(p, live)
    if account == "RESULTS_GAP":
        try:
            from services.utils.market_holidays import get_trading_holidays
            hol = get_trading_holidays()
        except Exception:                                         # the page must not break: weekdays only
            hol = set()
        for p in pos:
            p["sell_plan"] = sell_plan(p, datetime.now(IST).date(), hol)
    if acc:
        acc = dict(acc)
        acc["margin_used"] = round(sum(p["margin_used"] for p in pos), 2)
        acc["free_cash"] = round(acc["current_capital"] - acc["margin_used"], 2)
        if account in ("CRYPTO_CALM", "CRYPTO_DIP_REVERSAL", "BINANCE_DEMO"):
            open_pnl = sum(p.get("net_if_sold") or 0 for p in pos)
            acc["pretax_value"] = round(acc["current_capital"] + open_pnl, 2)
    try:                                                          # engine alive? (same checks as the Telegram monitor)
        from engine.engine_monitor import engine_status
        engine = engine_status(account)
    except Exception as e:                                        # a status probe must never break the page
        engine = {"ok": None, "text": f"engine status unavailable ({type(e).__name__})"}
    try:
        plan = today_plan(account)
    except Exception:                                             # the "Today" box must never break the page
        traceback.print_exc(); plan = []
    vs = backtest_check(account)
    return {"available": True, "account_id": account, "accounts": tabs, "account": acc, "positions": pos, "trades": trades, "equity": snaps, "deposits": deposits, "ledger": ledger, "engine": engine, "plan": plan, "vs_backtest": vs,
            "stats": {"closed": len(trades), "wins": sum(1 for t in trades if (t["net_pnl"] or 0) > 0), "net": round(sum(t["net_pnl"] or 0 for t in trades)),
                      "fees": round(sum(t["total_friction"] or 0 for t in trades))}}


def _today_part(p: dict, today: str, crypto: bool) -> float:
    """One open position's share of today's profit (2026-10-30): opened today -> its profit since entry; opened earlier -> only today's
    move, (price now - yesterday's close) x units, 0 when yesterday's close is unknown. Crypto has no daily close and holds trades at most
    24 h, so it keeps the profit since entry. No trade yet today (weekend, holiday, before 09:15) -> 0: Upstox's net_change then still
    holds the last session's move (2026-12-06)."""
    if crypto or str(p.get("entry_time") or today)[:10] >= today:
        return float(p.get("profit_now") or 0)
    if str(p.get("price_time") or today)[:10] < today:
        return 0.0
    px, prev = p.get("price_now"), p.get("prev_close")
    if px is None or prev is None:
        return 0.0
    return (px - prev) * float(p.get("units") or 0) * (1 if p.get("direction", "long") == "long" else -1)


def _recent_differ(vs: dict | None, now: datetime, days: int = 5) -> list[dict]:
    """Paper-vs-backtest differences of the last `days` days, for the Desk's "Needs attention" line (older, explained ones stay on the
    account page only -- e.g. DOT/ADA bought before they were dropped)."""
    since = str((now - timedelta(days=days)).date())
    return [{"sym": x["sym"], "day": x["day"], "side": side} for side in ("only_paper", "only_backtest")
            for x in ((vs or {}).get(side) or []) if str(x.get("day", "")) >= since]


def overview(now: datetime | None = None, summary=None) -> dict:
    """Every paper account at once, for the Today page. value = booked money + open profit (unpriced positions count 0);
    today_pnl = profit after fees of trades sold today (IST) + each open position's part of today (_today_part).
    One account failing never hides the others."""
    now = now or datetime.now(IST)
    summary = summary or paper_summary
    today = now.date().isoformat()
    accounts, recent = [], []
    for aid, label in PAPER_ACCOUNTS:
        try:
            s = summary(aid)
        except Exception as e:                                     # a locked DB or a broker hiccup: show the account as unavailable
            accounts.append({"id": aid, "label": label, "strategy": ACCOUNT_STRATEGIES.get(aid, ""), "error": f"unavailable ({type(e).__name__})"})
            continue
        acc, pos = s.get("account") or {}, s.get("positions") or []
        tab = next((t for t in s.get("accounts") or [] if t["id"] == aid), {})
        open_pnl = round(sum(p.get("profit_now") or 0 for p in pos), 2)
        booked = float(acc.get("current_capital") or 0)
        sold_today = sum(t.get("net_pnl") or 0 for t in s.get("trades") or [] if str(t.get("exit_dt") or "")[:10] == today)
        open_today = sum(_today_part(p, today, aid.startswith("CRYPTO")) for p in pos)
        accounts.append({"id": aid, "label": label, "strategy": ACCOUNT_STRATEGIES.get(aid, ""), "start": float(acc.get("initial_capital") or 0),
                         "booked": booked, "open_pnl": open_pnl, "value": round(booked + open_pnl, 2), "today_pnl": round(sold_today + open_today, 2),
                         "open_count": len(pos), "unpriced": sum(1 for p in pos if p.get("profit_now") is None),
                         "open": [{"symbol": p["symbol"], "qty": p.get("qty"), "profit_now": p.get("profit_now"), "move_pct": p.get("move_pct")} for p in pos],
                         "engine": s.get("engine") or {}, "market_open": tab.get("market_open"), "market_text": tab.get("market_text"),
                         "differ": _recent_differ(s.get("vs_backtest"), now), "expected": _expected_now(s.get("vs_backtest"))})
        recent += [t | {"account": aid, "account_label": label} for t in (s.get("trades") or [])[:12]]
    ok = [a for a in accounts if "error" not in a]
    totals = {"start": round(sum(a["start"] for a in ok), 2), "value": round(sum(a["value"] for a in ok), 2),
              "today_pnl": round(sum(a["today_pnl"] for a in ok), 2), "open_count": sum(a["open_count"] for a in ok)}
    recent.sort(key=lambda t: str(t.get("exit_dt") or ""), reverse=True)
    try:                                                          # one person's income tax across both accounts (engine/tax_estimate.py)
        from engine import tax_estimate as TE
        tax = TE.desk(now.date())
    except Exception:                                             # the Desk must never break on it
        traceback.print_exc(); tax = None
    return {"as_of": now.isoformat(timespec="seconds"), "accounts": accounts, "totals": totals, "recent": recent[:12], "tax": tax, "alerts": _safe(alerts)}


def run_strategy(market: str, strategy: str, p: dict, progress=lambda i, n: None) -> dict:
    """One backtest with validated params `p`, in the website's replay shape (days, equity, events, ...). Shared by the Backtest page
    (work) and the nightly paper-vs-backtest check (engine/paper_vs_backtest.py). Raises BacktestError."""
    if p.get("parts"):                                 # several strategies as one account (engine/combined_backtest.py)
        from engine import combined_backtest as CB
        return CB.run(p, run_strategy, progress)
    if market == "crypto":
        from markets.crypto.strategies.tf_5min.dip_reversal import strategy as dr
        try:
            return dr.web_backtest(p["capital"], p["start"], p["end"], symbols=p.get("symbols"), leverage=p.get("leverage", 3.0),
                                            risk_pct=(p["risk_pct"] / 100 if "risk_pct" in p else None), progress=progress)
        except ValueError as e:
            raise BacktestError(str(e))
    elif strategy == "results_gap":                    # equity intraday: its own backtest over the cached 5-minute summary
        from markets.equity.strategies.tf_intraday.results_gap import strategy as rg
        try:
            return rg.backtest(p["capital"], p["start"], p["end"], leverage=p["leverage"], progress=progress)
        except ValueError as e:
            raise BacktestError(str(e))
    elif strategy == "earnings_drift":                 # equity swing: ranks the day's 200 most-traded NSE stocks itself
        from markets.equity.strategies.tf_daily.earnings_drift import strategy as ed
        try:
            return ed.web_backtest(p["capital"], p["start"], p["end"], slippage_bp=p["slippage_bp"], progress=progress)
        except ValueError as e:
            raise BacktestError(str(e))
    elif strategy == "momentum_12_1":                  # equity swing, in RESULTS_GAP since 2026-11-22
        from markets.equity.strategies.tf_daily.momentum_12_1 import strategy as mo
        try:
            return mo.web_backtest(p["capital"], p["start"], p["end"], slippage_bp=p["slippage_bp"])
        except ValueError as e:
            raise BacktestError(str(e))
    else:
        raise BacktestError(f"No backtest for {market}/{strategy}")


def work(run: dict) -> None:
    global _running
    try:
        run["status"] = "running"
        save(run)
        p = run["params"]
        def progress(i, n):
            run["progress"] = round(i / n * 100)
        run["result"] = run_strategy(run["market"], run["strategy"], p, progress)
        from engine import backtest_tax                                    # income tax as per law, after the pre-tax run
        backtest_tax.apply(run["result"], run["market"], run.get("strategies") or [run["strategy"]], p)
        try:                                                             # the strategy's own lines / RSI band / results days for the chart
            from engine.chart_overlays import overlays
            if run["market"] != "crypto":                             # calm_coins brings its own volatility band
                run["result"]["overlays"] = {k: v for n in run.get("strategies") or [run["strategy"]]
                                             for k, v in overlays(n, run["market"], run["result"]).items()}
        except Exception:
            traceback.print_exc()
        run["status"] = "done"
    except BacktestError as e:
        run["status"], run["error"] = "failed", str(e)
    except Exception as e:                                           # a bug in someone's strategy must not kill the service
        traceback.print_exc()
        run["status"], run["error"] = "failed", f"{type(e).__name__}: {e}"
    run["progress"] = 100
    run.pop("partial", None)
    save(run)                                                        # every result is kept (no auto-delete: 2026-10-30 audit)
    with _lock:
        _running = None


def start(body: dict) -> dict:
    global _running
    spec = validate(body)
    with _lock:
        if _running is not None:
            raise RuntimeError(f"Another backtest is still running ({_running['strategy']}, {_running.get('progress', 0)}% done). Wait for it to finish; the New backtest page shows it live.")
        run = {"id": uuid.uuid4().hex[:12], "status": "queued", "created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "progress": 0, **spec,
               "label": str(body.get("label") or "").strip()[:60]}
        _running = run
    save(run)
    threading.Thread(target=work, args=(run,), daemon=True).start()
    return run


def _json_safe(o):
    """JSON has no Infinity / NaN (a browser's JSON.parse rejects the whole response): send them as text. A run with no losing trade has an
    infinite profit factor -- this froze the New backtest page on "Running" (2026-10-15); the page already shows "Infinity" as "no losers"."""
    if isinstance(o, float) and not math.isfinite(o):
        return "Infinity" if o > 0 else "-Infinity" if o < 0 else None
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    return o


class Handler(BaseHTTPRequestHandler):
    server_version = "hft-backtest"
    def _send(self, status: int, payload) -> None:
        body = json.dumps(_json_safe(payload), default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):                # the browser left before the answer: nothing to do (2026-10-29)
            pass

    def do_GET(self) -> None:                                      # noqa: N802
        path = urlparse(self.path).path.rstrip("/")
        if path == "/api/strategies":
            return self._send(200, catalog())
        if path == "/api/backtests":
            return self._send(200, summaries())
        if path == "/api/paper":
            try:
                from urllib.parse import parse_qs
                acct = (parse_qs(urlparse(self.path).query).get("account") or ["CRYPTO_DIP_REVERSAL"])[0]
                return self._send(200, paper_summary(acct))
            except Exception as e:                                       # a locked or half-written DB must not break the page
                return self._send(HTTPStatus.SERVICE_UNAVAILABLE, {"error": f"paper account unavailable: {type(e).__name__}"})
        if path == "/api/overview":
            return self._send(200, overview())
        if path == "/api/binance-demo":                                 # Binance demo mirror of the crypto book (2026-12-11)
            try:
                from services.broker import binance_broker
                return self._send(200, binance_broker.status())
            except Exception as e:
                return self._send(HTTPStatus.SERVICE_UNAVAILABLE, {"error": f"Binance demo unavailable: {type(e).__name__}"})
        m = re.fullmatch(r"/api/backtests/([0-9a-f]{12})", path)
        if m:
            live = _running if _running and _running["id"] == m.group(1) else None
            if live:                                           # running now: progress and the partial result so far (trades, candles, equity)
                return self._send(200, {k: v for k, v in live.items() if k != "partial"} | {"result": live.get("partial")})
            run = load(m.group(1))
            if run:
                return self._send(200, run)
        self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:                                     # noqa: N802
        if urlparse(self.path).path.rstrip("/") == "/api/paper/reset":   # reset ONE paper account (backup first; must type its name)
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 2000)) or b"{}")
            except ValueError:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": "bad JSON"})
            from engine.account_reset import ResetError, reset_account
            try:
                return self._send(200, reset_account(str(body.get("account") or ""), str(body.get("confirm") or "")))
            except ResetError as e:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": str(e)})
        if urlparse(self.path).path.rstrip("/") == "/api/paper/money":   # add / withdraw money (backup first, under the account lock)
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 2000)) or b"{}")
            except ValueError:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": "bad JSON"})
            from engine.account_money import move_money
            try:
                return self._send(200, move_money(str(body.get("account") or ""), str(body.get("kind") or ""), body.get("amount"), body.get("note") or ""))
            except (ValueError, TimeoutError) as e:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": str(e)})
        if urlparse(self.path).path.rstrip("/") == "/api/tax/settings":   # the Desk's income-tax settings (2026-12-10)
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 2000)) or b"{}")
                from engine import tax_estimate as TE
                TE.save_settings(body if isinstance(body, dict) else {})
            except ValueError as e:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            return self._send(200, TE.desk(datetime.now(IST).date()))
        m = re.fullmatch(r"/api/backtests/([0-9a-f]{12})/label", urlparse(self.path).path.rstrip("/"))
        if m:
            run = load(m.group(1))
            if not run:
                return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 2000)) or b"{}")
            except ValueError:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": "bad JSON"})
            run["label"] = str(body.get("label") or "").strip()[:60]
            save(run)
            return self._send(200, {"id": run["id"], "label": run["label"]})
        if urlparse(self.path).path.rstrip("/") != "/api/backtests":
            return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
        who = self.headers.get("X-Real-IP") or self.client_address[0]
        now = time.time()
        if len(_last_start) > MAX_TRACKED_ADDRESSES:                 # a public port sees many addresses; do not grow without bound
            for k in [k for k, t in _last_start.items() if now - t > 3600]:
                del _last_start[k]
        if now - _last_start.get(who, 0) < COOLDOWN_S:
            return self._send(HTTPStatus.TOO_MANY_REQUESTS, {"error": "Please wait a few seconds before starting another backtest"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size > 20_000:
                raise ValueError("Request too large")
            run = start(json.loads(self.rfile.read(size) or b"{}"))
        except RuntimeError as e:
            return self._send(HTTPStatus.TOO_MANY_REQUESTS, {"error": str(e)})
        except (ValueError, TypeError) as e:
            return self._send(HTTPStatus.BAD_REQUEST, {"error": str(e)})
        _last_start[who] = now
        self._send(HTTPStatus.ACCEPTED, {"id": run["id"], "status": run["status"]})

    def do_DELETE(self) -> None:                                   # noqa: N802
        path = urlparse(self.path).path.rstrip("/")
        running = _running["id"] if _running else None
        if path == "/api/backtests":
            gone = 0
            for f in list(RUNS_DIR.glob("*.json")) if RUNS_DIR.exists() else []:
                if f.stem != running:
                    f.unlink(missing_ok=True)
                    gone += 1
            return self._send(200, {"deleted": gone})
        m = re.fullmatch(r"/api/backtests/([0-9a-f]{12})", path)
        if not m:
            return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
        if m.group(1) == running:
            return self._send(HTTPStatus.CONFLICT, {"error": "That backtest is still running"})
        f = RUNS_DIR / f"{m.group(1)}.json"
        if not f.exists():
            return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
        f.unlink()
        self._send(200, {"deleted": 1})

    do_PUT = do_PATCH = lambda self: self._send(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method not allowed"})

    def log_message(self, fmt, *args) -> None:                     # quiet
        pass


def fail_orphans() -> None:
    """A run still marked queued/running when the service starts was killed by a restart: mark it failed so nothing shows it as running."""
    for f in RUNS_DIR.glob("*.json") if RUNS_DIR.exists() else []:
        try:
            r = json.loads(f.read_text())
        except ValueError:
            continue
        if r.get("status") in ("queued", "running"):
            r["status"], r["error"] = "failed", "Interrupted by a server restart"
            save(r)


def snapshot_open(summary=None, db=None) -> dict:
    """Nightly (2026-12-11): each account's open-trade profit, priced as on the account page, onto its newest snapshot, so the account
    chart can show booked + open. An account with an unpriced position is skipped (a wrong 0 is worse than a gap)."""
    from core.paths import DB_DIR
    from engine.database import TradingDB
    summary, db, out = summary or paper_summary, db or TradingDB(DB_DIR / "paper_trading.db"), {}
    for aid, _ in PAPER_ACCOUNTS + DEMO_ACCOUNTS:
        try:
            pos = summary(aid).get("positions") or []
        except Exception as e:
            out[aid] = f"skipped ({type(e).__name__})"; continue
        if any(p.get("profit_now") is None for p in pos):
            out[aid] = "skipped (a position has no price)"; continue
        v = sum(p["profit_now"] for p in pos)
        out[aid] = round(v, 2) if db.set_latest_open_pnl(aid, v) else "no snapshot yet"
    return out


def main() -> int:
    from dotenv import load_dotenv
    load_dotenv(BACKEND_ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("BACKTEST_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("BACKTEST_PORT", "8000")))
    ap.add_argument("--snapshot-open", action="store_true", help="save each account's open-trade profit on its newest snapshot, then exit")
    args = ap.parse_args()
    if args.snapshot_open:
        print(snapshot_open())
        return 0
    fail_orphans()

    def _warm_crypto_cache():                   # load_5m_data (12 coins, full history) takes ~20s cold; a backtest's progress stays
        try:                                     # at 0% the whole time -- load it once here so the first real request is already warm
            from markets.crypto.strategies.tf_5min.dip_reversal import strategy as dr
            dr.load_5m_data(list(dr.COINS))
        except Exception:
            traceback.print_exc()
    threading.Thread(target=_warm_crypto_cache, daemon=True).start()

    print(f"backtest api on http://{args.host}:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
