"""services/broker/binance_broker.py -- Binance USDS-M futures DEMO account: mirror the crypto paper book with real demo orders.

Demo ONLY: HOST is demo-fapi.binance.com (fake money); there is deliberately no live host in this file. Keys:
BINANCE_DEMO_API_KEY / BINANCE_DEMO_API_SECRET; switch: BINANCE_DEMO_ORDERS=true (off by default). Added 2026-12-11 (user's ok:
Delta's demo gives too little margin, Binance's demo has 5,000 USDT).

Paper trading is untouched: after each crypto run, `sync(state)` makes the demo account hold the same coins and quantities as the
paper book (market orders for the difference), so a missed or failed run heals itself on the next one. Every order is appended to
var/logs/binance_demo_orders.jsonl to compare real demo fills with paper prices.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import requests

from core.paths import CACHE_DIR, LOG_DIR

HOST = "https://demo-fapi.binance.com"      # demo ONLY -- USDS-M perpetual FUTURES, never spot
LEVERAGE = 3                                  # = the paper engine's MAX_LEVERAGE, set on each coin before a buy
BUDGET_INR = 100_000.0                        # user (2026-12-11): use only Rs1L of the demo's 5,000 USDT as margin (BINANCE_DEMO_BUDGET_INR)
LOG = LOG_DIR / "binance_demo_orders.jsonl"


def enabled() -> bool:
    return str(os.environ.get("BINANCE_DEMO_ORDERS", "false")).lower() in ("1", "true", "yes")


class BinanceDemo:
    def __init__(self):
        self.key = os.environ.get("BINANCE_DEMO_API_KEY", "")
        self.secret = os.environ.get("BINANCE_DEMO_API_SECRET", "")
        if not self.key or not self.secret:
            raise RuntimeError("BINANCE_DEMO_API_KEY / BINANCE_DEMO_API_SECRET not set in .env")

    def _req(self, method: str, path: str, params: dict | None = None, signed: bool = True):
        p = dict(params or {})
        if signed:
            p |= {"timestamp": int(time.time() * 1000), "recvWindow": 10000}
            q = urlencode(p)
            p["signature"] = hmac.new(self.secret.encode(), q.encode(), hashlib.sha256).hexdigest()
        r = requests.request(method, HOST + path, params=p, headers={"X-MBX-APIKEY": self.key}, timeout=15)
        if r.status_code != 200:
            raise RuntimeError(f"Binance demo {method} {path}: {r.status_code} {r.text[:200]}")
        return r.json()

    def usdt(self) -> float:
        return next((float(b["balance"]) for b in self._req("GET", "/fapi/v2/balance") if b["asset"] == "USDT"), 0.0)

    def positions(self) -> dict[str, float]:
        """{coin: signed qty} for every open USDT-perp position."""
        return {p["symbol"][:-4]: float(p["positionAmt"]) for p in self._req("GET", "/fapi/v2/positionRisk")
                if p["symbol"].endswith("USDT") and float(p["positionAmt"]) != 0}

    def rules(self) -> dict[str, dict]:
        """{coin: {step, min_qty, min_notional}} from exchangeInfo (MARKET_LOT_SIZE wins over LOT_SIZE for market orders)."""
        out = {}
        for s in self._req("GET", "/fapi/v1/exchangeInfo", signed=False)["symbols"]:
            if s.get("quoteAsset") != "USDT" or s.get("contractType") != "PERPETUAL":
                continue
            f = {x["filterType"]: x for x in s["filters"]}
            lot = f.get("MARKET_LOT_SIZE") or f.get("LOT_SIZE") or {}
            out[s["baseAsset"]] = {"step": float(lot.get("stepSize", 0) or f["LOT_SIZE"]["stepSize"]),
                                   "min_qty": float(lot.get("minQty", 0)), "min_notional": float(f.get("MIN_NOTIONAL", {}).get("notional", 0))}
        return out

    def set_leverage(self, coin: str, lev: int = LEVERAGE) -> None:
        self._req("POST", "/fapi/v1/leverage", {"symbol": f"{coin}USDT", "leverage": lev})

    def market(self, coin: str, side: str, qty: float, reduce_only: bool) -> dict:
        p = {"symbol": f"{coin}USDT", "side": side.upper(), "type": "MARKET", "quantity": f"{qty:.8f}".rstrip("0").rstrip("."),
             "newOrderRespType": "RESULT"}
        if reduce_only:
            p["reduceOnly"] = "true"
        r = self._req("POST", "/fapi/v1/order", p)
        for _ in range(5):          # the demo answers before the fill (avgPrice "0", seen 2026-12-11): ask for the order until it has a price
            if float(r.get("avgPrice") or 0) > 0:
                break
            time.sleep(0.4)
            r = self._req("GET", "/fapi/v1/order", {"symbol": p["symbol"], "orderId": r["orderId"]})
        return r


def round_step(qty: float, step: float) -> float:
    """Down to a whole number of steps (never more than asked)."""
    return math.floor(qty / step + 1e-9) * step if step > 0 else qty


def plan(target: dict[str, float], held: dict[str, float], rules: dict, prices: dict[str, float]) -> list[tuple[str, str, float, bool]]:
    """Orders (coin, side, qty, reduce_only) that make `held` match `target` (long-only book). Coins Binance doesn't list are skipped;
    a buy below the coin's minimum size / notional is skipped; a sale always closes what is held."""
    orders = []
    for coin in sorted(set(target) | set(held)):
        r = rules.get(coin)
        if not r:
            continue
        diff = round_step(target.get(coin, 0.0), r["step"]) - held.get(coin, 0.0)
        if diff > 0:
            q = round_step(diff, r["step"])
            if q >= r["min_qty"] and q * prices.get(coin, 0) >= r["min_notional"] and q > 0:
                orders.append((coin, "buy", q, False))
        elif diff < 0:
            q = round_step(-diff, r["step"]) or -diff
            orders.append((coin, "sell", q, True))
    return orders


