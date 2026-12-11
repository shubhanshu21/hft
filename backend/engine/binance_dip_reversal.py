"""engine/binance_dip_reversal.py -- the crypto dip_reversal strategy trading its OWN account on Binance's futures DEMO (fake money).

2026-12-11 (user: "our system demo account and binance are independent ... binance should use same strategy of ours"): the same engine
code as engine/crypto_dip_reversal.py (signals, open-interest filter, sizing, stop / target / mid-band / 24h exits, max 5 open) runs a
second time with its own account BINANCE_DEMO (Rs1L, sized from its own booked money), its own state file, Binance demo prices, and
REAL orders on demo-fapi.binance.com: market buys and sells, the 15% target as a resting limit order, the 7% stop as a resting
STOP_MARKET (Binance algo endpoint). Paper (CRYPTO_DIP_REVERSAL) is untouched. Off unless BINANCE_DEMO_ORDERS=true.
Telegram on (user, 2026-12-11): every message starts with 'Binance demo (fake money)'.
"""
from __future__ import annotations

import logging
import sys

from engine import crypto_dip_reversal as E
from markets.crypto.strategies.tf_5min.dip_reversal import strategy as S
from services.broker import binance_broker as BB
from core.paths import DB_DIR

_log = logging.getLogger("binance_dip_reversal")
ACCOUNT_ID = "BINANCE_DEMO"


class Adapter:
    """Binance demo behind the small broker interface the crypto engine already uses for real orders (Delta's: whole 'contracts',
    average_fill_price / size / id / state). One contract = the coin's Binance quantity step."""

    def __init__(self, b: BB.BinanceDemo | None = None):
        self.b = b or BB.BinanceDemo()
        self.rules = self.b.rules()

    def products(self) -> dict:
        return {c: (c, r["step"]) for c, r in self.rules.items() if c in S.COINS}

    def place_market_order_fit_margin(self, coin: str, side: str, contracts: int) -> dict:
        step = self.rules[coin]["step"]
        self.b.set_leverage(coin)
        r = self.b.market(coin, side, contracts * step, reduce_only=side == "sell")
        return {"average_fill_price": float(r.get("avgPrice") or 0) or None, "size": round(float(r.get("executedQty") or 0) / step), "id": r.get("orderId")}

    def place_limit_order(self, coin: str, side: str, contracts: int, limit_price: float, reduce_only: bool = False) -> dict:
        """The engine calls this once, for the target, right after a buy: place the target AND the 7% stop as resting Binance orders."""
        r = self.rules[coin]
        qty = contracts * r["step"]
        entry = limit_price / (1 + S.ROI)
        ids = self.b.protect(coin, qty, entry * (1 - S.STOPLOSS), limit_price, r["tick"])
        return {"id": ids["target"]}

    def get_order(self, order_id) -> dict:
        o = self._find(order_id)
        if o and o.get("status") == "FILLED":
            return {"state": "filled", "average_fill_price": float(o.get("avgPrice") or 0)}
        return {"state": "open"}

    def _find(self, order_id):
        for coin in self.products():
            try:
                return self.b._req("GET", "/fapi/v1/order", {"symbol": f"{coin}USDT", "orderId": order_id})
            except Exception:
                continue
        return None

    def cancel_order(self, coin: str, order_id) -> None:
        self.b.cancel_all(coin)                      # the target and the stop together

    def close_position(self, coin: str) -> dict | None:
        """Sell what Binance still holds. If Binance's own stop already sold it, report that real fill instead."""
        self.b.cancel_all(coin)
        q = self.b.positions().get(coin, 0)
        if q > 0:
            r = self.b.market(coin, "sell", q, reduce_only=True)
            return {"average_fill_price": float(r.get("avgPrice") or 0) or None}
        px = self.b.last_sell(coin)
        return {"average_fill_price": px or None}


def setup() -> Adapter | None:
    """Point the shared engine at this account. Returns the Binance adapter, or None (engine then only simulates -- never wanted here)."""
    E.ACCOUNT_ID = ACCOUNT_ID
    E.STATE_FILE = DB_DIR / "binance_dip_reversal_state.json"
    E.INITIAL_CAPITAL_INR = 100_000.0
    E.init_account = lambda db: db.init_account(account_id=ACCOUNT_ID, name="Crypto dip-reversal on Binance demo", capital=E.INITIAL_CAPITAL_INR,
                                                leverage=E.MAX_LEVERAGE, risk_pct=S.RISK_PCT * 100)
    if not BB.enabled():
        return None
    a = Adapter()
    E.DELTA_COINS = a.products()
    E.CONTRACT_VALUE = {c: s for c, (_, s) in E.DELTA_COINS.items()}
    E._delta = lambda: a
    base = E.fetch_live_prices
    def prices() -> dict:                            # Binance demo's own prices (the fills happen there), USD/INR as paper
        out = base()
        for c in S.COINS:
            try:
                out["prices"][c] = float(a.b._req("GET", "/fapi/v1/ticker/price", {"symbol": f"{c}USDT"}, signed=False)["price"])
            except Exception:
                pass
        return out
    E.fetch_live_prices = prices
    return a


def main(argv=None) -> int:
    import engine.config  # noqa: F401 -- loads .env
    if setup() is None:
        print("Binance demo account is off (BINANCE_DEMO_ORDERS is not true) -- nothing done.")
        return 0
    from services.utils import telegram
    send = telegram.send
    telegram.send = lambda text, parse_mode="HTML": send(f"🟡 <b>Binance demo</b> (fake money)\n{text}", parse_mode)   # tell it apart from paper
    return E.main(list(argv if argv is not None else sys.argv[1:]))


if __name__ == "__main__":
    sys.exit(main())
