import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

// The site uses Tailwind WITHOUT its Preflight reset (the older CSS still needs browser defaults), so a whole-box border style such as
// `border-dashed` also draws the browser's default 3px border on the three other sides. Style one side instead: [border-top:1px_dashed_var(--line)].
const files = (dir) => readdirSync(dir).flatMap((f) => (statSync(join(dir, f)).isDirectory() ? files(join(dir, f)) : [join(dir, f)]));

test("no whole-box border styles (they need Preflight, which is off)", () => {
  const bad = files(new URL("../src", import.meta.url).pathname).filter((f) => /\.(jsx?|mjs)$/.test(f))
    .filter((f) => /(^|[\s"'`:])border-(dashed|dotted|double)(?=[\s"'`])/.test(readFileSync(f, "utf8")));
  assert.deepEqual(bad, []);
});
