import { inr, inrShort, signed } from "./format.js";

/** The steps from the starting money to what you keep: [{ label, hint, kind, lo, hi, amount }] on one shared rupee scale.
 *  Crypto runs carry final_pretax (the gap to final_equity is the income tax); MCX runs have no tax line.
 *  2026-10-24: replaces the old "Costs" card, which mixed before-tax and after-tax numbers and confused the user. */
export function moneySteps(m) {
  if (m.gross_profit == null || m.start_capital == null) return [];
  const S = m.start_capital, G = m.gross_profit, slip = m.slippage ?? 0;
  const pre = m.final_pretax ?? m.final_equity;
  const fees = m.final_pretax != null ? G - (pre - S) - slip : (m.fees ?? 0);
  const tax = pre - m.final_equity;
  const steps = [{ label: "You started with", short: "Started", kind: "base", lo: 0, hi: S, amount: inr(S) }];
  let x = S;
  steps.push({ label: "Profit from price moves", short: "Price moves", hint: "what the trades earned before fees", kind: G >= 0 ? "gain" : "loss", lo: Math.min(x, x + G), hi: Math.max(x, x + G), amount: signed(G) });
  x += G;
  steps.push({ label: "Fees + funding paid", short: "Fees", hint: "exchange fees, GST, funding", kind: "loss", lo: x - fees, hi: x, amount: signed(-fees) });
  x -= fees;
  if (slip > 0.5) { steps.push({ label: "Slippage", short: "Slippage", hint: "worse fills than the quoted price", kind: "loss", lo: x - slip, hi: x, amount: signed(-slip) }); x -= slip; }
  if (tax > 0.5) {
    steps.push({ label: "Your money before income tax", short: "Before tax", kind: "base", lo: 0, hi: pre, amount: inr(pre) });
    // the gap before -> after tax = tax paid + the growth that money would have made if it had stayed invested (2026-12-12)
    const paid = Math.min(m.tax_paid ?? tax, tax), lost = tax - paid;
    steps.push({ label: "Income tax paid", short: "Tax paid", hint: m.tax_mode === "strict" ? "strict crypto rule" : "as per Indian law, see the table by year", kind: "loss", lo: pre - paid, hi: pre, amount: signed(-paid) });
    if (lost > 0.5) steps.push({ label: "Growth lost to tax", short: "Lost growth", hint: "what the tax money would have earned if it had stayed in the account", kind: "loss", lo: pre - tax, hi: pre - paid, amount: signed(-lost) });
  }
  steps.push({ label: "You keep", short: "You keep", kind: "total", lo: 0, hi: m.final_equity, amount: inr(m.final_equity), final: true });
  // each bar's label in short form (full amount in the hover title)
  return steps.map((x) => ({ ...x, short_amount: inrShort(x.kind === "loss" ? -(x.hi - x.lo) : x.hi - x.lo, x.kind === "gain") }));
}
