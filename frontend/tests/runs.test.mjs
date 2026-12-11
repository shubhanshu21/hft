// node --test tests/  -- which saved result the Results page opens on, and how the list is grouped (2026-10-29)
import test from "node:test";
import assert from "node:assert/strict";
import { defaultRunKey, groupRuns } from "../src/lib/runs.js";

const runs = [
  { id: "a1", strategy: "pairs_cash", live: false },
  { id: "b2", strategy: "results_gap", live: true },
  { id: "c3", strategy: "trend_carry", live: true },
];
const samples = [{ file: "pairs_cash_2026.json", title: "Pairs trading" }];

test("an explicit run in the URL always wins", () => {
  assert.equal(defaultRunKey("zz", runs, samples), "zz");
});

test("otherwise the newest run of a live strategy, not an old example", () => {
  assert.equal(defaultRunKey(undefined, runs, samples), "b2");
});

test("falls back to any saved run, then an example, then nothing", () => {
  assert.equal(defaultRunKey(undefined, [{ id: "x", live: false }], samples), "x");
  assert.equal(defaultRunKey(undefined, [], samples), "sample:pairs_cash_2026.json");
  assert.equal(defaultRunKey(undefined, [], []), "");
});

test("groups: live strategies, other saved runs, old examples (empty groups dropped)", () => {
  const g = groupRuns(runs, samples);
  assert.deepEqual(g.map((x) => [x.label, x.items.length]), [["Live strategies", 2], ["Other saved runs", 1], ["Old examples", 1]]);
  assert.deepEqual(groupRuns([], []), []);
});

// 2026-12-10: the Backtest page brought back last time's "To" date (21 Nov) weeks later; it now opens at today unless a past year was picked.
import { openDates } from "../src/lib/runs.js";

test("Backtest form opens with To = today, keeps the From date", () => {
  assert.deepEqual(openDates({ start: "2022-01-01", end: "2026-11-21", year: "custom" }, "2026-12-10"), { start: "2022-01-01", end: "2026-12-10" });
  assert.deepEqual(openDates({ start: "2022-01-03", end: "2026-11-21", year: "since" }, "2026-12-10"), { start: "2022-01-03", end: "2026-12-10" });
});

test("a past full year stays as picked; last 12 months rolls forward; nothing saved = null", () => {
  assert.deepEqual(openDates({ start: "2024-01-01", end: "2024-12-31", year: "2024" }, "2026-12-10"), { start: "2024-01-01", end: "2024-12-31" });
  assert.deepEqual(openDates({ start: "2025-11-21", end: "2026-11-21", year: "12m" }, "2026-12-10"), { start: "2025-12-10", end: "2026-12-10" });
  assert.equal(openDates(null, "2026-12-10"), null);
});

import { runNote } from "../src/lib/runs.js";
test("runNote: money, leverage, tax and old-rule flag", () => {
  const combo = { created: "2026-12-10T18:20:00+00:00", params: { capital: 300000, tax: "law", parts: [{ strategy: "results_gap", params: { leverage: 3 } }] } };
  assert.deepEqual(runNote(combo), { text: "₹3L · 3x · after tax", old: false, why: "" });
  assert.equal(runNote({ ...combo, created: "2026-12-10T12:00:00+00:00" }).why, "strategies had separate money, not one pot");           // separate money, before one pot
  assert.deepEqual(runNote({ params: { capital: 50000, leverage: 3 } }), { text: "₹50,000 · 3x · before tax", old: true, why: "made before income tax" });
  assert.equal(runNote({ params: { capital: 1e5, tax: "none" } }).text, "₹1L · tax off");
});

import { compareRows } from "../src/lib/runs.js";
test("compareRows: the same metric for both runs, '-' when one lacks it", () => {
  const a = { params: { start: "2023-01-01", end: "2026-12-09" }, metrics: { start_capital: 100000, final_equity: 1620000, final_pretax: 1685000, cagr_pct: 105.4, max_drawdown_pct: -23.1, trades: 436 } };
  const b = { params: { start: "2023-01-01", end: "2026-12-09" }, metrics: { start_capital: 100000, final_equity: 961000 } };
  const rows = Object.fromEntries(compareRows(a, b).map(([k, x, y]) => [k, [x, y]]));
  assert.deepEqual(rows["End, before tax"], ["₹16,85,000", "₹9,61,000"]);              // no tax run: before = end
  assert.deepEqual(rows["Worst fall"], ["-23.1%", "-"]);
  assert.deepEqual(rows.Dates, ["2023-01-01 → 2026-12-09", "2023-01-01 → 2026-12-09"]);
});

import { growthLine } from "../src/lib/runs.js";
test("growthLine: % from the start, one point per day", () => {
  assert.deepEqual(growthLine({ days: ["2026-01-01", "2026-01-02", "2026-01-02T15:00"], equity: [100000, 110000, 150000] }),
    [{ time: "2026-01-01", value: 0 }, { time: "2026-01-02", value: 50 }]);
  assert.deepEqual(growthLine({}), []);
});
