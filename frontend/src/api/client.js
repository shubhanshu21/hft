// No admin token since 2026-11-18 (user's choice): every call is a plain fetch; the server's error text is shown as-is.
async function request(path, options = {}) {
  const res = await fetch(path, options);
  const body = await res.json().catch(() => ({}));
  if (res.ok) return body;
  throw new Error(body.error ?? `Request failed (${res.status})`);
}

export const listStrategies = () => request("/api/strategies");
export const listRuns = () => request("/api/backtests");
export const getRun = (id) => request(`/api/backtests/${id}`);
export const renameRun = (id, label) => request(`/api/backtests/${id}/label`, { method: "POST", body: JSON.stringify({ label }) });
export const getOverview = () => request("/api/overview");
export const getPaper = (account) => request(`/api/paper${account ? `?account=${encodeURIComponent(account)}` : ""}`);
export const moveMoney = (account, kind, amount, note) => request("/api/paper/money", { method: "POST", body: JSON.stringify({ account, kind, amount, note }) });
export const resetPaper = (account, confirm) => request("/api/paper/reset", { method: "POST", body: JSON.stringify({ account, confirm }) });
export const deleteRun = (id) => request(`/api/backtests/${id}`, { method: "DELETE" });
export const clearRuns = () => request("/api/backtests", { method: "DELETE" });
export const startRun = (params) => request("/api/backtests", { method: "POST", body: JSON.stringify(params) });

/** Finished example runs shipped with the site (public/data). Same result shape as an API run. */
export async function listSamples() {
  const res = await fetch("data/index.json");
  return res.ok ? res.json() : [];
}
export const getSample = (file) => fetch(`data/${file}`).then((r) => r.json());
export const getBinanceDemo = () => request("/api/binance-demo");
export const saveTaxSettings = (s) => request("/api/tax/settings", { method: "POST", body: JSON.stringify(s) });
