import test from "node:test";
import assert from "node:assert/strict";
import { SEG, segBtn, chipBtn, runItem, TH_BTN } from "../src/lib/ui.js";

test("segmented control: only the chosen button is white with indigo text", () => {
  assert.match(SEG, /bg-gray-100/);
  assert.match(segBtn(true), /bg-white text-indigo-700/);
  assert.doesNotMatch(segBtn(false), /text-indigo-700/);
  assert.match(segBtn(false), /bg-transparent/);
});

test("chip and saved-run buttons: only the chosen one gets the indigo tint", () => {
  assert.match(chipBtn(true), /bg-accent-bg/);
  assert.doesNotMatch(chipBtn(false), /bg-accent-bg/);
  assert.match(runItem(true), /bg-accent-bg/);
  assert.doesNotMatch(runItem(false), /bg-accent-bg/);
  assert.match(runItem(false), /hover:bg-panel-2/);
});

test("a sorting heading button keeps the heading's capitals (buttons do not inherit them by default)", () => {
  assert.match(TH_BTN, /\[text-transform:inherit\]/);
});
