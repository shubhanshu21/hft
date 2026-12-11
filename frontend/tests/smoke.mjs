// Browser smoke test (2026-10-29): opens every page in real Chromium at desktop and phone size and fails on a console error, a
// missing key text, or sideways scrolling on a phone. Run against the deployed site (or a preview):
//   node tests/smoke.mjs [base-url]        e.g. node tests/smoke.mjs https://127.0.0.1/preview/
import { chromium } from "playwright-core";

const BASE = process.argv[2] || "https://127.0.0.1/";
const PAGES = [
  ["today", ["Total value", "Portfolio value", "Open positions", "Engine schedule", "Latest fills", "Desk"]],
  ["paper/CRYPTO_DIP_REVERSAL", ["Crypto dip-reversal", "10 coins", "Account value", "Open positions", "Closed trades"]],
  ["binance", ["Binance demo account", "Trades on Binance", "Waiting stop / target orders"]],
  ["paper/BINANCE_DEMO", ["Crypto on Binance demo", "Open positions", "Closed trades"]],
  ["paper/RESULTS_GAP", ["Equity: results gap, drift, momentum", "Account value", "Open positions", "Closed trades"]],
  ["results", ["Saved results", ["Where the money went", "Play from start"]]],   // [a, b] = either text: with no saved runs the page shows the shipped example (2026-11-18)
  ["new", ["Backtest builder", "What to test", "Money, fees and slippage", "Run backtest", "(data from "]],   // the Year list labels the strategy's own data start (2026-10-30 QA)
];
const SIZES = [["desktop", 1440, 900], ["phone", 390, 844]];

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/snap/bin/chromium", args: ["--no-sandbox"] });
const failures = [];
for (const [size, width, height] of SIZES) {
  const ctx = await browser.newContext({ viewport: { width, height }, ignoreHTTPSErrors: true });
  for (const [route, texts] of PAGES) {
    const page = await ctx.newPage();
    const errors = [];
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(`${BASE}#/${route}`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1500);
    const body = await page.textContent("body");
    for (const t of texts) if (![].concat(t).some((x) => body.includes(x))) failures.push(`${size} #/${route}: missing "${[].concat(t).join('" or "')}"`);
    for (const e of errors) failures.push(`${size} #/${route}: console error: ${e.slice(0, 160)}`);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (size === "phone" && overflow > 1) failures.push(`${size} #/${route}: page scrolls sideways by ${overflow}px`);
    console.log(`${failures.length ? "…" : "ok"} ${size.padEnd(7)} #/${route}`);
    await page.close();
  }
  await ctx.close();
}
// Ctrl+K quick search: type an account name, press Enter, land on that account
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ignoreHTTPSErrors: true });
  const page = await ctx.newPage();
  await page.goto(`${BASE}#/today`); await page.waitForLoadState("networkidle");
  await page.getByText("Equity: results gap, drift, momentum").first().waitFor({ timeout: 10000 });   // accounts loaded (the 3D Desk loads more first)
  await page.keyboard.press("Control+k");
  await page.waitForSelector(".pal input", { timeout: 5000 }).catch(() => failures.push("Ctrl+K did not open the search"));
  await page.keyboard.type("gap"); await page.keyboard.press("Enter"); await page.waitForTimeout(800);
  const hash = await page.evaluate(() => location.hash);
  if (hash !== "#/paper/RESULTS_GAP") failures.push(`Ctrl+K "gap" + Enter went to ${hash}, expected #/paper/RESULTS_GAP`);
  console.log(`${hash === "#/paper/RESULTS_GAP" ? "ok" : "…"} Ctrl+K search`);
  await ctx.close();
}
// Page tabs: clicking a tab opens its page and marks it as the current one (desktop: under the top bar; phone: at the bottom)
for (const [w, h] of [[1440, 900], [390, 844]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, ignoreHTTPSErrors: true });
  const page = await ctx.newPage();
  await page.goto(`${BASE}#/today`); await page.waitForLoadState("networkidle");
  await page.click('nav[aria-label="Pages"] a[href="#/new"]'); await page.waitForTimeout(600);
  const hash = await page.evaluate(() => location.hash);
  const current = await page.getAttribute('nav[aria-label="Pages"] a[href="#/new"]', "aria-current");
  const box = await page.locator('nav[aria-label="Pages"]').boundingBox();
  const placed = w < 768 ? box.y > h - 120 : box.y < 140;
  const ok = hash === "#/new" && current === "page" && placed;
  if (!ok) failures.push(`page tabs at ${w}px: went to ${hash}, aria-current ${current}, tabs at y=${Math.round(box.y)}`);
  console.log(`${ok ? "ok" : "…"} page tabs ${w}px`);
  await ctx.close();
}
// Strategy dropdown: opens, ticks a second equity strategy (button shows 2 + the one-account note), Escape closes it
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ignoreHTTPSErrors: true });
  const page = await ctx.newPage();
  await page.addInitScript(() => localStorage.setItem("lastBacktest", JSON.stringify({ market: "equity", strategies: ["results_gap"] })));
  await page.goto(`${BASE}#/new`); await page.waitForLoadState("networkidle");
  await page.click("#strategy");
  await page.locator(".msel-opt", { hasText: "earnings_drift" }).click();
  const count = await page.locator(".msel-count").textContent().catch(() => "");
  const note = await page.getByText("Tested as ONE account").count();
  await page.keyboard.press("Escape"); await page.waitForTimeout(150);
  const closed = (await page.locator(".msel-list").count()) === 0;
  const ok = count === "2" && note > 0 && closed;
  if (!ok) failures.push(`strategy dropdown: count "${count}", one-account note ${note}, closed after Escape ${closed}`);
  console.log(`${ok ? "ok" : "…"} strategy dropdown (tick two, Escape closes)`);
  await ctx.close();
}
await browser.close();
if (failures.length) { console.error(`\n${failures.length} problem(s):\n- ${failures.join("\n- ")}`); process.exit(1); }
console.log(`\nAll ${PAGES.length * SIZES.length} page checks + the search, page-tab and strategy-dropdown checks passed`);
