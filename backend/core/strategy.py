"""The strategy contract -- everything a new trading strategy needs to know.

To add a strategy you write ONE file, markets/<market>/strategies/<timeframe>/<name>/strategy.py, that
defines a Strategy subclass and exposes an instance called STRATEGY:

    class EquitySwing(Strategy):
        name, market = "swing", "equity"
        intraday, product = False, "D"          # held overnight, delivery product
        timeframe = ("days", 1)

        def entry(self, ctx):  ...              # -> Signal | None
        def manage(self, pos, ctx): ...         # -> ExitDecision | None

    STRATEGY = EquitySwing()

then switch it on with  EQUITY_STRATEGIES=scalping,swing  in .env. Nothing else
changes: the (retired, removed 2026-11-10) runners imported it through core/registry.py and applied their own gates
(kill switches, cooldowns, heat and margin caps, sector cap, drawdown-scaled sizing).
A strategy only makes decisions; the runner owns execution, so a strategy never
touches the broker or the database.

IMPORTANT (2026-10-26): the only runners that implement this contract are
engine/live_dryrun.py and engine/live_trading.py, and both were REMOVED (2026-10-29) -- equity and
currency were removed on 2026-10-21, so a strategy written this way is picked up by
nothing that runs today. The live engines (crypto_dip_reversal, results_gap
+ earnings_drift + momentum) name their strategy module directly and carry their own
sizing, gates and state; there is no shared-gate layer between them. The earlier
version of this docstring claimed both runners applied the SAME gates -- they never
shared code, and neither is running.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Signal:
    """An entry decision. Everything the runner needs to size-check, record and alert."""
    symbol: str
    direction: str                      # "long" | "short"
    entry_price: float
    stop_loss: float
    qty: int                            # shares (equity) or lots (currency)
    stop_dist: float                    # |entry - stop| in price units
    instrument_key: str | None = None
    lot_size: int = 1                   # units per qty; notional = qty * lot_size * entry_price
    setup_type: str = "trend_breakout"
    # State carried on the open position and persisted to the DB, whatever manage() needs on
    # later scans (breakeven level, activation price, trail multiple, target, ...).
    exit_state: dict[str, Any] = field(default_factory=dict)
    # Levels shown in alerts as "tp" / "be" and stored as the DB's target/breakeven columns.
    target_price: float = 0.0
    breakeven_price: float = 0.0
    alert_levels: dict[str, float] = field(default_factory=dict)
    # Names of exit_state entries that are PRICES. A real fill rarely equals the assumed entry price, so
    # the live runner shifts the stop, target/breakeven and each of these by the fill slippage.
    price_levels: tuple[str, ...] = ()
    # Diagnostics stored with the trade: rsi, adx, vwap_dist_pct, ema_slope_pct, vol_surge.
    diagnostics: dict[str, float] = field(default_factory=dict)


@dataclass
class ExitDecision:
    price: float
    reason: str                         # "take_profit" | "initial_stop" | "trail_stop" | "eod_squareoff" | ...


class MarketData:
    """Read-only market data a strategy may need beyond its own candles: another symbol's bars, or the live best bid/ask. The runners pass
    one built on their own broker connection (engine/market_data.py), so a strategy still never holds the broker; backtests and tests pass
    their own or None. Both methods return empty / None when the data is unavailable -- a strategy must then simply not trade."""

    def candles(self, symbol: str) -> list[dict]:
        """Chronological 5-minute candles of `symbol` (today plus the previous sessions, the same as the strategy's own)."""
        return []

    def quote(self, symbol: str) -> dict | None:
        """{"bid", "ask", "bid_qty", "ask_qty", "bids", "asks", "ltp"} from the live order book (bids / asks = up to 5 (price, qty)
        levels, best first), or None."""
        return None


@dataclass
class EntryContext:
    symbol: str
    candles: list[dict]                 # chronological OHLCV in the strategy's own timeframe
    now: datetime
    instrument_key: str | None
    capital: float
    risk_pct: float                     # already scaled by the drawdown rule
    leverage: float                     # 1.0 when the strategy declares uses_leverage = False
    direction_filter: str               # "both" | "long" | "short"
    equity_regime_ok: bool | None = True
    data: MarketData | None = None      # other symbols' bars / live quotes (None in backtests that do not provide them)
    account_equity: float | None = None # the whole account's value (capital is only what is free for sizing); None if the runner does not say


@dataclass
class ExitContext:
    symbol: str
    candles: list[dict]
    now: datetime
    data: MarketData | None = None


class Strategy:
    """Base class. Override the declarations and implement entry() / manage()."""

    # ---- declare ---------------------------------------------------------------
    name: str = ""                      # unique within a market, e.g. "scalping", "swing"
    market: str = ""                    # "currency" | "equity"
    intraday: bool = True               # False = held overnight: no EOD square-off, no timeout
    product: str = "I"                  # Upstox product for real orders: "I" intraday, "D" delivery
    uses_leverage: bool = True          # False (delivery) = sized and margin-checked at 1x
    allow_short: bool = True            # False (delivery) = the runner never opens a short
    timeframe: tuple[str, int] = ("minutes", 5)   # (unit, interval) of the candles entry()/manage() read
    signal_timeframe: tuple[str, int] | None = None   # the bars the SIGNAL is built on, when not `timeframe` (a daily signal that reads
                                                      # today's 5-minute bars only for the live price); decides the strategy's folder
    lookback_days: int = 0              # >0 = fetch this many days of history (daily strategies); 0 = today's intraday candles
    default_enabled: bool = False       # True = runs without being named in <MARKET>_STRATEGIES
    max_positions: int | None = None    # cap on this strategy's concurrent open positions
    default_risk_pct: float | None = None  # the risk per trade this strategy was sized for (the web form starts with it; None = the page's 2%)
    max_daily_losses: int | None = None # after this many losing trades on one symbol in a day, no new entry on it until tomorrow
                                        # (counted from the trades table, so a restart does not reset it)
    sector_cap: bool = False            # apply the per-sector position cap (equity)
    id_prefix: str = "STRAT"            # used in order / position ids
    price_decimals: int = 2             # rounding of re-anchored price levels (tick precision)

    # ---- implement -------------------------------------------------------------
    def entry(self, ctx: EntryContext) -> Signal | None:
        raise NotImplementedError

    def manage(self, pos: dict, ctx: ExitContext) -> ExitDecision | None:
        """Called every scan for an open position of this strategy. Return an ExitDecision to
        close it. You may move the stop by mutating pos["current_stop"] / pos["best_price"] /
        the armed flag; the runner persists any change. Return None to hold."""
        raise NotImplementedError

    # ---- optional overrides ----------------------------------------------------
    def blocked(self, flags: dict) -> bool:
        """True = don't even fetch candles for a new entry right now (a cheap market-wide gate,
        e.g. an index regime filter). flags carries the runner's regime state."""
        return False

    def in_session(self, now: datetime) -> bool:
        """True while this strategy's market is open -- use it in due() / entry(); the runner does not
        gate entries on trading hours itself (each strategy owns its own entry window)."""
        from core.sessions import is_open
        return is_open(self.market, now)

    def trades(self, symbol: str) -> bool:
        """Which of the market's symbols this strategy may trade: <MARKET>_<NAME>_SYMBOLS in .env (space or comma separated, e.g.
        CURRENCY_SCALPING_SYMBOLS=USDINR); unset = every symbol of its market, as before."""
        import os
        raw = os.environ.get(f"{self.market.upper()}_{self.name.upper()}_SYMBOLS", "").replace(",", " ").split()
        return not raw or symbol.upper() in {r.upper() for r in raw}

    def due(self, now: datetime) -> bool:
        """False = skip entry evaluation on this scan (e.g. a daily strategy that only looks
        once, near the close). The default evaluates on every scan."""
        return True

    def lot_size(self, symbol: str) -> int:
        """Units per qty for this symbol (1 for shares; the contract multiplier for lot-sized markets)."""
        return 1

    def costs(self, symbol: str, direction: str, entry: float, exit_price: float, qty: int) -> dict:
        """Itemised round-trip costs; must return the same dict shape as the market's cost
        functions (gross, total, net, brokerage, ...). Override for delivery vs intraday."""
        raise NotImplementedError

    def restore(self, row: dict) -> dict:
        """Rebuild this strategy's exit state for a position loaded from the DB after a restart.
        `row` is the positions-table row; row["state"] holds whatever entry() saved in exit_state.
        Return keys to merge into the in-memory position."""
        import json
        state = row.get("state")
        return json.loads(state) if state else {}
