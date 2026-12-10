import { useOverview } from "../../hooks/useOverview.js";
import { tickerItems } from "../../lib/overview.js";
import { inr, signed } from "../../lib/format.js";

const BOX = "group min-w-0 flex-1 overflow-hidden whitespace-nowrap text-[13px] font-semibold text-slate-300 mask-x-from-90% mask-x-to-100%";

/** The scrolling price tape in the top bar: total, each paper account, each open trade. Pauses on hover. */
export default function Ticker() {
  const { data } = useOverview();
  const items = tickerItems(data);
  if (!items.length) return <div className={BOX} aria-hidden="true"><span className="pl-5">Loading prices…</span></div>;
  const one = items.map((x, i) => (
    <span key={i}><b className="mr-1.5 text-white">{x.label}</b>{x.value != null && <>{inr(x.value)} </>}
      {x.change != null && <span className={x.change >= 0 ? "text-emerald-400" : "text-rose-400"}>{x.kind === "pct" ? `${x.change >= 0 ? "+" : ""}${x.change.toFixed(1)}%` : signed(x.change)}</span>}</span>
  ));
  return (
    <div className={BOX} role="marquee" aria-label="Paper accounts and open trades">
      <div className="inline-flex animate-tape gap-9 py-2 pl-5 group-hover:[animation-play-state:paused] motion-reduce:animate-none">{one}{one}{one}{one}</div>
    </div>
  );
}
