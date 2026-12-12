"""equity/earnings_drift strategy + engine/earnings_drift.py, sharing the RESULTS_GAP paper account with results_gap (2026-10-29).
Synthetic daily archive, temp DB, temp state -- no network."""
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import pandas as pd

from engine import earnings_drift as E
from engine import results_gap as RGE
from engine.database import TradingDB
from markets.equity.strategies.tf_daily.earnings_drift import strategy as S
from markets.equity.strategies.tf_intraday.results_gap import strategy as RG

IST = E.IST
DAYS = pd.bdate_range("2026-05-01", "2026-10-23")           # last completed day Fri 23 Oct -> the plan is for Mon 26 Oct


def make_ind(good_jump=0.10, weak_jump=0.01, healthy=True):
    """GOOD and WEAK report on Wed 21 Oct (meeting day); the reaction is complete at Thu 22 Oct's close... and the signal day is 22 Oct.
    With the meeting on 22 Oct the signal day is 23 Oct (the last completed day), so the buy is at Mon 26 Oct's open."""
    syms = ["GOOD", "WEAK"] + [f"F{i}" for i in range(8)]
    C = pd.DataFrame(100.0, index=DAYS, columns=syms)
    VAL = pd.DataFrame(1e7, index=DAYS, columns=syms)
    m = DAYS.get_loc(pd.Timestamp("2026-10-22"))
    C.iloc[m:, 0] = 100 * (1 + good_jump); C.iloc[m:, 1] = 100 * (1 + weak_jump)
    VAL.iloc[m:m + 2, :2] = 5e7                                              # 5x the usual traded value on both days
    univ = pd.DataFrame(True, index=DAYS, columns=syms)
    breadth = pd.Series(80.0 if healthy else 30.0, index=DAYS)
    return {"C": C, "O": C.copy(), "VAL": VAL, "univ": univ, "breadth": breadth}


EVENTS = pd.DataFrame({"sym": ["GOOD", "WEAK"], "d": pd.to_datetime(["2026-10-22", "2026-10-22"])})



_ENV = None


def setUpModule():
    """The live backend/.env may switch strategies off (2026-11-20: breakout + momentum are); tests start from all-on and set their own."""
    global _ENV
    from core import switches
    _ENV = mock.patch.dict("os.environ", {f"STRATEGY_{n}": "on" for n in switches.NAMES}); _ENV.start()


def tearDownModule():
    _ENV.stop()

class TestStrategy(unittest.TestCase):
    def test_only_strong_reaction_on_heavy_volume(self):
        sig = S.signals(make_ind(), EVENTS)
        self.assertEqual(sig["sym"].tolist(), ["GOOD"])
        self.assertEqual(sig["signal_day"].iloc[0], pd.Timestamp("2026-10-23"))

    def test_no_buys_in_an_unhealthy_market(self):
        ind = make_ind(healthy=False)
        self.assertEqual(S.candidates(ind, S.signals(ind, EVENTS), pd.Timestamp("2026-10-23")), [])

    def test_delivery_costs(self):
        c = S.delivery_costs(100.0, 110.0, 100)
        fee, slip = S._fee(10_000, 11_000)
        self.assertAlmostEqual(c["total"], fee + slip, places=2)
        self.assertGreater(c["stt"], 0)
        fee20, slip20 = S._fee(10_000, 11_000, 20)                 # the Backtest page's slippage changes slippage only, never the fees
        self.assertAlmostEqual(slip20, 42.0, places=2)
        self.assertAlmostEqual(fee20, fee, places=2)

    def test_trading_days_held(self):
        self.assertEqual(S.trading_days_held(date(2026, 10, 23), date(2026, 10, 26), set()), 1)              # Fri -> Mon
        self.assertEqual(S.trading_days_held(date(2026, 10, 23), date(2026, 10, 27), {date(2026, 10, 26)}), 1)  # Mon a holiday


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = TradingDB(self.tmp / "t.db")
        RGE.init_account(self.db)
        for p in (mock.patch.object(E, "STATE", self.tmp / "ed_state.json"), mock.patch.object(RGE, "STATE", self.tmp / "rg_state.json"),
                  mock.patch.object(S, "results_events", return_value=EVENTS)):
            p.start(); self.addCleanup(p.stop)
        self.lookup = lambda s: f"NSE_EQ|{s}"

    def at(self, hh, mm, day=26):
        return datetime(2026, 10, day, hh, mm, 5, tzinfo=IST)

    def hold(self, sym, qty, price, entry_date):
        self.db.open_position(f"POS_ED_{sym}", sym, "long", qty, price, 0.0, 0.0, price, account_id=E.ACCOUNT, instrument_key=f"NSE_EQ|{sym}",
                              strategy=S.NAME, state=json.dumps({"entry_date": entry_date}))


