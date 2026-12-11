// node --test tests/  -- the account chart shows profit / loss in rupees by day (2026-12-04, user's request)
import test from "node:test";
import assert from "node:assert/strict";
import { pnlByDay, dayChange, dayKey } from "../src/lib/pnl.js";

test("profit is booked money minus the money put in", () => {
  const rows = [["2026-11-01", 100000], ["2026-11-02", 89000], ["2026-11-03", 98043]];
  assert.deepEqual(pnlByDay(rows, 100000).map((p) => p.value), [0, -11000, -1957]);
});

test("a top-up is not profit: it counts from its own day", () => {
  // started with Rs1L, added Rs20k on 11-02 (initial_capital already holds it): booked 120k that day = no profit
  const rows = [["2026-11-01", 101000], ["2026-11-02", 121000], ["2026-11-03", 125000]];
  assert.deepEqual(pnlByDay(rows, 120000, [["2026-11-02", 20000]]).map((p) => p.value), [1000, 1000, 5000]);
});

test("what one day made or lost", () => {
  const s = [{ time: "a", value: 0 }, { time: "b", value: -11000 }, { time: "c", value: -1957 }];
  assert.equal(dayChange(s, "a"), null);                        // the first day has nothing before it
  assert.equal(dayChange(s, "b"), -11000);
  assert.equal(dayChange(s, "c"), 9043);
});

test("the chart's day, as a string or {year, month, day}, becomes YYYY-MM-DD", () => {
  assert.equal(dayKey("2026-11-07"), "2026-11-07");
  assert.equal(dayKey({ year: 2026, month: 11, day: 7 }), "2026-11-07");
});

// 2026-12-10: the account page's money in / out ledger
import { ledgerRows } from "../src/lib/pnl.js";

test("ledger: start money first, each move with the money put in after it, newest first", () => {
  const rows = ledgerRows(115000, [{ at: "2026-12-01T10:00:00+05:30", amount: 20000, note: "salary" }, { at: "2026-12-05T09:00:00+05:30", amount: -5000, note: "" }], "2026-11-20T08:00:00+05:30");
  assert.deepEqual(rows.map((r) => [r.day, r.kind, r.amount, r.after]), [
    ["2026-12-05", "out", -5000, 115000], ["2026-12-01", "in", 20000, 120000], ["2026-11-20", "start", 100000, 100000]]);
  assert.equal(rows[1].note, "salary");
});

test("ledger with no moves is just the start money", () => {
  assert.deepEqual(ledgerRows(100000, [], "2026-10-24").map((r) => [r.kind, r.after]), [["start", 100000]]);
});

test("a top-up after the day's snapshot time is not counted in it (2026-12-11: 18:49 top-ups showed as a Rs2.3L loss at 15:26)", () => {
  const dep = [["2026-12-10T18:49:22+05:30", 130000], ["2026-12-10T18:49:43+05:30", 100000]];
  const rows = [["2026-12-09", 71626, "2026-12-09T15:26:05+05:30"], ["2026-12-10", 71626, "2026-12-10T15:26:05+05:30"], ["2026-12-11", 301626, "2026-12-11T15:26:05+05:30"]];
  assert.deepEqual(pnlByDay(rows, 330000, dep).map((p) => p.value), [-28374, -28374, -28374]);
  assert.deepEqual(pnlByDay([["2026-12-10", 301626]], 330000, dep).map((p) => p.value), [-28374]);   // day-only backtest row: whole day
});

import { chartRows } from "../src/lib/pnl.js";
test("chart rows: booked + saved open profit; today = the live value", () => {
  const eq = [{ date: "2026-12-09", current_capital: 100000, open_pnl: 1500, ts: "a" }, { date: "2026-12-10", current_capital: 99000, ts: "b" },
    { date: "2026-12-11", current_capital: 99000, open_pnl: 200, ts: "c" }];
  assert.deepEqual(chartRows(eq, "2026-12-11", 100754, "now"), [["2026-12-09", 101500, "a"], ["2026-12-10", 99000, "b"], ["2026-12-11", 100754, "now"]]);
  assert.deepEqual(chartRows(eq, "2026-12-12", 100754, "now")[2], ["2026-12-11", 99200, "c"]);   // no snapshot today yet: leave the days alone
});
