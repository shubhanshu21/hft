import { useOverview } from "../../hooks/useOverview.js";
import { statusTone } from "../../lib/overview.js";

/** Thin bottom bar: engine health, when the numbers were refreshed, and the reminder that this is paper money. Hidden on a phone. */
export default function StatusBar() {
  const { data, error, at } = useOverview();
  const bad = (data?.accounts ?? []).filter((a) => a.error || statusTone(a.engine) === "bad");
  const sick = bad.length || error;
  return (
    <footer className="sticky bottom-0 z-10 flex items-center gap-6 border-t border-gray-200 bg-white px-8 py-2 text-xs font-semibold text-gray-500 max-md:hidden">
      <span className={`inline-flex items-center gap-2 ${sick ? "text-rose-600" : "text-emerald-600"}`}><i className={`size-2 rounded-full ${sick ? "bg-rose-500" : "bg-emerald-500"}`} />
        {error ? "Prices unavailable" : bad.length ? `${bad.map((a) => a.label).join(", ")}: needs attention` : "All engines running"}</span>
      <span>{at ? `Updated ${at.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" })} IST · every minute` : "Loading…"}</span>
      <span className="ml-auto">Paper trading · no real orders · <kbd className="rounded border font-sans border-gray-300 px-1 text-gray-700 opacity-100">Ctrl K</kbd> search ·{" "}
        <a className="text-indigo-600" href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">Charts by TradingView</a></span>
    </footer>
  );
}
