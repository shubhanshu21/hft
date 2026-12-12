"""Paper trader for equity/results_gap (2026-10-24): buy results-day gap-ups at 09:30, sell at 15:20. Paper only -- no real orders.

    python3 -m engine.results_gap               # what the timer runs; the mode follows the clock (IST, Mon-Fri):
                                                #   before 09:25  -> refresh the NSE results calendar
                                                #   09:25-14:59   -> morning entry (once a day; 09:40 retries a failed quote fetch)
                                                #   from 15:15    -> sell everything still open (idempotent; 15:26 retries)
    python3 -m engine.results_gap --status [--no-telegram]

Stocks: every NSE stock with >= Rs10 cr median daily turnover over the previous 20 days (S.universe, from NSE's bhavcopy, refreshed at
08:50; 2026-10-29 -- the fixed 414-stock list was hindsight). Account RESULTS_GAP, Rs1L, notional = RESULTS_GAP_LEVERAGE (3x; it was 5x
for one day on 2026-10-29) x the WHOLE account (since 2026-11-20: earnings_drift's holdings count, pledged as margin -- margin_money), split equally across the
morning's signals -- but never more than Upstox's own intraday leverage for that stock (stock_leverage: most get 5x, stocks on the
exchanges' watch lists only 1x), so a paper buy is always one Upstox would really accept.
Prices come from Upstox's live OHLC quote (09:15 open, previous close, last price). Rules and costs live in the strategy module.

2026-10-26: the 09:30 run used to mark the day as done BEFORE checking whether Upstox had returned usable quotes, so one failed quote
fetch lost the whole day even when prices were fine minutes later (it happened that morning: market_gap null, no trades). A run with no
usable quotes now leaves the day open for the 09:40 retry slot, and gives up -- loudly, and still alerted by engine_monitor -- only
once the window closes.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time as dtime, timedelta, timezone

import pandas as pd

import engine.config  # noqa: F401  -- loads backend/.env FIRST: the strategy reads RESULTS_GAP_LEVERAGE when it is imported
from core.atomic_io import read_json, write_json
from core.paths import DB_DIR
from engine import earnings_drift as ED
from engine import momentum as MO
from markets.equity.strategies.tf_intraday.results_gap import strategy as S

IST = timezone(timedelta(hours=5, minutes=30))
ACCOUNT, NAME = "RESULTS_GAP", "results_gap"
INITIAL_CAPITAL = 100_000.0
STATE = DB_DIR / "results_gap_state.json"
RETRY_UNTIL = dtime(9, 45)             # no usable quotes by then -> give up on the day (09:40 is the retry slot in the timer)
MAX_ENTRY_ATTEMPTS = 3                 # or after this many tries, whichever comes first
LATE_AFTER = dtime(9, 35)
NIFTY_KEY = "NSE_INDEX|Nifty 50"         # recorded at each buy: the market's 09:15 -> now move (2026-10-29, see enter())              # an entry after this is a delayed entry, and the trade record says so


def _inr(v: float) -> str:
    return ("-" if v < 0 else "") + "Rs" + f"{abs(v):,.0f}"


def _state() -> dict:
    return read_json(STATE)


def _save_state(st: dict) -> None:
    st["updated_at"] = datetime.now(IST).isoformat()
    write_json(STATE, st, indent=1)        # atomic: a crash mid-write must not leave a truncated state file


def free_cash(db) -> float:
    """The account's booked money minus what earnings_drift's delivery holdings lock up (they share this account since 2026-10-29)."""
    return float(db.get_account(ACCOUNT)["current_capital"]) - ED.account_locked(db)


# 2026-11-20 (user: "true 3x now"): earnings_drift's holdings are pledged at Upstox, so they count as intraday margin and results gap sizes
# its 3x from the WHOLE account. Sizing from free cash only made "3x" ~1.5x (drift is ~half invested). Rs1L Jan 2023-Nov 2026 blend:
# Rs10.05L / worst -16.7% -> Rs16.93L / -24.3%. Upstox: pledge usable for intraday; cash below 50% of the margin costs 0.05%/day.
PLEDGE_HAIRCUT = 0.25        # shortcut: one haircut for every pledged stock (Upstox's is per stock, ~15-30% for liquid ones), holdings at cost not market value; read the real ones from Upstox before real money
CASH_SHARE, SHORTFALL_RATE = 0.5, 0.0005


def margin_money(db) -> tuple[float, float, float]:
    """(account money results gap sizes from, free cash, margin Upstox would give = free cash + pledged holdings after the haircut)."""
    booked, held = float(db.get_account(ACCOUNT)["current_capital"]), ED.account_locked(db)      # drift + momentum holdings
    free = booked - held
    return booked, free, max(free, 0.0) + (1 - PLEDGE_HAIRCUT) * held


def _own(db) -> list[dict]:
    """This strategy's open positions only -- earnings_drift's swing holdings in the same account are never sold here."""
    return [p for p in db.get_open_positions(ACCOUNT) if p.get("strategy") == NAME]


def prev_trading_day(d: date, holidays: set[date]) -> date:
    p = d - timedelta(days=1)
    while p.weekday() >= 5 or p in holidays:
        p -= timedelta(days=1)
    return p


def init_account(db) -> None:
    db.init_account(ACCOUNT, name="Results-day gap-up (intraday)", capital=INITIAL_CAPITAL, leverage=S.LEVERAGE, risk_pct=0.0)


def _keys(symbols: list[str], lookup) -> dict[str, str]:
    out = {}
    for s in symbols:
        k = lookup(s)
        if k:
            out[s] = k
    return out


def stock_leverage(broker, key: str, price: float) -> float | None:
    """Upstox's real intraday (MIS) leverage for this stock today: order value / margin from its margin calculator. None = unknown."""
    get = getattr(broker, "get_required_margin", None)
    if get is None or not price or price <= 0:
        return None
    qty = max(1, int(100_000 // price))
    try:
        margin = get(key, qty, "BUY", product="I")
    except Exception:
        return None
    return round(qty * price / margin, 2) if margin and margin > 0 else None


def _entry_day(p: dict) -> str:
    """The trading day a position was bought ("YYYY-MM-DD"): the engine's own entry_date, else the entry timestamp's date."""
    try:
        st = json.loads(p.get("state") or "{}")
    except ValueError:
        st = {}
    return st.get("entry_date") or str(p.get("entry_time", ""))[:10]


def _runup(sym: str, today: date) -> float | None:
    try:
        r = S.runup20(sym, today)
    except Exception:                                              # context only: a bad file must never block a buy
        return None
    return round(r, 4) if r is not None else None


def enter(db, broker, now: datetime, holidays: set[date], lookup, lines: list) -> None:
    st = _state()
    today = now.date()
    if st.get("entered_on") == str(today):
        return
    if st.get("entry_date") != str(today):                     # a new day: the attempt counter starts over
        st["entry_date"], st["entry_attempts"] = str(today), 0
    from core import switches
    if not switches.on("RESULTS_GAP"):                           # 2026-11-19: switched off in .env -- no new buys (holdings still sell at 15:20)
        st["entered_on"] = str(today)
        _save_state(st)
        lines.append("Results gap is switched off (STRATEGY_RESULTS_GAP=off in backend/.env): no new buys today.")
        return
    for p in _own(db):                                             # a sale the engine missed (e.g. a failed 15:20 run): sell it now --
        if _entry_day(p) < str(today):                              # but never this morning's own buys (a retry after a crash, 2026-10-29)
            _close(db, broker, p, now, "missed_exit", lines)
    if not S.CALENDAR.exists() or datetime.fromtimestamp(S.CALENDAR.stat().st_mtime, IST).date() != today:
        try:
            S.refresh_calendar_any(today)                           # NSE, else BSE's list (NSE refuses this server since 2026-12-03)
        except Exception as e:                                      # an old calendar still covers yesterday's results
            lines.append(f"results calendar refresh failed ({type(e).__name__}); using the saved one")
    cands = S.candidates(today, prev_trading_day(today, holidays))
    panel = set(S.market_panel())                                   # the market's gap is measured on the tested 414, as in the backtests
    keys = _keys(sorted(set(S.universe(today)) | panel), lookup)
    raw = broker.get_quote_batch(list(keys.values()) + [NIFTY_KEY]) or {}   # full quote: has the previous close (v3 OHLC does not, 2026-10-26)
    quotes = {s: raw.get(k) for s, k in keys.items()}
    priced = {s for s in panel if quotes.get(s)}
    buys, mkt = S.signals(quotes, cands, panel=priced if len(priced) >= 20 else None)
    if mkt is None:
        # NOT a finished day (2026-10-26): one failed quote fetch at 09:30 must not throw away the morning. Keep the day open so the
        # 09:40 slot can try again, and only mark it done -- out loud -- once the retry window has closed.
        st["entry_attempts"] = int(st.get("entry_attempts") or 0) + 1
        st["last_check"] = {"candidates": len(cands), "market_gap": None, "signals": [], "attempt": st["entry_attempts"]}
        if now.time() >= RETRY_UNTIL or st["entry_attempts"] >= MAX_ENTRY_ATTEMPTS:
            st["entered_on"] = str(today)
            lines.append(f"No usable 09:30 quotes from Upstox after {st['entry_attempts']} attempt(s) (login expired or market closed?) "
                         "-- giving up on today, no trades were checked.")
        else:
            lines.append(f"No usable 09:30 quotes from Upstox (login expired or market closed?) -- retrying at the next slot, today is "
                         f"not lost (attempt {st['entry_attempts']}/{MAX_ENTRY_ATTEMPTS}).")
        _save_state(st)
        return
    st["entered_on"] = str(today)
    new = [b["symbol"] for b in buys if not S.established(b["symbol"], today)]       # 2026-11-09: only stocks traded heavily for a year
    for s in new:
        lines.append(f"{s}: not traded heavily for a year (new listing or newly busy stock) -- skipped; such results-day gap-ups lost in the backtest")
    buys = [b for b in buys if b["symbol"] not in new]
    st["last_check"] = {"candidates": len(cands), "market_gap": mkt, "signals": [b["symbol"] for b in buys], "not_established": new}
    if not buys:
        lines.append(f"No trade today: {len(cands)} stocks had results, none opened 7%+ above the market (market gap {mkt:+.2%}) and kept rising.")
        _save_state(st)
        return
    late = now.time() > LATE_AFTER                              # a retried entry: the gap is still 09:15 vs prev close, the price is later
    # Context recorded on every buy, NOT a filter (2026-10-29): in the fair 2022-26 test, buys on mornings when Nifty fell 09:15->09:30
    # averaged +2.0%/trade vs -0.5% when it rose (t 2.4, one of ~15 filters tried, unstable to the cut-off -> unproven). Live trades decide.
    nq = raw.get(NIFTY_KEY) or {}
    mkt15 = round(nq["ltp"] / nq["today_open"] - 1, 5) if nq.get("ltp") and nq.get("today_open") else None
    if mkt15 is not None:
        lines.append(f"Nifty 09:15->now {mkt15:+.2%} (buys on falling mornings did better in the backtest; recorded, not used)")
    cap, free, margin = margin_money(db)                        # the whole account: drift's holdings are pledged as margin
    share, free_share, margin_share = cap / len(buys), max(free, 0.0) / len(buys), margin / len(buys)   # each signal's slice
    held = {p["symbol"] for p in db.get_open_positions(ACCOUNT)}
    try:
        turn20 = S.turnover20(today)
    except Exception:                                               # no bhavcopy files: size as before rather than skip the day
        turn20 = {}
    for b in buys:
        if b["symbol"] in held:                                     # already bought this morning before a crash: don't buy it twice
            continue
        allowed = stock_leverage(broker, keys[b["symbol"]], b["ltp"])
        lev = S.LEVERAGE if allowed is None else min(S.LEVERAGE, allowed)
        if allowed is None:
            lines.append(f"{b['symbol']}: Upstox margin check unavailable -- sized at the configured {S.LEVERAGE:g}x")
        elif allowed < S.LEVERAGE:
            lines.append(f"{b['symbol']}: Upstox allows only {allowed:g}x on this stock -- sized at {lev:g}x, not {S.LEVERAGE:g}x")
        qty = int(min(share * lev, margin_share * (allowed or 5.0)) // b["ltp"])   # never more than the pledge + cash margin allows
        uc = (raw.get(keys[b["symbol"]]) or {}).get("upper_circuit")
        if uc and b["ltp"] >= float(uc):                           # 2026-12-12: locked at the upper circuit = nobody selling
            lines.append(f"{b['symbol']}: at its upper circuit ({uc}) -- no sellers, not bought")
            st["last_check"].setdefault("notes", []).append(f"{b['symbol']} not bought: stuck at its upper price limit (no sellers)")
            continue
        t20 = turn20.get(b["symbol"])
        if t20 and qty * b["ltp"] > S.MAX_PART * t20:             # 2026-12-12: never more than 1% of the stock's normal day (as the backtest)
            qty = int(S.MAX_PART * t20 // b["ltp"])
            lines.append(f"{b['symbol']}: size capped at {S.MAX_PART:.0%} of its usual daily trading (Rs{t20 / 1e7:.1f} cr a day)")
            st["last_check"].setdefault("notes", []).append(f"{b['symbol']} bought smaller: at most 1% of its usual day's trading")
        if qty < 1:
            lines.append(f"{b['symbol']}: one share costs more than its share of the money -- skipped")
            continue
        pid = f"POS_RG_{now:%Y%m%d}_{b['symbol']}"
        db.open_position(pid, b["symbol"], "long", qty, b["ltp"], 0.0, 0.0, b["ltp"], account_id=ACCOUNT, instrument_key=keys[b["symbol"]],
                         strategy=NAME, state=json.dumps({"gap_vs_mkt": b["gap_vs_mkt"], "open": b["open"], "prev_close": b["prev_close"],
                                                          "entry_slot": f"{now:%H:%M}", "entry_date": str(today), "late": late,
                                                          "mkt_first15": mkt15, "runup20": _runup(b["symbol"], today),
                                                          "leverage": lev, "upstox_leverage": allowed,
                                                          "pledge_interest": round(SHORTFALL_RATE * max(0.0, CASH_SHARE * qty * b["ltp"] / (allowed or 5.0) - free_share), 2)}))
        from services.utils import telegram as T
        why = (f"results day: opened {b['gap_vs_mkt']:+.1%} above the market and still rising at {now:%H:%M} · day trade, sold at 15:20"
               + (" · DELAYED: 09:30 prices failed, bought at the retry" if late else ""))
        lines.append("BOUGHT " + T.bought_block(b["symbol"], f"{qty} shares", b["ltp"], qty * b["ltp"], why))
    _save_state(st)


def entry_candle_open(broker, key: str, slot: str) -> float | None:
    """Today's open of the 5-minute candle starting at `slot` (e.g. "09:30") -- the price the backtest assumes we bought at."""
    get = getattr(broker, "get_intraday_candles", None)
    if get is None or not key:
        return None
    try:
        rows = get(key, "minutes", 5) or []
    except Exception:
        return None
    for r in rows:
        if str(r.get("timestamp", ""))[11:16] == slot and r.get("open"):
            return float(r["open"])
    return None


def _record_fill(db, broker, p: dict, now: datetime, lines: list) -> None:
    """Fill tracking (2026-10-29): how far our buy was from the entry candle's open. The backtest's profit depends on buying close to
    that open (filling at the candle's high instead cut 2025-26 from Rs7.3L to Rs1.6L at 5x), so every sale says how we did."""
    try:
        st = json.loads(p.get("state") or "{}")
    except ValueError:
        return
    if st.get("entry_date", str(p.get("entry_time", ""))[:10]) != str(now.date()):   # a missed exit sold another day: today's candles say nothing
        return
    o = entry_candle_open(broker, p.get("instrument_key"), st.get("entry_slot", "09:30"))
    if not o:
        return
    pct = round((float(p["entry_price"]) / o - 1) * 100, 3)
    db.update_position_stop(p["position_id"], float(p.get("current_stop") or 0), float(p.get("best_price") or p["entry_price"]), False,
                            state_updates={"open_0930": o, "fill_vs_open_pct": pct})
    lines.append(f"{p['symbol']}: bought {pct:+.2f}% vs the {st.get('entry_slot', '09:30')} open ({o:,.2f})")


def _close(db, broker, p: dict, now: datetime, reason: str, lines: list) -> bool:
    px = (broker.get_ltp_batch([p["instrument_key"]]) or {}).get(p["instrument_key"]) if p.get("instrument_key") else None
    if not px:
        lines.append(f"{p['symbol']}: no live price -- kept open, will retry")
        return False
    if _at_lower_circuit(broker, p["instrument_key"], px):         # 2026-12-12: locked down = no buyers; the next run sells it
        lines.append(f"{p['symbol']}: at its lower circuit ({px}) -- no buyers, kept open, will retry")
        return False
    _record_fill(db, broker, p, now, lines)
    p = db.get_position(p["position_id"]) or p                 # _record_fill may have corrected the entry price
    from services.utils import telegram as T
    qty, entry = int(p["qty"]), float(p["entry_price"])
    keep = swing_keep(db, p) if reason == "end_of_day" else 0
    if keep:
        _keep_as_swing(db, p, keep, now)
        lines.append("KEPT " + T.bought_block(p["symbol"], f"{keep} of {qty} shares", entry, keep * entry,
                                                f"kept as a swing trade -- strong results-day stocks kept rising in the backtest; sold after "
                                                f"{ED.S.HOLD_DAYS} trading days with the earnings-drift holdings"))
    sold = qty - keep
    if sold <= 0:                                              # the whole position was kept: nothing sold today
        db.close_position(p["position_id"], px, "kept_as_swing", 0.0, 0.0, 0.0)
        return True
    c = S.costs(entry, px, sold)
    pi = float(json.loads(p.get("state") or "{}").get("pledge_interest") or 0.0) * sold / qty         # Upstox's 0.05%/day on cash below half the margin used
    if pi:
        c["pledge_interest"], c["total"] = round(pi, 2), round(c["total"] + pi, 2)
    gross = (px - entry) * sold
    net = gross - c["total"]
    cap = float(db.get_account(ACCOUNT)["current_capital"]) + net
    hold = (now - datetime.fromisoformat(p["entry_time"])).total_seconds() / 60
    db.record_trade(p["position_id"], p["symbol"], "long", sold, entry, px, p["entry_time"], now.isoformat(), hold, reason, gross, c, net, cap,
                    account_id=ACCOUNT, strategy=NAME, close=True)
    lines.append("SOLD " + T.sold_block(p["symbol"], f"{sold} shares", entry, px, net, c["total"], T.why_text(reason)))
    return True


def _at_lower_circuit(broker, key: str, px: float) -> bool:
    try:
        lc = ((broker.get_quote_batch([key]) or {}).get(key) or {}).get("lower_circuit")
    except Exception:                                              # no quote = sell as before
        return False
    return bool(lc) and float(px) <= float(lc)


def swing_keep(db, p: dict) -> int:
    """Shares of a results_gap position to keep at 15:20 as a 40-day holding (earnings_drift.KEEP_RESULTS_GAP, 2026-11-18): one 1/10
    slot of the drift money at the 09:30 price, only while a slot is free and the stock is not held already, never more than held."""
    from core import switches
    if not ED.S.KEEP_RESULTS_GAP or not switches.on("EARNINGS_DRIFT"):       # earnings drift switched off: keep nothing
        return 0
    mine = ED._mine(db)
    if len(mine) >= ED.S.K or any(m["symbol"] == p["symbol"] for m in mine):
        return 0
    free = float(db.get_account(ACCOUNT)["current_capital"]) - ED.account_locked(db)
    return min(int(p["qty"]), ED.S.share_qty(float(p["entry_price"]), ED.sleeve_value(db) / ED.S.K, free))


def _keep_as_swing(db, p: dict, keep: int, now: datetime) -> None:
    """The kept shares become an earnings_drift holding bought at results_gap's price on the results day, so earnings_drift's own rules
    (40 trading days from entry_date, its slots, its locked cash) sell and size them -- results_gap only ever sells strategy == results_gap."""
    db.open_position(f"POS_ED_{now:%Y%m%d}_{p['symbol']}_RG", p["symbol"], "long", keep, float(p["entry_price"]), 0.0, 0.0, float(p["entry_price"]),
                     account_id=ACCOUNT, instrument_key=p.get("instrument_key"), strategy=ED.S.NAME,
                     state=json.dumps({"entry_date": str(now.date()), "fill": "kept from the results-gap day trade (its 09:30 price)"}))


def exit_all(db, broker, now: datetime, lines: list) -> None:
    held = [p["symbol"] for p in _own(db) if not _close(db, broker, p, now, "end_of_day", lines)]
    db.record_snapshot(ACCOUNT)                    # the day's value for the account page's chart (MCX and crypto write theirs too)
    st = _state()
    st["exit_held"] = held                         # not sold (lower price limit / no price): the account page's Today box
    st["exited_on"] = str(now.date())
    _save_state(st)


def watch(db, broker, now: datetime) -> list[str]:
    """The disaster stop (2026-12-10): run seconds after each 5-minute candle closes, 09:35-15:15. A results-gap stock whose price is
    S.STOP (10%) or more below its buy price is sold at once; nothing else is touched. No results-gap holding = no Upstox call."""
    own = [p for p in _own(db) if p.get("instrument_key")]
    if not own:
        return []
    px = broker.get_ltp_batch([p["instrument_key"] for p in own]) or {}
    lines: list[str] = []
    for p in own:
        last = px.get(p["instrument_key"])
        if last and float(last) <= float(p["entry_price"]) * (1 - S.STOP):
            _close(db, broker, p, now, "disaster_stop", lines)
    return lines


def stale_calendar_note() -> str:
    """Plain words for the Telegram warning: when the saved results calendar was made and how far ahead it reaches."""
    if not S.CALENDAR.exists():
        return "The results calendar (NSE, then BSE) could not be downloaded and there is no saved copy: results gap buys nothing until it works."
    cal = pd.read_csv(S.CALENDAR)
    days = pd.to_datetime(cal["bm_date"], format="%d-%b-%Y", errors="coerce").dropna()
    made = datetime.fromtimestamp(S.CALENDAR.stat().st_mtime, IST)
    reach = f"lists results meetings up to {days.max():%d-%b-%Y}" if len(days) else "lists no results meetings"
    return (f"The results calendar could not be updated today (NSE and BSE both failed). Results gap uses the copy saved {made:%d-%b-%Y}, which {reach}; "
            "results announced after it are missed.")


def run(db, broker, now: datetime, holidays: set[date], lookup, send=print) -> list[str]:
    """One timer run; the clock picks what to do. Returns the message lines (also sent to Telegram when there is news)."""
    init_account(db)
    lines: list[str] = []
    t = now.time()
    if now.weekday() >= 5 or now.date() in holidays:
        return ["market closed today"]
    if t < dtime(9, 25):
        try:                                       # an NSE outage here must not fail the run (09:30 refreshes the calendar again)
            src, saved = S.refresh_calendar_any(now.date())     # NSE, else BSE's list (NSE refuses this server since 2026-12-03)
            n = f"{saved} results meetings from {src}" + (" (last/next 7 days)" if src == "NSE" else " (upcoming, added to the saved ones)")
        except Exception as e:
            src, n = None, f"calendar refresh failed ({type(e).__name__}; 09:30 tries again)"
        if not src and send:                       # neither NSE nor BSE answered: the old calendar is used, say so
            from services.utils import telegram as T
            send(T.problem("Results calendar is old", stale_calendar_note(), "engine/results_gap.py (S.refresh_calendar_any)"))
        try:                                                          # yesterday's turnover for the liquid-stock list
            b = S.refresh_bhavcopy(now.date())
        except Exception as e:
            b = f"failed ({type(e).__name__}; the list uses the files already held)"
        liquid = S.liquid_list(now.date())
        who = (f"{len(liquid)} liquid stocks today" if liquid else
               f"FALLBACK: no liquid-stock list (too few NSE daily files), trading the fixed {len(S.market_panel())}-stock list today")
        msg = f"results {n if n.startswith('calendar') else 'calendar refreshed: ' + n}; NSE daily files added: {b}; {who}"
        if not liquid and send:                                       # quietly trading the hindsight list would undo the fairness fix
            from services.utils import telegram as T
            send(T.problem("Results gap", "No list of liquid stocks today (too few NSE daily files), so it trades the old fixed list.", ""))
        try:                                                          # earnings_drift's orders for today's open (same account)
            ed = ED.plan(db, now.date(), holidays)
        except Exception as e:
            ed = [f"earnings drift: plan FAILED ({type(e).__name__}: {e!s:.100}) -- no swing orders today"]
        try:                                                          # 2026-11-22: momentum, the other half of the swing money
            ed += MO.plan(db, now.date(), holidays)
        except Exception as e:
            ed.append(f"momentum: plan FAILED ({type(e).__name__}: {e!s:.100}) -- no momentum orders today")
        if ed and send:
            from services.utils import telegram as T
            send(T.message("🗓", "Equity · plan for today's open (earnings drift + momentum)", ed))
        return [msg, *ed]
    capital_before = float(db.get_account(ACCOUNT)["current_capital"])
    try:                                           # earnings_drift's opening fills first: results_gap sizes from the cash left
        ED.fill(db, broker, now, lookup, lines)
    except Exception as e:
        lines.append(f"earnings drift: fill FAILED ({type(e).__name__}: {e!s:.100}) -- retried at the next run")
    try:
        MO.fill(db, broker, now, lookup, lines)
    except Exception as e:
        lines.append(f"momentum: fill FAILED ({type(e).__name__}: {e!s:.100}) -- retried at the next run")
    if t < dtime(15, 0):
        enter(db, broker, now, holidays, lookup, lines)
    elif t >= dtime(15, 15):
        exit_all(db, broker, now, lines)
    if lines and send:
        from services.utils import telegram as T
        acc = db.get_account(ACCOUNT)
        sold = any(ln.startswith("SOLD ") for ln in lines); bought = sum(ln.startswith("BOUGHT ") for ln in lines)
        icon = T.trade_icon([float(acc["current_capital"]) - capital_before] if sold else [], bought)
        title = "SOLD · Equity" if sold and not bought else "BOUGHT · Equity" if bought and not sold else "Equity"
        blocks = [("Kept " if ln.startswith("KEPT ") else "") + ln.split(" ", 1)[1] if ln.startswith(("SOLD ", "BOUGHT ", "KEPT ")) else ln for ln in lines]
        send(T.message(icon, title, blocks, value=float(acc["current_capital"]), start=float(acc["initial_capital"])))
    _save_state(_state())                                          # heartbeat for the monitor / paper page
    return lines


REVIEW_SINCE = "2026-11-20"        # first trading day at 3x again (user's choice 2026-11-19)
REVIEW_MIN = 5
REVIEW_STATE = DB_DIR / "results_gap_review.json"


def review_live(db, send=None, state_path=None) -> str | None:
    """Nightly (2026-11-19): when REVIEW_MIN+ live day trades since the switch to 3x average below zero, tell Telegram once per trade
    count, suggesting 2x or 1x. Nothing is changed automatically and no stop or cap is added (the user's rule)."""
    from services.utils import telegram as T
    state_path = state_path or REVIEW_STATE
    with db._get_conn() as con:
        nets = [r[0] for r in con.execute("SELECT net_pnl FROM trades WHERE account_id = ? AND strategy = ? AND entry_dt >= ?",
                                          (ACCOUNT, "results_gap", REVIEW_SINCE))]
    st = read_json(state_path) or {}
    if len(nets) < REVIEW_MIN or sum(nets) >= 0 or st.get("alerted_count") == len(nets):
        return None
    avg = sum(nets) / len(nets)
    msg = T.message("⚠️", f"CHECK · Results gap at {S.LEVERAGE:g}x", [
        f"The last {len(nets)} day trades since {REVIEW_SINCE} average {T.signed_rupees(avg)} a trade ({T.signed_rupees(sum(nets))} in total).",
        "The backtest expects them to make money. Worth going back to 2x or 1x until they do: RESULTS_GAP_LEVERAGE in backend/.env."])
    (send or T.send)(msg)
    write_json(state_path, {"alerted_count": len(nets), "avg": round(avg, 2)})
    return msg


def main(argv=None) -> int:
    from engine.account_reset import account_lock
    from engine.database import TradingDB
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--no-telegram", action="store_true")
    ap.add_argument("--review", action="store_true", help="nightly: Telegram if the live day trades since the 3x switch lose on average")
    ap.add_argument("--watch", action="store_true", help="every 5 minutes 09:35-15:15: the 10%% disaster stop on today's results-gap stocks")
    a = ap.parse_args(argv)
    db = TradingDB()
    if a.review:
        print(review_live(db, send=print if a.no_telegram else None) or "results gap review: nothing to report")
        return 0
    if a.status:
        init_account(db)
        print(db.get_account(ACCOUNT), *db.get_open_positions(ACCOUNT), _state(), sep="\n")
        return 0
    from markets.commodity.data import _get_broker
    from services.broker.instruments import get_instrument_key
    from services.utils import telegram
    from services.utils.market_holidays import get_trading_holidays
    try:
        holidays = get_trading_holidays()
    except Exception as e:                       # say so: without the list, holidays count as trading days (earnings_drift sells early)
        holidays = set()
        print(f"WARNING: NSE holiday list unavailable ({type(e).__name__}) -- treating every weekday as a trading day")
    if a.watch:
        now = datetime.now(IST)
        if now.weekday() >= 5 or now.date() in holidays:
            return 0
        with account_lock(ACCOUNT):
            out = watch(db, _get_broker(), now) if _own(db) else []
        if out:
            from services.utils import telegram as T
            acc = db.get_account(ACCOUNT)
            msg = T.message("🛑", "SOLD · Equity (disaster stop)", [ln.split(" ", 1)[1] if ln.startswith("SOLD ") else ln for ln in out],
                            value=float(acc["current_capital"]), start=float(acc["initial_capital"]))
            print(msg) if a.no_telegram else telegram.send(msg)
        print("\n".join(out) if out else "disaster stop: nothing to sell")
        return 0
    with account_lock(ACCOUNT):
        out = run(db, _get_broker(), datetime.now(IST), holidays, get_instrument_key, send=print if a.no_telegram else telegram.send)
    print("\n".join(out) if out else "nothing to do at this time")
    return 0


if __name__ == "__main__":
    sys.exit(main())
