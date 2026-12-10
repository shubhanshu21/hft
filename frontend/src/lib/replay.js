import { qty } from "./format.js";
/** Helpers over a replay result: { days, equity, events, pos, bars, metrics }. */

/** Totals of everything that closed up to (and including) day index `upto`. */
export function tally(result, upto) {
  let n = 0, wins = 0, profit = 0, fees = 0, slippage = 0;
  for (let k = 0; k <= upto; k++) for (const e of result.events[k]) {
    if (e.t !== "sell") continue;
    n++; wins += e.pnl > 0; profit += e.pnl; fees += e.fees; slippage += e.slip ?? 0;
  }
  return { n, wins, profit, fees, slippage };
}

/** The change since the start on day `at`, split into sold trades, open trades and tax (2026-11-21). Without tax in the result the open
 *  trades are simply whatever is not sold profit (as before). With tax (crypto: metrics.tax_mode business/strict) the open trades are
 *  valued at that day's close from the candles, and the rest of the gap is the tax -- it used to show as a "loss on open trades". */
export function splitChange(result, at) {
  const start = result.metrics?.start_capital ?? result.equity[0];
  const change = result.equity[at] - start, sold = tally(result, at).profit, held = result.pos[at] ?? [];
  const taxed = !!result.tax || ["business", "strict"].includes(result.metrics?.tax_mode);
  if (!taxed) return { sold, open: change - sold, tax: 0, nOpen: held.length };
  const open = held.reduce((s, p) => { const c = result.bars?.[p.sym]?.[at]?.[3]; return s + (c != null ? p.q * (c - p.e) : 0); }, 0);
  return { sold, open, tax: change - sold - open, nOpen: held.length };
}

/** Symbols that have candles in this result. */
export const symbolsWithBars = (result) => Object.keys(result.bars ?? {});

/** The symbol the price chart should follow on day `at`: an open holding, else the latest trade, else the first symbol. */
export function followedSymbol(result, at) {
  const held = result.pos[at]?.[0]?.sym;
  if (held) return held;
  for (let k = at; k >= 0; k--) { const e = result.events[k][0]; if (e) return e.sym; }
  return symbolsWithBars(result)[0] ?? null;
}

/** Buy / sell markers of one symbol up to day `upto`: [{ i, t, price, pnl }]. */
export function markersFor(result, sym, upto) {
  const out = [];
  for (let k = 0; k <= upto; k++) for (const e of result.events[k]) if (e.sym === sym) out.push({ i: k, t: e.t, price: e.px, pnl: e.pnl });
  return out;
}

/**
 * Round trips per symbol up to day `upto`: [{ sym, i0, i1, entry, exit, pnl, why }] (i1 / exit / pnl are null while still open).
 * One position per symbol at a time, so each sell closes that symbol's latest buy.
 */
export function tradesBySymbol(result, upto) {
  const open = {}, bySym = {};
  const key = (e) => `${e.strat ?? ""}|${e.sym}`;            // several strategies in one run can hold the same stock (2026-12-10)
  for (let k = 0; k <= upto; k++) for (const e of result.events[k]) {
    if (e.t === "buy" && open[key(e)]) open[key(e)].adds.push({ i: k, px: e.px, q: e.q });          // pyramiding: a second buy into the same trade
    else if (e.t === "buy") open[key(e)] = { sym: e.sym, strat: e.strat ?? null, side: e.side ?? "long", i0: k, i1: null, entry: e.px, qty: e.q, soldQty: null, stop: e.stop ?? null, exit: null, pnl: null, why: null, adds: [] };
    else if (open[key(e)]) {
      const t = { ...open[key(e)], i1: k, exit: e.px, soldQty: e.q, pnl: e.pnl, why: e.why, fees: e.fees, days: e.days, hours: e.hours };
      (bySym[e.sym] ??= []).push(t);
      delete open[key(e)];
    }
  }
  for (const t of Object.values(open)) (bySym[t.sym] ??= []).push(t);
  return bySym;
}

/** A quantity as people read it: shares for stocks; for MCX futures results (result.lots) "2 lots · 20 barrels" (short: "2 lots"). */
export function qtyText(result, sym, q, short = false) {
  const l = result?.lots?.[sym];
  if (q == null) return "-";
  if (!l) return qty(q);
  const lots = Math.round(q / l.q_per_lot);
  const amount = +(lots * l.per_lot).toFixed(2);
  const unit = l.unit === "tonne" && amount !== 1 ? "tonnes" : l.unit;
  const head = `${lots} lot${lots === 1 ? "" : "s"}`;
  return short ? head : `${head} · ${amount.toLocaleString("en-IN")} ${unit}`;
}

/** Column heading for quantities: "Lots" for futures results, else "Shares". */
export const qtyHeader = (result) => (result?.lots ? "Lots" : result?.unit === "coin" ? "Coins" : "Shares");
/** What one traded thing is called in this result: "coin" (crypto), "commodity" (MCX lots) or "stock". */
export const unitNoun = (result) => result?.unit ?? (result?.lots ? "commodity" : "stock");
/** How long a trade was held, in the unit that reads best: "3 h" under two days, else "5 d". */
export const heldText = (t) => (t == null ? "-" : t.hours != null ? (t.hours < 48 ? `${t.hours < 1 ? "<1" : Math.round(t.hours)} h` : `${Math.round(t.hours / 24)} d`) : t.days != null ? `${t.days} d` : "-");
