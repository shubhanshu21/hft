/** Profit / loss in rupees by day for the account chart (2026-12-04, user's request).
 * rows: [[day, booked money]]; initial: money put in today (start money + every top-up); deposits: [[day, amount]].
 * A top-up raises the money put in from its own day, so it never shows as profit. */
export function pnlByDay(rows, initial, deposits = []) {
  const start = initial - deposits.reduce((a, [, x]) => a + x, 0);
  return rows.map(([time, booked]) => ({
    time, value: Math.round(booked - start - deposits.filter(([d]) => d <= time).reduce((a, [, x]) => a + x, 0)),
  }));
}

/** What that day made or lost (null for the first day). */
export function dayChange(series, time) {
  const i = series.findIndex((p) => p.time === time);
  return i > 0 ? series[i].value - series[i - 1].value : null;
}

/** The chart library reports a hovered day as "YYYY-MM-DD" or as {year, month, day}: one string either way. */
export const dayKey = (t) => (typeof t === "string" ? t : `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`);
