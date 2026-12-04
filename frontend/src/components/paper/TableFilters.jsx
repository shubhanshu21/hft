import Icon from "../ui/Icon.jsx";
import Pager from "../ui/Pager.jsx";

/** Filter bar for the account page's tables (2026-12-04, user: "add proper filters paginations"): search, strategy, won / lost,
 *  period, sort and rows per page. `f` is the filter state, `set(key, value)` changes one and goes back to page 1. */
export const FILTERS = { q: "", strategy: "all", result: "all", days: 0, sort: "newest", size: 10 };
export const STRATEGY = {                                   // short name + colour of each strategy's chip
  results_gap: ["Results gap", "#059669"], earnings_drift: ["Earnings drift", "#d97706"], momentum_12_1: ["Momentum", "#2563eb"],
  dip_reversal: ["Dip reversal", "#7c3aed"], nr7_breakout: ["Quiet-day breakout", "#64748b"], d55_breakout: ["55-day high", "#0891b2"],
};

/** Rows per page + the page buttons, under a table (the size choice shows once there is more than one page of rows). */
export function TableFoot({ f, set, paged }) {
  return (
    <div className="tf-foot">
      {paged.total > 10 && <select aria-label="Rows per page" value={f.size} onChange={(e) => set("size", Number(e.target.value))}>
        {[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n} per page</option>)}
      </select>}
      <Pager paged={paged} />
    </div>
  );
}

export default function TableFilters({ f, set, strategies, noun, words = ["Won", "Lost"], periodWord = "Sold" }) {
  const active = f.q || f.strategy !== "all" || f.result !== "all" || f.days;
  return (
    <div className="tf">
      <label className="tf-q"><Icon name="search" size={15} /><input type="search" value={f.q} placeholder={`Find a ${noun.toLowerCase()}`}
        aria-label={`Find a ${noun.toLowerCase()}`} onChange={(e) => set("q", e.target.value)} /></label>
      {strategies.length > 1 && (
        <div className="tf-chips" role="group" aria-label="Strategy">
          <button type="button" className={f.strategy === "all" ? "on" : ""} aria-pressed={f.strategy === "all"} onClick={() => set("strategy", "all")}>All</button>
          {strategies.map((s) => (
            <button key={s} type="button" className={f.strategy === s ? "on" : ""} aria-pressed={f.strategy === s} style={{ "--sc": STRATEGY[s]?.[1] ?? "#64748b" }}
              onClick={() => set("strategy", s)}><i />{STRATEGY[s]?.[0] ?? s}</button>))}
        </div>)}
      <div className="tf-seg" role="group" aria-label="Result">
        {[["all", "All"], ["won", words[0]], ["lost", words[1]]].map(([k, l]) => (
          <button key={k} type="button" className={`${f.result === k ? "on" : ""} ${k}`} aria-pressed={f.result === k} onClick={() => set("result", k)}>{l}</button>))}
      </div>
      <select aria-label={`${periodWord} when`} title={`${periodWord} when`} value={f.days} onChange={(e) => set("days", Number(e.target.value))}>
        <option value={0}>Any time</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
      </select>
      <select aria-label="Sort" value={f.sort} onChange={(e) => set("sort", e.target.value)}>
        <option value="newest">Newest first</option><option value="profit">Biggest profit first</option>
        <option value="loss">Biggest loss first</option><option value="name">Name A to Z</option>
      </select>
      {active ? <button type="button" className="tf-clear" onClick={() => set(null)}>Clear filters</button> : null}
    </div>
  );
}
