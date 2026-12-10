// node --test tests/  -- the results headline splits the change since the start into sold trades, open trades and tax (2026-11-21:
// a crypto run after business tax said "-Rs67 lakh loss on 6 open trades" -- the 67 lakh was the income tax, and nothing was open)
import test from "node:test";
import assert from "node:assert/strict";
import { splitChange } from "../src/lib/replay.js";

const sell = (pnl) => ({ t: "sell", pnl, fees: 0 });

test("no tax in the result: whatever is not sold profit is the open trades", () => {
  const r = { equity: [100, 130], events: [[], [sell(20)]], pos: [[], [{ sym: "A", q: 1, e: 10 }]], bars: { A: [null, [10, 21, 9, 20]] }, metrics: { start_capital: 100 } };
  assert.deepEqual(splitChange(r, 1), { sold: 20, open: 10, tax: 0, nOpen: 1 });
});

test("after tax: open trades are valued at the day's close, the rest is tax", () => {
  const r = { equity: [100, 150], events: [[], [sell(80)]], pos: [[], [{ sym: "A", q: 2, e: 10 }]], bars: { A: [null, [10, 12, 9, 11]] },
              metrics: { start_capital: 100, tax_mode: "business" } };
  assert.deepEqual(splitChange(r, 1), { sold: 80, open: 2, tax: -32, nOpen: 1 });
});

test("after tax with nothing open: all of the gap is tax", () => {
  const r = { equity: [100, 140], events: [[], [sell(60)]], pos: [[], []], bars: {}, metrics: { start_capital: 100, tax_mode: "strict" } };
  assert.deepEqual(splitChange(r, 1), { sold: 60, open: 0, tax: -20, nOpen: 0 });
});

test("equity tax as per law (result.tax present): the gap is tax (2026-12-10)", () => {
  const r = { equity: [100, 140], events: [[], [sell(60)]], pos: [[], []], bars: {}, metrics: { start_capital: 100, tax_mode: "law_capital_gains" }, tax: { years: [] } };
  assert.deepEqual(splitChange(r, 1), { sold: 60, open: 0, tax: -20, nOpen: 0 });
});

test("tax mode none behaves like no tax", () => {
  const r = { equity: [100, 105], events: [[], []], pos: [[], [{ sym: "A", q: 1, e: 10 }]], bars: { A: [null, [10, 15, 9, 15]] }, metrics: { start_capital: 100, tax_mode: "none" } };
  assert.deepEqual(splitChange(r, 1), { sold: 0, open: 5, tax: 0, nOpen: 1 });
});

import { tradesBySymbol } from "../src/lib/replay.js";
import { tradesCsv } from "../src/lib/analysis.js";

test("combined run: one stock held by two strategies stays two trades (2026-12-10)", () => {
  const result = { days: ["d0", "d1", "d2"], equity: [1, 1, 1], pos: [[], [], []], events: [
    [{ t: "buy", sym: "AAA", q: 1, px: 100, strat: "results_gap" }, { t: "buy", sym: "AAA", q: 5, px: 100, strat: "earnings_drift" }],
    [{ t: "sell", sym: "AAA", q: 1, px: 110, pnl: 10, fees: 1, strat: "results_gap" }],
    [{ t: "sell", sym: "AAA", q: 5, px: 90, pnl: -50, fees: 2, strat: "earnings_drift" }]] };
  const ts = tradesBySymbol(result, 2).AAA;
  assert.deepEqual(ts.map((t) => [t.strat, t.qty, t.i0, t.i1, t.pnl]), [["results_gap", 1, 0, 1, 10], ["earnings_drift", 5, 0, 2, -50]]);
  assert.equal(ts[0].adds.length, 0);                          // not mistaken for adding to the same trade
  assert.match(tradesCsv(result).split("\n")[0], /,strategy$/);
});