def sync(state: dict, broker: BinanceDemo | None = None, log=LOG, fx: float | None = None) -> list[str]:
    """Mirror the paper book (state['open_positions'][coin]['qty'], ['entry_price']) on the demo account, at LEVERAGE, never using more
    than BUDGET_INR of margin (a buy that would go over is skipped and logged). Returns plain-text lines."""
    b = broker or BinanceDemo()
    book = state.get("open_positions") or {}
    target = {c: float(p["qty"]) for c, p in book.items()}
    prices = {c: float(p.get("entry_price") or 0) for c, p in book.items()}
    held = b.positions()
    budget_usd = float(os.environ.get("BINANCE_DEMO_BUDGET_INR") or BUDGET_INR) / (fx or 92.5)
    used = sum(abs(q) * prices.get(c, 0) for c, q in held.items()) / LEVERAGE
    lines = []
    for coin, side, qty, ro in plan(target, held, b.rules(), prices):
        need = qty * prices.get(coin, 0) / LEVERAGE
        if side == "buy" and used + need > budget_usd:
            res, px = {"error": f"skipped: margin {used + need:,.0f} USDT would pass the Rs1L budget ({budget_usd:,.0f} USDT)"}, 0.0
            lines.append(f"Binance demo: {coin} buy skipped -- over the Rs1L margin budget")
        else:
            try:
                if side == "buy":
                    b.set_leverage(coin)
                res = b.market(coin, side, qty, ro)
                px = float(res.get("avgPrice") or 0)
                used += need if side == "buy" else 0
                lines.append(f"Binance demo: {side} {qty:g} {coin} at {px:g}")
            except Exception as e:                       # one bad order must not stop the others
                res, px = {"error": str(e)[:200]}, 0.0
                lines.append(f"Binance demo: {side} {qty:g} {coin} FAILED -- {str(e)[:120]}")
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "coin": coin, "side": side, "qty": qty,
                                "fill": px, "paper_px": prices.get(coin), "order_id": res.get("orderId"), "error": res.get("error")}) + "\n")
    return lines

def round_trips(orders: list[dict]) -> list[dict]:
    """Pair the mirror's filled orders (oldest first) into finished trades: a buy opens a coin, the next sell closes it."""
    open_, out = {}, []
    for o in orders:
        if o.get("error") or not o.get("fill"):
            continue
        c = o["coin"]
        if o["side"] == "buy":
            p = open_.setdefault(c, {"coin": c, "bought": o["at"], "qty": 0.0, "cost": 0.0})
            p["qty"] += o["qty"]; p["cost"] += o["qty"] * o["fill"]
        elif c in open_:
            p = open_.pop(c)
            entry = p["cost"] / p["qty"]
            out.append({"coin": c, "bought": p["bought"], "sold": o["at"], "qty": p["qty"], "entry": round(entry, 6), "exit": o["fill"],
                        "pnl_usdt": round((o["fill"] - entry) * p["qty"], 4)})
    return out[::-1]