class Broker:
    def __init__(self, opens=None, ltp=None):
        self.opens, self.ltp = opens or {}, ltp or {}
    def get_quote_batch(self, keys):
        return {k: ({"ltp": self.opens[k.split("|")[1]], "today_open": self.opens[k.split("|")[1]]} if k.split("|")[1] in self.opens else None) for k in keys}
    def get_ltp_batch(self, keys):
        return {k: self.ltp.get(k.split("|")[1]) for k in keys}


class TestEngine(Base):
    def test_a_weekend_session_does_not_lose_fridays_signal(self):
        # 2026-11-08: Diwali's Sunday Muhurat session. Friday's signal would be bought at that session's open in the backtest; the engine
        # does not run on Sundays, so Monday must still buy it -- it used to call the data stale and buy nothing.
        ind = make_ind()
        sun = pd.Timestamp("2026-10-25")
        ind = {k: (pd.concat([v, v.iloc[[-1]].set_axis([sun])]) if k != "breadth" else pd.concat([v, pd.Series([80.0], index=[sun])]))
               for k, v in ind.items()}
        with mock.patch.object(E, "_indicators", return_value=ind):
            lines = E.plan(self.db, self.at(8, 50).date(), set())
        self.assertNotIn("not up to date", " ".join(lines))
        self.assertIn("BUY GOOD", " ".join(lines))

    def test_plan_at_0850_then_buy_at_the_open(self):
        with mock.patch.object(E, "_indicators", return_value=make_ind()):
            lines = E.plan(self.db, self.at(8, 50).date(), set())
        self.assertIn("GOOD", " ".join(lines))
        E.fill(self.db, Broker({"GOOD": 200.0}), self.at(9, 30), self.lookup, [])
        pos = self.db.get_open_positions(E.ACCOUNT)
        self.assertEqual([(p["symbol"], p["strategy"], p["entry_price"]) for p in pos], [("GOOD", S.NAME, 200.0)])
        self.assertEqual(pos[0]["qty"], int(100_000 * E.ACCOUNT_SHARE / S.K // 200.0))   # 1/10 of drift's half of the account (2026-11-22)
        self.assertIn("GOOD", json.loads((self.tmp / "ed_state.json").read_text())["calm"])   # 08:50 saved its calm scale (2026-12-11)
        E.fill(self.db, Broker({"GOOD": 200.0}), self.at(9, 40), self.lookup, [])  # a retry slot does not buy it twice
        self.assertEqual(len(self.db.get_open_positions(E.ACCOUNT)), 1)

    def test_stale_archive_means_no_buys(self):
        ind = make_ind(); ind = {k: (v.iloc[:-1] if hasattr(v, "iloc") else v) for k, v in ind.items()}   # archive ends a day early
        with mock.patch.object(E, "_indicators", return_value=ind):
            lines = E.plan(self.db, self.at(8, 50).date(), set())
        self.assertIn("not up to date", " ".join(lines))
        E.fill(self.db, Broker({"GOOD": 200.0}), self.at(9, 30), self.lookup, [])
        self.assertEqual(self.db.get_open_positions(E.ACCOUNT), [])

    def test_sold_at_the_open_after_40_trading_days(self):
        self.hold("OLD", 100, 100.0, "2026-08-31")                              # exactly 40 trading days before 26 Oct (no holidays)
        self.hold("YOUNG", 100, 100.0, "2026-09-01")                            # 39: one more day to go
        self.hold("NEW", 100, 100.0, "2026-10-20")
        with mock.patch.object(E, "_indicators", return_value=make_ind(good_jump=0.0)):
            E.plan(self.db, self.at(8, 50).date(), set())
        cap0 = float(self.db.get_account(E.ACCOUNT)["current_capital"])
        E.fill(self.db, Broker({"OLD": 120.0, "NEW": 120.0, "YOUNG": 120.0}), self.at(9, 30), self.lookup, [])
        self.assertEqual(sorted(p["symbol"] for p in self.db.get_open_positions(E.ACCOUNT)), ["NEW", "YOUNG"])
        t = self.db.get_trades(account_id=E.ACCOUNT)[0]
        self.assertEqual((t["symbol"], t["strategy"], t["exit_price"], t["exit_reason"]), ("OLD", S.NAME, 120.0, "held_40_days"))
        self.assertAlmostEqual(float(self.db.get_account(E.ACCOUNT)["current_capital"]), cap0 + 2000 - S.delivery_costs(100.0, 120.0, 100)["total"], places=2)

    def test_holidays_push_the_sale_back(self):
        """40 trading days, not 40 weekdays: with two market holidays in the hold, day 26 Oct is only day 38 (2026-10-30 audit)."""
        self.hold("OLD", 100, 100.0, "2026-08-31")                              # 40 weekdays before 26 Oct
        with mock.patch.object(E, "_indicators", return_value=make_ind(good_jump=0.0)):
            lines = E.plan(self.db, self.at(8, 50).date(), {date(2026, 9, 15), date(2026, 10, 2)})
        self.assertNotIn("SELL", " ".join(lines))
        with mock.patch.object(E, "_indicators", return_value=make_ind(good_jump=0.0)):
            lines = E.plan(self.db, self.at(8, 50).date(), set())                # no holidays known: it would sell
        self.assertIn("SELL OLD", " ".join(lines))

    def test_buy_limited_to_free_cash(self):
        self.hold("A", 950, 100.0, "2026-10-20")                                 # Rs95k of the Rs1L already in stocks
        with mock.patch.object(E, "_indicators", return_value=make_ind()):
            E.plan(self.db, self.at(8, 50).date(), set())
        E.fill(self.db, Broker({"GOOD": 100.0}), self.at(9, 30), self.lookup, [])
        good = [p for p in self.db.get_open_positions(E.ACCOUNT) if p["symbol"] == "GOOD"][0]
        self.assertEqual(good["qty"], 50)                                        # Rs5k free, not the Rs10k slot

    def test_no_open_price_drops_the_buy_after_the_retry_window(self):
        with mock.patch.object(E, "_indicators", return_value=make_ind()):
            E.plan(self.db, self.at(8, 50).date(), set())
        E.fill(self.db, Broker({}), self.at(9, 30), self.lookup, [])
        E.fill(self.db, Broker({}), self.at(9, 46), self.lookup, [])
        E.fill(self.db, Broker({"GOOD": 200.0}), self.at(15, 20), self.lookup, [])
        self.assertEqual(self.db.get_open_positions(E.ACCOUNT), [])


class TestTenSlots(Base):
    """Slot mechanics, worked with 10 slots (the 2026-10-29..12-12 setting; live uses 5 since 2026-12-12, see test_live_uses_five)."""
    def setUp(self):
        super().setUp()
        p = mock.patch.object(S, "K", 10); p.start(); self.addCleanup(p.stop)

    def many(self, n):
        syms = [f"W{i:02d}" for i in range(n)] + [f"F{i}" for i in range(20)]
        C = pd.DataFrame(100.0, index=DAYS, columns=syms); VAL = pd.DataFrame(1e7, index=DAYS, columns=syms)
        m = DAYS.get_loc(pd.Timestamp("2026-10-22"))
        for i in range(n):
            C.iloc[m:, i] = 100 * (1.10 + i / 1000); VAL.iloc[m:m + 2, i] = 5e7      # all strong; W(n-1) strongest
        ind = {"C": C, "O": C.copy(), "VAL": VAL, "univ": pd.DataFrame(True, index=DAYS, columns=syms), "breadth": pd.Series(80.0, index=DAYS)}
        ev = pd.DataFrame({"sym": syms[:n], "d": pd.Timestamp("2026-10-22")})
        return ind, ev

    def test_eleven_signals_buy_the_ten_strongest(self):
        ind, ev = self.many(11)
        with mock.patch.object(E, "_indicators", return_value=ind), mock.patch.object(S, "results_events", return_value=ev):
            E.plan(self.db, self.at(8, 50).date(), set())
        E.fill(self.db, Broker({f"W{i:02d}": 100.0 for i in range(11)}), self.at(9, 30), self.lookup, [])
        pos = self.db.get_open_positions(E.ACCOUNT)
        self.assertEqual(len(pos), 10)
        self.assertNotIn("W00", {p["symbol"] for p in pos})                     # the weakest reaction waits
        self.assertTrue(all(p["qty"] * p["entry_price"] <= S.SLEEVE_CAPITAL / 10 for p in pos))

    def test_a_skipped_stock_is_replaced_by_the_next_like_the_backtest(self):
        """2026-11-18: with 9 held and 2 signals, the strongest (too dear even for 1 share) used to leave the slot empty; the backtest
        buys the next candidate, and so does the engine now."""
        ind, ev = self.many(2)                                                   # W01 strongest, then W00
        for i in range(9):
            self.hold(f"H{i}", 10, 100.0, "2026-10-20")
        with mock.patch.object(E, "_indicators", return_value=ind), mock.patch.object(S, "results_events", return_value=ev):
            lines = E.plan(self.db, self.at(8, 50).date(), set())
        self.assertIn("BUY W01", " ".join(lines)); self.assertIn("next in line if one is skipped: W00", " ".join(lines))
        E.fill(self.db, Broker({"W01": 50_000.0, "W00": 100.0}), self.at(9, 30), self.lookup, [])
        mine = {p["symbol"] for p in self.db.get_open_positions(E.ACCOUNT)}
        self.assertIn("W00", mine); self.assertNotIn("W01", mine); self.assertEqual(len(mine), 10)
        E.fill(self.db, Broker({"W01": 100.0}), self.at(9, 40), self.lookup, [])     # full: a later retry buys nothing more
        self.assertEqual(len(self.db.get_open_positions(E.ACCOUNT)), 10)

    def test_one_share_up_to_two_slots_is_bought(self):
        """2026-11-16: DIVISLAB (Rs11,760) was skipped for a Rs10k slot. One share up to 2 slots is bought (backtest Rs2.03L -> 2.13L)."""
        with mock.patch.object(E, "_indicators", return_value=make_ind()):
            E.plan(self.db, self.at(8, 50).date(), set())
        E.fill(self.db, Broker({"GOOD": 7_500.0}), self.at(9, 30), self.lookup, [])      # Rs1L free, slot Rs5k (half the account / 10)
        self.assertEqual([p["qty"] for p in self.db.get_open_positions(E.ACCOUNT)], [1])

    def test_a_share_dearer_than_two_slots_says_so(self):
        with mock.patch.object(E, "_indicators", return_value=make_ind()):
            E.plan(self.db, self.at(8, 50).date(), set())
        lines = []
        E.fill(self.db, Broker({"GOOD": 25_000.0}), self.at(9, 30), self.lookup, lines)
        self.assertEqual(self.db.get_open_positions(E.ACCOUNT), [])
        self.assertIn("costs more than 2 of its 1/10 slots", " ".join(lines))

    def test_share_qty_rule(self):
        self.assertEqual(S.share_qty(100.0, 10_000, 50_000), 100)     # normal: whole shares within the slot
        self.assertEqual(S.share_qty(15_000.0, 10_000, 50_000), 1)    # dearer than a slot, within 2: one share
        self.assertEqual(S.share_qty(15_000.0, 10_000, 12_000), 0)    # not enough cash
        self.assertEqual(S.share_qty(25_000.0, 10_000, 50_000), 0)    # more than 2 slots


class TestSharedAccount(Base):
    """results_gap must not touch earnings_drift's holdings, and (since 2026-11-20) sizes its 3x from the whole account -- free_cash stays what a delivery buy may spend."""
    def test_1520_and_morning_sweep_leave_swing_stocks_alone(self):
        self.hold("SWING", 10, 100.0, "2026-10-20")
        RGE.exit_all(self.db, Broker(ltp={"SWING": 110.0}), self.at(15, 20), [])
        self.assertEqual([p["symbol"] for p in self.db.get_open_positions(E.ACCOUNT)], ["SWING"])
        with mock.patch.object(RG, "candidates", return_value=[]), mock.patch.object(RG, "refresh_calendar", return_value=0), \
                mock.patch.object(RG, "refresh_calendar_bse", side_effect=OSError("no network in tests")), \
                mock.patch.object(RG, "universe", return_value=[]), mock.patch.object(RG, "CALENDAR", self.tmp / "cal.csv"):
            RGE.enter(self.db, Broker(ltp={"SWING": 110.0}), self.at(9, 30, day=27), set(), self.lookup, [])
        self.assertEqual([p["symbol"] for p in self.db.get_open_positions(E.ACCOUNT)], ["SWING"])

    def test_intraday_size_uses_only_free_cash(self):
        self.hold("SWING", 600, 100.0, "2026-10-20")                             # Rs60k locked
        self.assertAlmostEqual(E.locked_cash(self.db), 60_000.0)
        self.assertAlmostEqual(RGE.free_cash(self.db), 40_000.0)


class TestPaperPageValue(unittest.TestCase):
    def test_swing_position_blocks_its_full_cost(self):
        from engine import backtest_api as api
        p = {"symbol": "GOOD", "qty": 10, "entry_price": 100.0, "instrument_key": "NSE_EQ|GOOD", "strategy": S.NAME,
             "state": json.dumps({"entry_date": "2026-10-26"})}
        api._value_results_gap(p, {"NSE_EQ|GOOD": {"ltp": 110.0}})
        self.assertEqual(p["margin_used"], 1000.0)
        self.assertAlmostEqual(p["fees_if_sold"], S.delivery_costs(100.0, 110.0, 10)["total"], places=2)
        self.assertIn("40 trading days", p["size_text"])


class TestBacktestPage(unittest.TestCase):
    def test_listed_with_its_daily_data_and_accepted(self):
        from engine import backtest_api as api
        row = {(r["market"], r["name"]): r for r in api.catalog()}[("equity", "earnings_drift")]
        self.assertIn("daily", row["data"]["text"])
        self.assertIn("5-minute", {(r["market"], r["name"]): r for r in api.catalog()}[("equity", "results_gap")]["data"]["text"])
        job = api.validate({"market": "equity", "strategy": "earnings_drift", "start": "2023-01-02", "end": "2026-10-19", "capital": 100000, "slippage_bp": 5})
        self.assertEqual((job["strategy"], job["params"]["capital"], job["params"]["slippage_bp"]), ("earnings_drift", 100000.0, 5.0))

    def test_web_backtest_replay_shape(self):
        ind = make_ind()
        days = ind["C"].index
        ind = {**ind, "H": ind["C"] * 1.01, "L": ind["C"] * 0.99}
        with mock.patch.object(S, "cached_indicators", return_value=ind), mock.patch.object(S, "results_events", return_value=EVENTS), \
                mock.patch.object(S, "nifty_daily", return_value=pd.Series(100.0, index=days)):
            r = S.web_backtest(100_000, "2026-10-01", "2026-10-26")
        self.assertEqual(r["days"][-1], "2026-10-23")
        self.assertEqual(len(r["equity"]), len(r["days"]))
        self.assertEqual(r["benchmark"][0], 100_000)
        self.assertIn("40 trading days", r["metrics"]["note"])
        self.assertEqual(r["unit"], "stock")

    def test_both_account_strategies_count_as_live(self):
        from engine import backtest_api as api
        self.assertTrue({"results_gap", "earnings_drift"} <= api.LIVE_STRATEGIES)

    def test_nightly_downloads_its_data(self):
        from engine import nightly
        names = [n for n, _, _ in nightly.STEPS]
        self.assertIn("all nse daily", names)
        self.assertIn("results dates", names)


if __name__ == "__main__":
    unittest.main()


class TestFiveSlotsSetting(unittest.TestCase):
    def test_five_slots_since_2026_12_12(self):
        # one-pot Rs1L, 4x, after tax: 5 slots +16% 2022-24 / +9% 2025-26 vs 10; 4, 6, 8 all beat 10 too (smooth, not one lucky value)
        self.assertEqual((S.K, S.HOLD_DAYS), (5, 40))


class TestKeptResultsGapInBacktest(unittest.TestCase):
    def test_backtest_buys_the_kept_results_gap_stock_after_the_open_buys(self):
        ind = make_ind()
        d = pd.Timestamp("2026-10-23")
        with mock.patch.object(S, "results_events", return_value=EVENTS.iloc[0:0]):
            r = S.backtest("2026-10-20", "2026-10-23", 100_000, ind=dict(ind, H=ind["C"], L=ind["C"]), record=True,
                           extra={d: [("F1", 100.0), ("NOSUCH", 50.0)]})
        buys = [e for evs in r["replay"]["events"] for e in evs if e["t"] == "buy"]
        self.assertEqual([(b["sym"], b["q"]) for b in buys], [("F1", 1e5 / S.K // 100)])   # one 1/K slot of Rs1L at Rs100; unknown stock skipped
        self.assertIn("kept for 40 days", buys[0]["note"])


class TestSwitchedOff(Base):
    def test_off_plans_no_buys_but_still_sells_at_40_days(self):
        self.hold("OLD", 100, 100.0, "2026-08-31")
        with mock.patch.dict("os.environ", {"STRATEGY_EARNINGS_DRIFT": "off"}), mock.patch.object(E, "_indicators", return_value=make_ind()):
            lines = E.plan(self.db, self.at(8, 50).date(), set())
        self.assertIn("switched off", " ".join(lines))
        E.fill(self.db, Broker({"GOOD": 200.0, "OLD": 120.0}), self.at(9, 30), self.lookup, [])
        self.assertEqual(self.db.get_open_positions(E.ACCOUNT), [])                   # GOOD not bought, OLD sold as planned
        self.assertEqual(self.db.get_trades(account_id=E.ACCOUNT)[0]["symbol"], "OLD")


class TestResultsEventsFromBse(unittest.TestCase):
    """2026-12-04: NSE refuses the nightly results-dates download; results gap's calendar (BSE's list added to it) fills the gap."""
    def test_calendar_rows_are_added_once(self):
        with tempfile.TemporaryDirectory() as d:
            ev, cal = Path(d) / "bm.csv.gz", Path(d) / "cal.csv"
            pd.DataFrame({"bm_symbol": ["OLD", "SAME"], "bm_date": ["01-Dec-2026", "02-Dec-2026"],
                          "bm_purpose": ["Financial Results", "Financial Results"]}).to_csv(ev, index=False, compression="gzip")
            pd.DataFrame({"bm_symbol": ["SAME", "NEW", "OTHER"], "bm_date": ["02-Dec-2026", "08-Dec-2026", "09-Dec-2026"],
                          "bm_purpose": ["Financial Results", "Financial Results (BSE)", "Fund Raising"]}).to_csv(cal, index=False)
            with mock.patch.object(S, "EVENTS_FILE", ev), mock.patch.object(RG, "CALENDAR", cal):
                got = S.results_events()
        self.assertEqual(sorted(got["sym"]), ["NEW", "OLD", "SAME"])

    def test_no_calendar_file_is_fine(self):
        with tempfile.TemporaryDirectory() as d:
            ev = Path(d) / "bm.csv.gz"
            pd.DataFrame({"bm_symbol": ["OLD"], "bm_date": ["01-Dec-2026"], "bm_purpose": ["Financial Results"]}).to_csv(ev, index=False, compression="gzip")
            with mock.patch.object(S, "EVENTS_FILE", ev), mock.patch.object(RG, "CALENDAR", Path(d) / "none.csv"):
                self.assertEqual(list(S.results_events()["sym"]), ["OLD"])


class TestCalmSizing(unittest.TestCase):
    """2026-12-11: a swing buy's slot x (market's typical 60-day volatility / the stock's), within 0.5-2x, from data BEFORE the buy day."""
    def test_calm_gets_more_wild_gets_less_no_look_ahead(self):
        import numpy as np
        days = pd.bdate_range("2026-01-01", periods=120)
        rng = np.random.default_rng(0)
        step = lambda sd: 100 * np.cumprod(1 + rng.normal(0, sd, len(days)))
        C = pd.DataFrame({"CALM": step(0.002), "MID": step(0.01), "MID2": step(0.01), "WILD": step(0.04)}, index=days)
        t = S.calm_table(C)
        day = days[100]
        k = {s: S.calm(t, s, day) for s in C}
        self.assertEqual(k["CALM"], 2.0)                                # capped at 2x
        self.assertEqual(k["WILD"], 0.5)                                # floored at 0.5x
        self.assertTrue(0.5 < k["MID"] < 2.0)
        C2 = C.copy(); C2.loc[day:, "MID"] *= 3                          # a jump ON the buy day must not change its scale
        self.assertEqual(S.calm(S.calm_table(C2), "MID", day), k["MID"])
        self.assertEqual(S.calm(t, "NEW", day), 1.0)                     # unknown stock / too little history -> 1x
        self.assertEqual(S.calm(S.calm_table(pd.DataFrame(100.0, index=days, columns=["A", "B"])), "A", day), 1.0)   # flat prices
