import { heldText, qtyText } from "../../lib/replay.js";
import { inr, price, shortDate, signed, tone, whyText } from "../../lib/format.js";
import Pager from "../ui/Pager.jsx";

export const STRAT_NAME = { results_gap: "Results gap", earnings_drift: "Earnings drift", momentum_12_1: "Momentum" };
import { usePaged } from "../../hooks/usePaged.js";
import { NONE } from "../../lib/ui.js";

const PILL = { open: "bg-accent-bg text-accent", win: "bg-gain-bg text-gain", loss: "bg-loss-bg text-loss" };

/** Every trade as ONE row (2026-10-24 -- it used to be a buy row and a sell row, 218 rows for 109 trades): newest first, open trades at
 *  the top. Click a row to see the trade on the chart. */
export default function TradeFeed({ result, upto, onSelect }) {
  const open = {}, rows = [];
  const key = (e) => `${e.strat ?? ""}|${e.sym}`;                      // a combined run can hold one stock in two strategies (2026-12-10)
  for (let k = 0; k <= upto; k++) for (const e of result.events[k]) {
    if (e.t === "buy" && !open[key(e)]) open[key(e)] = { buy: e, i0: k };
    else if (e.t === "sell" && open[key(e)]) { rows.push({ ...open[key(e)], sell: e, i1: k }); delete open[key(e)]; }
  }
  for (const o of Object.values(open)) rows.push({ ...o, sell: null, i1: null });
  rows.sort((a, b) => (b.i1 ?? Infinity) - (a.i1 ?? Infinity) || b.i0 - a.i0);
  const paged = usePaged(rows, 15);
  if (!rows.length) return <div className={NONE}>No trades yet.</div>;
  return (
    <>
      <div className="max-h-[420px] overflow-y-auto pr-1 @min-[1080px]/replay:max-h-[calc(100vh-520px)] @min-[1080px]/replay:min-h-[220px]">
        {paged.rows.map(({ buy, sell, i0, i1 }) => {
          const k = i1 ?? i0, win = sell && sell.pnl > 0;
          const go = () => onSelect?.({ sym: buy.sym, at: k });
          return (
            <div className="-mx-2 grid cursor-pointer grid-cols-[62px_56px_minmax(0,1fr)_auto] items-baseline gap-2.5 rounded-lg border-t border-line px-2 py-2.5 text-sm transition-colors first:border-t-0 hover:bg-panel-2 focus-visible:shadow-[0_0_0_2px_var(--accent)]" key={`${buy.strat ?? ""}-${buy.sym}-${i0}`} role="button" tabIndex={0} title="Show this trade on the chart" onClick={go} onKeyDown={(ev) => ev.key === "Enter" && go()}>
              <span className="text-xs leading-[1.35] text-muted">{shortDate(result.days[k])}<br />{String(result.days[k]).slice(0, 4)}</span>
              <span className={`rounded-md py-[3px] text-center text-xs font-semibold tracking-[.02em] ${PILL[!sell ? "open" : win ? "win" : "loss"]}`}>{!sell ? "OPEN" : win ? "WIN" : "LOSS"}</span>
              <div>
                <div><b>{buy.sym}</b> <span className="text-muted">{qtyText(result, buy.sym, buy.q)}</span>{buy.strat && <span className="ml-1.5 inline-block rounded-full border border-line bg-panel-2 px-[7px] py-px align-[1px] text-xs font-semibold text-fg-2">{STRAT_NAME[buy.strat] ?? buy.strat}</span>}</div>
                <div className="mt-[3px] text-xs leading-[1.4] text-muted">
                  {price(buy.px)} → {sell ? price(sell.px) : "still open"}
                  {sell && ` · held ${heldText(sell)} · ${whyText(sell.why)}${sell.fees != null ? ` · fees ${inr(sell.fees)}` : ""}`}
                </div>
              </div>
              {sell ? <span className={`text-right font-semibold whitespace-nowrap ${tone(sell.pnl)}`}>{signed(sell.pnl)}</span> : <span className="text-right font-medium whitespace-nowrap text-muted">open</span>}
            </div>
          );
        })}
      </div>
      <Pager paged={paged} />
    </>
  );
}
