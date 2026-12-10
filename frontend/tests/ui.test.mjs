import test from "node:test";
import assert from "node:assert/strict";
import { SEG, segBtn } from "../src/lib/ui.js";

test("segmented control: only the chosen button is white with indigo text", () => {
  assert.match(SEG, /bg-gray-100/);
  assert.match(segBtn(true), /bg-white text-indigo-700/);
  assert.doesNotMatch(segBtn(false), /text-indigo-700/);
  assert.match(segBtn(false), /bg-transparent/);
});