def status(broker: BinanceDemo | None = None, log=LOG, fx: float | None = None) -> dict:
    """For the website's Binance demo tab, synced with Binance (2026-12-11, user: "our page should be synced with binance"): Binance's
    wallet, its whole money history (realized profit, fees, funding -- manual trades included) as a curve, every fill it keeps (last
    7 days) tagged mirror / by hand, open positions; plus the mirror's own order log (fill vs paper price) and finished trades."""
    budget = float(os.environ.get("BINANCE_DEMO_BUDGET_INR") or BUDGET_INR)
    if fx is None:
        try:
            fx = float(json.loads((CACHE_DIR / "usdinr_last.json").read_text()).get("rate"))
        except Exception:
            fx = 92.5
    orders = [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []
    out = {"enabled": enabled(), "budget_inr": budget, "leverage": LEVERAGE, "fx": fx, "usdt": None, "positions": [],
           "orders": orders[::-1], "trades": round_trips(orders), "curve": [], "totals": {}, "fills": []}
    b = broker or BinanceDemo()
    out["usdt"] = b.usdt()
    out["positions"] = [{"coin": p["symbol"][:-4], "qty": float(p["positionAmt"]), "entry": float(p["entryPrice"]), "mark": float(p["markPrice"]),
                         "pnl_usdt": float(p["unRealizedProfit"])}
                        for p in b._req("GET", "/fapi/v2/positionRisk") if p["symbol"].endswith("USDT") and float(p["positionAmt"]) != 0]
    allinc = b._req("GET", "/fapi/v1/income", {"limit": 1000})
    inc = [i for i in allinc if i.get("asset") == "USDT" and i["incomeType"] in ("REALIZED_PNL", "COMMISSION", "FUNDING_FEE")]
    tot = {"REALIZED_PNL": 0.0, "COMMISSION": 0.0, "FUNDING_FEE": 0.0}
    run = 0.0
    for i in sorted(inc, key=lambda x: x["time"]):
        tot[i["incomeType"]] += float(i["income"]); run += float(i["income"])
        out["curve"].append([int(i["time"]) // 1000, round(run * fx, 2)])          # profit / loss in rupees since the account began
    mine = {o.get("order_id") for o in orders}
    syms = {i["symbol"] for i in allinc if i.get("symbol")} | {p["coin"] + "USDT" for p in out["positions"]} | {o["coin"] + "USDT" for o in orders}
    out["fills"] = sorted(({"at": datetime.fromtimestamp(x["time"] / 1000, timezone.utc).isoformat(timespec="seconds"), "coin": s[:-4],
                            "side": x["side"].lower(), "qty": float(x["qty"]), "price": float(x["price"]), "pnl_usdt": float(x["realizedPnl"]),
                            "fee_usdt": float(x["commission"]), "mirror": x["orderId"] in mine}
                           for s in sorted(syms) for x in b._req("GET", "/fapi/v1/userTrades", {"symbol": s, "limit": 100})),
                          key=lambda r: r["at"], reverse=True)
    open_pnl = sum(p["pnl_usdt"] for p in out["positions"])
    # OUR account = the Rs1L budget + only the mirror's own money (from its first order on); manual / test trades stay out of it
    since = min((int(datetime.fromisoformat(o["at"]).timestamp() * 1000) for o in orders if o.get("at", "")[:1].isdigit()), default=None)
    ours = 0.0 if since is None else sum(float(i["income"]) for i in inc if int(i["time"]) >= since)
    mirror_coins = {o["coin"] for o in orders}
    ours_open = sum(p["pnl_usdt"] for p in out["positions"] if p["coin"] in mirror_coins)
    margin = sum(abs(p["qty"]) * p["entry"] for p in out["positions"] if p["coin"] in mirror_coins) / LEVERAGE
    out["ours"] = {"value_inr": round(budget + (ours + ours_open) * fx, 2), "pnl_inr": round((ours + ours_open) * fx, 2),
                   "margin_inr": round(margin * fx, 2), "free_inr": round(budget + ours * fx - margin * fx, 2)}
    out["totals"] = {"profit_usdt": round(tot["REALIZED_PNL"], 4), "fees_usdt": round(tot["COMMISSION"], 4),
                     "funding_usdt": round(tot["FUNDING_FEE"], 4), "open_usdt": round(open_pnl, 4),
                     "pnl_inr": round((run + open_pnl) * fx, 2), "wallet_inr": round(out["usdt"] * fx, 2)}
    return out
