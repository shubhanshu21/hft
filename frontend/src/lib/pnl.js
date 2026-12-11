/** Profit / loss in rupees by day for the account chart (2026-12-04, user's request).
 * rows: [[day, booked money]]; initial: money put in today (start money + every top-up); deposits: [[day, amount]].
 * A top-up raises the money put in from its own day, so it never shows as profit. */
export function pnlByDay(rows, initial, deposits = []) {
  const start = initial - deposits.reduce((a, [, x]) => a + x, 0);
  // a row with its snapshot time (3rd item) counts only top-ups made before that time (2026-12-11: an 18:49 top-up showed as a
  // Rs2.3L loss in the 15:26 snapshot); a day-only row (the backtest line) counts the whole day's top-ups
  const before = (at, time, ts) => (ts ? String(at) <= ts : String(at).slice(0, 10) <= time);
  return rows.map(([time, booked, ts]) => ({
    time, value: Math.round(booked - start - deposits.filter(([at]) => before(at, time, ts)).reduce((a, [, x]) => a + x, 0)),
  }));
}

/** What that day made or lost (null for the first day). */
export function dayChange(series, time) {
  const i = series.findIndex((p) => p.time === time);
  return i > 0 ? series[i].value - series[i - 1].value : null;
}

/** The chart library reports a hovered day as "YYYY-MM-DD" or as {year, month, day}: one string either way. */
export const dayKey = (t) => (typeof t === "string" ? t : `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`);

/** The money in / out ledger (2026-12-10): putIn = money put in now (start + every move); moves = [{at, amount (+ in / - out), note}]
 *  oldest first; startAt = when the account started. Rows newest first, each with the money put in after it. */
export function ledgerRows(putIn, moves, startAt) {
  let after = putIn - moves.reduce((a, m) => a + m.amount, 0);
  const rows = [{ day: String(startAt ?? "").slice(0, 10), kind: "start", amount: after, note: "starting money", after }];
  for (const m of moves) {
    after += m.amount;
    rows.push({ day: m.at.slice(0, 10), kind: m.amount >= 0 ? "in" : "out", amount: m.amount, note: m.note, after });
  }
  return rows.reverse();
}

/** Account chart rows [day, money, time] (2026-12-11): booked money + the open trades' profit saved nightly on the snapshot (none saved
 *  = booked only); today's point = the live value (booked + open now, priced every minute). */
export function chartRows(equity, today, live, now = new Date().toISOString()) {
  const rows = equity.map((e) => [e.date, e.current_capital + (e.open_pnl ?? 0), e.ts]);
  if (live != null && rows.length && rows[rows.length - 1][0] === today) rows[rows.length - 1] = [today, live, now];
  return rows;
}
