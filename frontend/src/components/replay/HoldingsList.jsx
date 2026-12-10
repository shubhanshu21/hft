import { qtyText } from "../../lib/replay.js";
import MiniCandles from "../charts/MiniCandles.jsx";
import { signed, tone, price, qty } from "../../lib/format.js";
import { NONE } from "../../lib/ui.js";

export default function HoldingsList({ result, at }) {
  const held = result.pos[at];
  if (!held.length) return <div className={NONE}>Holding only cash.</div>;
  return held.map((o) => {
    const pl = (o.px - o.e) * o.q;
    return (
      <div className="grid grid-cols-[1fr_92px] items-center gap-2 border-t border-line py-3 first-of-type:border-t-0" key={o.sym}>
        <div>
          <div className="font-semibold">{o.sym}</div>
          <div className="mt-0.5 text-sm text-muted">{result.lots ? qtyText(result, o.sym, o.q) : `${qty(o.q)} units`}, bought at {price(o.e)}, now {price(o.px)}</div>
          <div className={`text-sm font-medium ${tone(pl)}`}>{signed(pl)} ({((o.px / o.e - 1) * 100).toFixed(1)}%) before fees</div>
        </div>
        {result.bars?.[o.sym] && <MiniCandles bars={result.bars[o.sym]} from={o.start} to={at} entry={o.e} />}
      </div>
    );
  });
}
