"""services/broker/binance_broker.py -- Binance USDS-M futures DEMO account client (fake money, demo-fapi.binance.com only).

Demo ONLY: there is deliberately no live host in this file. Keys: BINANCE_DEMO_API_KEY / BINANCE_DEMO_API_SECRET; switch:
BINANCE_DEMO_ORDERS=true. Used by engine/binance_dip_reversal.py (2026-12-11: the crypto strategy trading its own Rs1L account on
Binance's demo) and by the website's Binance demo tab (`status`). Futures only, never spot.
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

from core.paths import CACHE_DIR

HOST = "https://demo-fapi.binance.com"      # demo ONLY -- USDS-M perpetual FUTURES, never spot
LEVERAGE = 3                                  # = the paper engine's MAX_LEVERAGE, set on each coin before a buy
BUDGET_INR = 100_000.0                        # user (2026-12-11): use only Rs1L of the demo's 5,000 USDT as margin (BINANCE_DEMO_BUDGET_INR)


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
                                   "min_qty": float(lot.get("minQty", 0)), "min_notional": float(f.get("MIN_NOTIONAL", {}).get("notional", 0)),
                                   "tick": float(f.get("PRICE_FILTER", {}).get("tickSize", 0))}
        return out

    def set_leverage(self, coin: str, lev: int = LEVERAGE) -> None:
        self._req("POST", "/fapi/v1/leverage", {"symbol": f"{coin}USDT", "leverage": lev})

    def protect(self, coin: str, qty: float, stop: float, target: float, tick: float) -> dict:
        """The paper trade's exits as real orders on Binance: a STOP_MARKET at `stop` (Binance's algo endpoint -- the normal one refuses
        stop types since late 2025, tested 2026-12-11) and a reduce-only LIMIT sell at `target` (a maker fill, like paper's target)."""
        q = f"{qty:.8f}".rstrip("0").rstrip(".")
        s = self._req("POST", "/fapi/v1/algoOrder", {"algoType": "CONDITIONAL", "symbol": f"{coin}USDT", "side": "SELL", "type": "STOP_MARKET",
                                                      "quantity": q, "triggerPrice": price_str(stop, tick), "reduceOnly": "true"})
        g = self._req("POST", "/fapi/v1/order", {"symbol": f"{coin}USDT", "side": "SELL", "type": "LIMIT", "quantity": q, "timeInForce": "GTC",
                                                 "price": price_str(target, tick), "reduceOnly": "true"})
        return {"stop": s.get("algoId"), "target": g.get("orderId"), "stop_px": stop, "target_px": target}

    def cancel_all(self, coin: str) -> None:
        """Every waiting order on the coin, normal and stop/target (algo)."""
        self._req("DELETE", "/fapi/v1/allOpenOrders", {"symbol": f"{coin}USDT"})
        self._req("DELETE", "/fapi/v1/algoOpenOrders", {"symbol": f"{coin}USDT"})

    def last_sell(self, coin: str) -> float:
        """Price of the coin's latest sell fill (what Binance's own stop / target got)."""
        sells = [x for x in self._req("GET", "/fapi/v1/userTrades", {"symbol": f"{coin}USDT", "limit": 20}) if x["side"] == "SELL"]
        return float(sells[-1]["price"]) if sells else 0.0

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


def price_str(px: float, tick: float) -> str:
    """A price on the coin's tick grid, as Binance wants it."""
    if tick <= 0:
        return f"{px:.8f}".rstrip("0").rstrip(".")
    d = max(0, -int(math.floor(math.log10(tick) + 1e-9)))
    return f"{round(px / tick) * tick:.{d}f}"


def status(broker: BinanceDemo | None = None, fx: float | None = None) -> dict:
    """For the website's Binance demo tab, the same figures as Binance: wallet, open positions with their waiting stop / target orders,
    the whole money history (realized profit, fees, funding) as a curve, every fill Binance keeps (last 7 days). The strategy's own
    account (BINANCE_DEMO, Rs1L) is on the Accounts page."""
    if fx is None:
        try:
            fx = float(json.loads((CACHE_DIR / "usdinr_last.json").read_text()).get("rate"))
        except Exception:
            fx = 92.5
    out = {"enabled": enabled(), "budget_inr": BUDGET_INR, "leverage": LEVERAGE, "fx": fx, "usdt": None, "positions": [], "curve": [],
           "totals": {}, "fills": [], "waiting": []}
    b = broker or BinanceDemo()
    out["usdt"] = b.usdt()
    out["positions"] = [{"coin": p["symbol"][:-4], "qty": float(p["positionAmt"]), "entry": float(p["entryPrice"]), "mark": float(p["markPrice"]),
                         "pnl_usdt": float(p["unRealizedProfit"])}
                        for p in b._req("GET", "/fapi/v2/positionRisk") if p["symbol"].endswith("USDT") and float(p["positionAmt"]) != 0]
    out["waiting"] = [{"coin": o["symbol"][:-4], "type": "target" if o["type"] == "LIMIT" else o["type"].lower(), "price": float(o["price"])}
                      for o in b._req("GET", "/fapi/v1/openOrders")] + \
                     [{"coin": o["symbol"][:-4], "type": "stop", "price": float(o.get("triggerPrice") or 0)} for o in b._req("GET", "/fapi/v1/openAlgoOrders")]
    allinc = b._req("GET", "/fapi/v1/income", {"limit": 1000})
    inc = [i for i in allinc if i.get("asset") == "USDT" and i["incomeType"] in ("REALIZED_PNL", "COMMISSION", "FUNDING_FEE")]
    tot = {"REALIZED_PNL": 0.0, "COMMISSION": 0.0, "FUNDING_FEE": 0.0}
    run = 0.0
    for i in sorted(inc, key=lambda x: x["time"]):
        tot[i["incomeType"]] += float(i["income"]); run += float(i["income"])
        out["curve"].append([int(i["time"]) // 1000, round(run * fx, 2)])          # profit / loss in rupees since the account began
    syms = {i["symbol"] for i in allinc if i.get("symbol")} | {p["coin"] + "USDT" for p in out["positions"]}
    out["fills"] = sorted(({"at": datetime.fromtimestamp(x["time"] / 1000, timezone.utc).isoformat(timespec="seconds"), "coin": s[:-4],
                            "side": x["side"].lower(), "qty": float(x["qty"]), "price": float(x["price"]), "pnl_usdt": float(x["realizedPnl"]),
                            "fee_usdt": float(x["commission"])}
                           for s in sorted(syms) for x in b._req("GET", "/fapi/v1/userTrades", {"symbol": s, "limit": 100})),
                          key=lambda r: r["at"], reverse=True)
    open_pnl = sum(p["pnl_usdt"] for p in out["positions"])
    out["totals"] = {"profit_usdt": round(tot["REALIZED_PNL"], 4), "fees_usdt": round(tot["COMMISSION"], 4),
                     "funding_usdt": round(tot["FUNDING_FEE"], 4), "open_usdt": round(open_pnl, 4),
                     "pnl_inr": round((run + open_pnl) * fx, 2), "wallet_inr": round(out["usdt"] * fx, 2)}
    return out
