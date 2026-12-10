// node --test tests/ -- rupees in Indian words beside the big figures (2026-12-11)
import test from "node:test";
import assert from "node:assert/strict";
import { inrWords } from "../src/lib/format.js";
test("inrWords", () => {
  assert.equal(inrWords(14582510), "1 crore 45 lakh 82 thousand 510 rupees");
  assert.equal(inrWords(100000), "1 lakh rupees");
  assert.equal(inrWords(-37250.4), "minus 37 thousand 250 rupees");
  assert.equal(inrWords(0), "0 rupees");
  assert.equal(inrWords(2.5e10), "2,500 crore rupees");
  assert.equal(inrWords(null), "");
});
