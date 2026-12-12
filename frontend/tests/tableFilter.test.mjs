// node --test tests/  -- filters, sorting and totals for the account page's tables (2026-12-04, user: "add proper filters paginations")
import test from "node:test";
import assert from "node:assert/strict";
import { filterRows, sortRows, totals } from "../src/lib/tableFilter.js";

const NOW = new Date("2026-12-04T12:00:00+05:30");
const T = [
  { symbol: "HFCL", strategy: "momentum_12_1", net_pnl: -25, exit_dt: "2026-12-01T09:30:00+05:30", entry_dt: "2026-11-23T09:30:00+05:30" },
  { symbol: "STLTECH", strategy: "momentum_12_1", net_pnl: 138, exit_dt: "2026-12-01T09:30:00+05:30", entry_dt: "2026-11-23T09:30:00+05:30" },
  { symbol: "KANOHAR", strategy: "results_gap", net_pnl: -37186, exit_dt: "2026-11-03T15:20:00+05:30", entry_dt: "2026-11-03T09:30:00+05:30" },
  { symbol: "PPLPHARMA", strategy: "results_gap", net_pnl: 15728, exit_dt: "2026-10-28T15:20:00+05:30", entry_dt: "2026-10-28T09:30:00+05:30" },
];

test("search matches part of the name, any case", () => {
  assert.deepEqual(filterRows(T, { q: "tech" }).map((r) => r.symbol), ["STLTECH"]);
});

test("strategy, won / lost and period filters combine", () => {
  assert.deepEqual(filterRows(T, { strategy: "results_gap", result: "won" }).map((r) => r.symbol), ["PPLPHARMA"]);
  assert.deepEqual(filterRows(T, { result: "lost" }).map((r) => r.symbol), ["HFCL", "KANOHAR"]);
  assert.deepEqual(filterRows(T, { days: 7, now: NOW }).map((r) => r.symbol), ["HFCL", "STLTECH"]);   // sold in the last 7 days
  assert.equal(filterRows(T, {}).length, 4);                                                        // no filter: everything
});

test("open positions use profit now for won / lost and the buy time for the period", () => {
  const P = [{ symbol: "A", profit_now: 60, entry_time: "2026-12-03T09:30:00+05:30" }, { symbol: "B", profit_now: -59, entry_time: "2026-11-23T09:30:00+05:30" }];
  assert.deepEqual(filterRows(P, { result: "won" }).map((r) => r.symbol), ["A"]);
  assert.deepEqual(filterRows(P, { days: 7, now: NOW }).map((r) => r.symbol), ["A"]);
});

test("sort: newest, biggest profit, biggest loss, name", () => {
  assert.deepEqual(sortRows(T, "profit").map((r) => r.symbol), ["PPLPHARMA", "STLTECH", "HFCL", "KANOHAR"]);
  assert.deepEqual(sortRows(T, "loss").map((r) => r.symbol), ["KANOHAR", "HFCL", "STLTECH", "PPLPHARMA"]);
  assert.deepEqual(sortRows(T, "name").map((r) => r.symbol), ["HFCL", "KANOHAR", "PPLPHARMA", "STLTECH"]);
  assert.deepEqual(sortRows(T, "newest").map((r) => r.symbol).slice(-1), ["PPLPHARMA"]);
  assert.equal(T[0].symbol, "HFCL");                                                                // the input is not reordered
});

test("totals of what is shown", () => {
  assert.deepEqual(totals(T), { n: 4, won: 2, net: -21345 });
});

test("dividend rows add money but are not trades or wins (2026-12-12)", () => {
  const rows = [{ net_pnl: 100, exit_reason: "end_of_day" }, { net_pnl: -40, exit_reason: "disaster_stop" }, { net_pnl: 25, exit_reason: "dividend" }];
  assert.deepEqual(totals(rows), { n: 2, won: 1, net: 85 });
});
