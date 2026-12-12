/** Filters, sorting and totals for the account page's tables (2026-12-04). Works for closed trades (net_pnl, exit_dt) and open
 *  positions (profit_now, entry_time). */
const pnl = (r) => r.net_pnl ?? r.profit_now ?? 0;
const when = (r) => new Date(r.exit_dt ?? r.entry_time ?? r.entry_dt ?? 0).getTime();

/** q: part of the name; strategy: "all" or a strategy name; result: "all" | "won" | "lost"; days: 0 = all time, else the last N days. */
export function filterRows(rows, { q = "", strategy = "all", result = "all", days = 0, now = new Date() } = {}) {
  const s = q.trim().toUpperCase(), since = days ? now.getTime() - days * 86400000 : -Infinity;
  return rows.filter((r) => (!s || String(r.symbol).toUpperCase().includes(s))
    && (strategy === "all" || r.strategy === strategy)
    && (result === "all" || (result === "won" ? pnl(r) > 0 : pnl(r) <= 0))
    && when(r) >= since);
}

const ORDER = { newest: (a, b) => when(b) - when(a), profit: (a, b) => pnl(b) - pnl(a), loss: (a, b) => pnl(a) - pnl(b),
                name: (a, b) => String(a.symbol).localeCompare(String(b.symbol)) };
export const sortRows = (rows, by = "newest") => [...rows].sort(ORDER[by] ?? ORDER.newest);

// dividend rows (2026-12-12) are cash paid on a holding, not trades: counted in the money, not in trades / wins
const isDiv = (r) => r.exit_reason === "dividend";
export const totals = (rows) => ({ n: rows.filter((r) => !isDiv(r)).length, won: rows.filter((r) => !isDiv(r) && pnl(r) > 0).length,
  net: Math.round(rows.reduce((a, r) => a + pnl(r), 0)) });
