/** Which result the Results page opens on, and how the run list is grouped (2026-10-29: it used to open on an example of a strategy
 *  that was removed weeks earlier). Runs arrive newest first from the API; `live` = the strategy is paper traded now. */
export function defaultRunKey(runId, runs, samples) {
  if (runId) return runId;
  const live = runs.find((r) => r.live);
  if (live) return live.id;
  if (runs[0]) return runs[0].id;
  return samples[0] ? `sample:${samples[0].file}` : "";
}

export function groupRuns(runs, samples) {
  return [
    { label: "Live strategies", items: runs.filter((r) => r.live).map((r) => ({ key: r.id, run: r })) },
    { label: "Other saved runs", items: runs.filter((r) => !r.live).map((r) => ({ key: r.id, run: r })) },
    { label: "Old examples", items: samples.map((s) => ({ key: `sample:${s.file}`, sample: s })) },
  ].filter((g) => g.items.length);
}

// Dates the Backtest form opens with, from the last run's saved {start, end, year}: To is today (a remembered To went stale),
// except a past full year picked from the Year list; "Last 12 months" rolls forward with it. today = "YYYY-MM-DD".
export function openDates(saved, today) {
  if (!saved?.start || !saved?.end) return null;
  if (/^\d{4}$/.test(saved.year ?? "") && +saved.year < +today.slice(0, 4)) return { start: saved.start, end: saved.end };
  if (saved.year === "12m") { const d = new Date(`${today}T00:00:00Z`); d.setUTCDate(d.getUTCDate() - 365); return { start: d.toISOString().slice(0, 10), end: today }; }
  return { start: saved.start, end: today };
}

// Saved-run line for the Research list (2026-12-10): start money + main settings, and `old` when the run was made before a rule
// change that moves its numbers -- no income tax (before 10 Dec 2026) or several equity strategies added as separate money
// (before the one-pot replay, commit 6ad12aa).
const ONE_POT_FROM = "2026-12-10T18:14:35+00:00";
export function runNote(r) {
  const p = r?.params ?? {}, bits = [];
  if (p.capital) bits.push(`₹${p.capital >= 1e5 ? `${+(p.capital / 1e5).toFixed(2)}L` : Math.round(p.capital).toLocaleString("en-IN")}`);
  const lev = p.leverage ?? p.parts?.find((x) => x.strategy === "results_gap")?.params?.leverage;
  if (lev) bits.push(`${lev}x`);
  bits.push(!p.tax ? "before tax" : p.tax === "none" ? "tax off" : "after tax");
  const why = [!p.tax && "made before income tax", !!p.parts?.length && (r.created ?? "") < ONE_POT_FROM && "strategies had separate money, not one pot"].filter(Boolean);
  return { text: bits.join(" · "), old: why.length > 0, why: why.join("; ") };
}

// Two saved runs side by side on Research (2026-12-10): rows of [label, a, b] from each run's list metrics; "-" when missing.
export function compareRows(a, b) {
  const L = (v) => v == null ? "-" : `₹${Math.round(v).toLocaleString("en-IN")}`, P = (v) => v == null ? "-" : `${v > 0 ? "+" : ""}${(+v).toFixed(1)}%`;
  const rows = [["Start money", (m) => L(m.start_capital)], ["End, after tax", (m) => L(m.final_equity)], ["End, before tax", (m) => L(m.final_pretax ?? m.final_equity)],
    ["Tax paid", (m) => L(m.tax_paid)], ["Return a year", (m) => P(m.cagr_pct)], ["Worst fall", (m) => P(m.max_drawdown_pct)],
    ["Trades", (m) => m.trades ?? "-"], ["Won", (m) => P(m.win_rate_pct)]];
  return [["Dates", dates2(a), dates2(b)], ...rows.map(([k, f]) => [k, f(a?.metrics ?? {}), f(b?.metrics ?? {})])];
}
const dates2 = (r) => `${r?.params?.start ?? "?"} → ${r?.params?.end ?? "?"}`;

// A run's account value as % change from its first value, one point per day (last value of a day), for CompareChart.
export function growthLine(result) {
  const eq = result?.equity ?? [], days = result?.days ?? [], out = new Map();
  if (!eq.length || !eq[0]) return [];
  days.forEach((d, i) => out.set(String(d).slice(0, 10), (eq[i] / eq[0] - 1) * 100));
  return [...out].map(([time, value]) => ({ time, value }));
}
