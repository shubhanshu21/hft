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
