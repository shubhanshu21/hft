export const inr = (v) => (v < 0 ? "-" : "") + "₹" + Math.abs(Math.round(v)).toLocaleString("en-IN");
export const signed = (v) => (v >= 0 ? "+" : "-") + "₹" + Math.abs(Math.round(v)).toLocaleString("en-IN");
// "₹21.13 Cr" / "₹5.35 L": short enough for chart labels (full figure stays in the hover title)
export const inrShort = (v, sign = false) => {
  const a = Math.abs(v), s = v < 0 ? "-" : sign ? "+" : "";
  return s + (a >= 1e7 ? `₹${(a / 1e7).toFixed(2)} Cr` : a >= 1e5 ? `₹${(a / 1e5).toFixed(2)} L` : "₹" + Math.round(a).toLocaleString("en-IN"));
};
export const tone = (v) => (v >= 0 ? "up" : "down");
const parse = (s) => new Date(s + "T00:00:00");
export const longDate = (s) => parse(s).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
export const shortDate = (s) => parse(s).toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
export const monthName = (s) => parse(s).toLocaleDateString("en-GB", { month: "short" });
export const pct = (v, d = 1) => `${v >= 0 ? "+" : ""}${v.toFixed(d)}%`;
/** A quantity people can read: whole numbers from 1,000 up, 2 decimals from 1, otherwise up to 4 significant digits (0.0123). */
export const qty = (q) => {
  if (q == null || Number.isNaN(+q)) return "-";
  const a = Math.abs(+q);
  const d = a >= 1000 ? 0 : a >= 1 ? 2 : 4;
  return (+q).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: 0 });
};
/** A price: 4 decimals under 10 (DOGE 0.0908 must not read 0.09), 2 above. */
export const price = (p) => (p == null || Number.isNaN(+p) ? "-" : (+p).toFixed(Math.abs(+p) < 10 ? 4 : 2));
/** The engine's exit codes in plain words. */
const WHY = { exit_signal: "price bounced back (exit signal)", stop: "stop-loss hit", target: "target hit", time: "held 24 hours (time limit)",
  monthly_rebalance: "monthly rebalance", "Monthly rebalance": "monthly rebalance", rebalance_dropped: "dropped from the top 3",
  rebalance_resize: "resized at the 2-weekly check", roll_before_expiry: "switched to the next contract",
  dividend: "dividend paid on the holding", disaster_stop: "fell 10% -- disaster stop", missed_exit: "sold late (missed sale)",
  end_of_day: "day trade, sold at 15:20", kept_as_swing: "kept as a swing holding", "Roll before expiry": "switched to the next contract" };
export const whyText = (w) => (w == null ? "" : WHY[w] ?? String(w).replace(/_/g, " "));

/** Amount + caption for an account card. The selected card shows the same live value as the big number below it (booked +
 *  open trades); other cards only know their booked money, so they say "booked" while trades are open. */
export const walletAmount = (a, selected, liveValue) => {
  if (selected && liveValue != null) return { amount: liveValue, note: `${a.open} open` };
  return { amount: a.booked, note: a.open ? `booked · ${a.open} open` : "0 open" };
};

/** "2026-10-28" -> "28 Oct 2026" (date inputs show the browser's format, often US month/day; this line says it plainly). */
export const niceDate = (iso) => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso || "")) return "";
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
};

// A rupee amount in Indian words for the big headline figures (2026-12-11): 14582510 -> "1 crore 45 lakh 82 thousand 510 rupees".
export function inrWords(v) {
  if (v == null || !Number.isFinite(+v)) return "";
  let n = Math.round(Math.abs(+v));
  const parts = [];
  for (const [size, name] of [[1e7, "crore"], [1e5, "lakh"], [1e3, "thousand"]]) {
    const k = Math.floor(n / size);
    if (k) { parts.push(`${k.toLocaleString("en-IN")} ${name}`); n -= k * size; }
  }
  if (n || !parts.length) parts.push(String(n));
  return `${v < 0 ? "minus " : ""}${parts.join(" ")} rupees`;
}
