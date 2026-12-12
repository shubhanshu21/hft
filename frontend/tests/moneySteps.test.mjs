import { test } from "node:test";
import assert from "node:assert/strict";
import { moneySteps } from "../src/lib/moneySteps.js";

test("the tax gap is split into tax paid and growth lost to tax", () => {
  const m = { start_capital: 1e6, gross_profit: 2.1e8, final_pretax: 1.5868e8, final_equity: 5.28e7, tax_paid: 2.9e7 };
  const s = Object.fromEntries(moneySteps(m).map((x) => [x.short, x]));
  assert.equal(s["Tax paid"].hi - s["Tax paid"].lo, 2.9e7);
  assert.equal(s["Lost growth"].hi - s["Lost growth"].lo, 1.5868e8 - 5.28e7 - 2.9e7);
  assert.equal(s["Lost growth"].lo, 5.28e7);
});

test("no lost-growth step when all of the gap is tax paid", () => {
  const m = { start_capital: 100, gross_profit: 50, final_pretax: 140, final_equity: 130, tax_paid: 10 };
  assert.ok(!moneySteps(m).some((x) => x.short === "Lost growth"));
});

test("chart labels are short so seven bars never overlap", () => {
  const m = { start_capital: 1e6, gross_profit: 211267639, final_pretax: 158677256, final_equity: 52798944, tax_paid: 29071226 };
  const s = Object.fromEntries(moneySteps(m).map((x) => [x.short, x.short_amount]));
  assert.equal(s["Price moves"], "+₹21.13 Cr");
  assert.equal(s["Tax paid"], "-₹2.91 Cr");
  assert.equal(s["Started"], "₹10.00 L");
});
