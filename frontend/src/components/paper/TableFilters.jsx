import Icon from "../ui/Icon.jsx";
import Pager from "../ui/Pager.jsx";
import { segBtn } from "../../lib/ui.js";

/** the small grey track of the strategy / result buttons, and the filter bar's select boxes */
const TRACK = "inline-flex gap-1 rounded-[10px] border border-line bg-panel-2 p-[3px]";
const SELECT = "h-9 min-h-0 rounded-[9px] border-line px-2 py-0 text-sm font-semibold text-fg-2 max-sm:min-w-0 max-sm:flex-[1_1_30%]";

/** Filter bar for the account page's tables (2026-12-04, user: "add proper filters paginations"): search, strategy, won / lost,
 *  period, sort and rows per page. `f` is the filter state, `set(key, value)` changes one and goes back to page 1. */
export const FILTERS = { q: "", strategy: "all", result: "all", days: 0, sort: "newest", size: 10 };
export const STRATEGY = {                                   // short name + colour of each strategy's chip
  results_gap: ["Results gap", "#059669"], earnings_drift: ["Earnings drift", "#d97706"], momentum_12_1: ["Momentum", "#2563eb"],
  dip_reversal: ["Dip reversal", "#7c3aed"],
};

/** Rows per page + the page buttons, under a table (the size choice shows once there is more than one page of rows). */
export function TableFoot({ f, set, paged }) {
  return (
    <div className="flex flex-wrap items-center justify-end gap-2.5">
      {paged.total > 10 && <select className="mt-2.5 h-8 min-h-0 rounded-lg border-line px-2 py-0 text-sm font-semibold text-fg-2" aria-label="Rows per page" value={f.size} onChange={(e) => set("size", Number(e.target.value))}>
        {[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n} per page</option>)}
      </select>}
      <Pager paged={paged} className="pt-2.5" />
    </div>
  );
}

export default function TableFilters({ f, set, strategies, noun, words = ["Won", "Lost"], periodWord = "Sold" }) {
  const active = f.q || f.strategy !== "all" || f.result !== "all" || f.days;
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2">
      <label className="flex h-9 flex-[0_1_220px] items-center gap-1.5 rounded-[9px] border border-line bg-panel px-2.5 text-muted focus-within:border-accent focus-within:shadow-[0_0_0_3px_var(--accent-bg)] max-sm:flex-[1_1_100%]"><Icon name="search" size={15} /><input className="w-full min-w-0 border-0 bg-transparent text-sm text-fg outline-0" type="search" value={f.q} placeholder={`Find a ${noun.toLowerCase()}`}
        aria-label={`Find a ${noun.toLowerCase()}`} onChange={(e) => set("q", e.target.value)} /></label>
      {strategies.length > 1 && (
        <div className={`${TRACK} max-sm:max-w-full max-sm:overflow-x-auto`} role="group" aria-label="Strategy">
          <button type="button" className={segBtn(f.strategy === "all", true)} aria-pressed={f.strategy === "all"} onClick={() => set("strategy", "all")}>All</button>
          {strategies.map((s) => (
            <button key={s} type="button" className={segBtn(f.strategy === s, true)} aria-pressed={f.strategy === s} style={{ "--sc": STRATEGY[s]?.[1] ?? "#64748b" }}
              onClick={() => set("strategy", s)}><i className="size-[7px] rounded-full bg-(--sc)" />{STRATEGY[s]?.[0] ?? s}</button>))}
        </div>)}
      <div className={TRACK} role="group" aria-label="Result">
        {[["all", "All"], ["won", words[0]], ["lost", words[1]]].map(([k, l]) => (
          <button key={k} type="button" className={`${segBtn(f.result === k, true)} ${f.result === k && k !== "all" ? (k === "won" ? "text-gain!" : "text-loss!") : ""}`} aria-pressed={f.result === k} onClick={() => set("result", k)}>{l}</button>))}
      </div>
      <select className={SELECT} aria-label={`${periodWord} when`} title={`${periodWord} when`} value={f.days} onChange={(e) => set("days", Number(e.target.value))}>
        <option value={0}>Any time</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
      </select>
      <select className={SELECT} aria-label="Sort" value={f.sort} onChange={(e) => set("sort", e.target.value)}>
        <option value="newest">Newest first</option><option value="profit">Biggest profit first</option>
        <option value="loss">Biggest loss first</option><option value="name">Name A to Z</option>
      </select>
      {active ? <button type="button" className="min-h-8 border-0 bg-transparent text-sm font-semibold text-accent hover:bg-transparent hover:text-accent-hover" onClick={() => set(null)}>Clear filters</button> : null}
    </div>
  );
}
