import Stat from "../ui/Stat.jsx";
import Icon from "../ui/Icon.jsx";
import Sparkline from "../ui/Sparkline.jsx";
import Bridge from "./Bridge.jsx";
import { inr, pct, shortDate, signed, tone } from "../../lib/format.js";

/** The steps from the starting money to what you keep: [{ label, hint, kind, lo, hi, amount }] on one shared rupee scale.
 *  Crypto runs carry final_pretax (the gap to final_equity is the income tax); MCX runs have no tax line.
 *  2026-10-24: replaces the old "Costs" card, which mixed before-tax and after-tax numbers and confused the user. */
export function moneySteps(m) {
  if (m.gross_profit == null || m.start_capital == null) return [];
  const S = m.start_capital, G = m.gross_profit, slip = m.slippage ?? 0;
  const pre = m.final_pretax ?? m.final_equity;
  const fees = m.final_pretax != null ? G - (pre - S) - slip : (m.fees ?? 0);
  const tax = pre - m.final_equity;
  const steps = [{ label: "You started with", short: "Started", kind: "base", lo: 0, hi: S, amount: inr(S) }];
  let x = S;
  steps.push({ label: "Profit from price moves", short: "Price moves", hint: "what the trades earned before fees", kind: G >= 0 ? "gain" : "loss", lo: Math.min(x, x + G), hi: Math.max(x, x + G), amount: signed(G) });
  x += G;
  steps.push({ label: "Fees + funding paid", short: "Fees", hint: "exchange fees, GST, funding", kind: "loss", lo: x - fees, hi: x, amount: signed(-fees) });
  x -= fees;
  if (slip > 0.5) { steps.push({ label: "Slippage", short: "Slippage", hint: "worse fills than the quoted price", kind: "loss", lo: x - slip, hi: x, amount: signed(-slip) }); x -= slip; }
  if (tax > 0.5) {
    steps.push({ label: "Your money before income tax", short: "Before tax", kind: "base", lo: 0, hi: pre, amount: inr(pre) });
    steps.push({ label: "Income tax", short: "Tax", hint: m.tax_mode === "strict" ? "strict crypto rule" : "as per Indian law, see the table by year", kind: "loss", lo: pre - tax, hi: pre, amount: signed(-tax) });
  }
  steps.push({ label: "You keep", short: "You keep", kind: "total", lo: 0, hi: m.final_equity, amount: inr(m.final_equity), final: true });
  return steps;
}

const WF_BAR = { base: "bg-[color-mix(in_srgb,var(--muted)_45%,transparent)]", gain: "bg-gain", loss: "bg-loss", total: "bg-accent" };
const KPI_SPARK = "-mx-1 mt-0.5 -mb-1.5 w-[calc(100%+8px)]";
const KPI_FOOT = "text-xs text-muted";
const GROUP = "min-w-0 rounded-2xl border border-gray-200 bg-white px-5 py-[18px] shadow-xs";
const V_SUB = "ml-1 text-xs font-normal text-muted";
/** a card title with an icon tile, like the <Pane> header */
const CardHead = ({ icon, children }) => <div className="mb-3 flex items-center gap-3"><span className="grid size-9 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-600"><Icon name={icon} size={18} /></span><h2 className="m-0 text-sm font-bold text-gray-900">{children}</h2></div>;

function Waterfall({ steps }) {
  const max = Math.max(...steps.map((s) => s.hi), 1);
  return (
    <div className="flex flex-col gap-0.5" role="table" aria-label="Where the money went, step by step">
      {steps.map((s) => (
        <div className={`grid grid-cols-[minmax(150px,220px)_minmax(0,1fr)_minmax(96px,auto)] items-center gap-3.5 py-[7px] [border-top:1px_dashed_var(--line)] first:border-t-0 max-sm:grid-cols-[minmax(0,1fr)_auto] ${s.final ? "pt-2.5" : ""}`} role="row" key={s.label}>
          <div className={`text-sm ${s.final ? "font-semibold text-fg" : "text-fg-2"}`} role="rowheader">{s.label}{s.hint && <small className="mt-px block text-xs font-normal text-muted">{s.hint}</small>}</div>
          <div className="relative h-[22px] rounded-md bg-grid max-sm:order-3 max-sm:col-span-full" aria-hidden="true" title={`${s.label}: ${s.amount}`}>
            <div className={`absolute top-[3px] bottom-[3px] min-w-[3px] rounded ${WF_BAR[s.kind]}`} style={{ left: `${(s.lo / max) * 100}%`, width: `${((s.hi - s.lo) / max) * 100}%` }} />
          </div>
          <div className={`text-right font-semibold whitespace-nowrap ${s.final ? "text-base" : "text-sm"} ${s.kind === "gain" ? "up" : s.kind === "loss" ? "down" : ""}`} role="cell">{s.amount}</div>
        </div>
      ))}
    </div>
  );
}

/** The whole-run verdict, shown before the replay: key-number tiles (icon + value + a tiny trend), the money bridge, then trade facts. */
export default function MetricsGrid({ metrics: m, best = null, worst = null, equity = null }) {
  const pf = m.profit_factor == null ? "-" : m.profit_factor === Infinity || m.profit_factor === "Infinity" ? "no losers" : m.profit_factor;
  const taxed = m.final_pretax != null && Math.abs(m.final_pretax - m.final_equity) > 0.5;
  const steps = moneySteps(m);
  let peak = -Infinity;
  const dd = (equity ?? []).map((v) => { peak = Math.max(peak, v); return peak > 0 ? (v / peak - 1) * 100 : 0; });
  const win = m.trades ? m.win_rate_pct : null;
  const kpis = [
    { icon: "wallet", label: "You keep", value: inr(m.final_equity), lead: true,
      extra: equity?.length > 1 && <Sparkline values={equity} baseline={m.start_capital} height={34} className={`${KPI_SPARK} text-accent`} /> },
    { icon: "percent", label: taxed ? "Return after tax" : "Return", value: <span className={tone(m.return_pct)}>{pct(m.return_pct, 1)}</span>,
      extra: <div className={KPI_FOOT}>on {inr(m.start_capital)}</div> },
    { icon: "calendar", label: "Per year", value: <span className={tone(m.cagr_pct)}>{pct(m.cagr_pct, 1)}</span>, extra: <div className={KPI_FOOT}>yearly growth rate (CAGR)</div> },
    { icon: "down", label: "Worst fall from a peak", value: <span className={m.max_drawdown_pct < 0 ? "down" : ""}>{m.max_drawdown_pct}%</span>,
      extra: dd.length > 1 && <Sparkline values={dd} baseline={0} height={34} className={`${KPI_SPARK} text-loss`} /> },
    { icon: "trophy", label: "Trades won", value: win != null ? <>{win}%<span className={V_SUB}>{m.wins} of {m.trades}</span></> : "-",
      extra: win != null && <div className="mt-1 h-2 overflow-hidden rounded-full bg-loss-bg" role="img" aria-label={`${win}% of trades won`}><span className="block h-full rounded-full bg-gain" style={{ width: `${win}%` }} /></div> },
  ];
  const facts = [
    ["Closed trades", m.trades],
    ["Profit factor", <>{pf}<span className={V_SUB}>won ÷ lost</span></>],
    ["Average hold", m.avg_hold_days != null ? (m.avg_hold_days < 1 ? `${Math.max(1, Math.round(m.avg_hold_days * 24))} hours` : `${m.avg_hold_days} days`) : "-"],
    ...(best && best.pnl > 0 ? [["Best trade", <><span className="up">{signed(best.pnl)}</span><span className={V_SUB}>{best.sym} · {shortDate(best.day)}</span></>]] : []),
    ...(worst && worst.pnl < 0 ? [["Worst trade", <><span className="down">{signed(worst.pnl)}</span><span className={V_SUB}>{worst.sym} · {shortDate(worst.day)}</span></>]] : []),
    ...(m.open_at_end ? [[`Not sold yet (${m.open_at_end} open)`, <span className={tone(m.open_profit)}>{signed(m.open_profit)}</span>]] : []),
  ];
  return (
    <section className="flex flex-col gap-[18px]" aria-label="Whole run, after fees and slippage">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(140px,1fr))] gap-3 @min-[1000px]/replay:grid-cols-5">
        {kpis.map((k) => (
          <div className="flex min-w-0 flex-col gap-2 overflow-hidden rounded-xl border border-t-[3px] border-gray-200 border-t-indigo-500 bg-white px-[18px] py-4" key={k.label}>
            <div className="flex items-center gap-2"><span className="grid size-7 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-600"><Icon name={k.icon} size={16} /></span><span className="text-sm font-medium text-muted">{k.label}</span></div>
            <div className="text-xl leading-[1.1] font-bold tracking-[-.02em] whitespace-nowrap tabular-nums">{k.value}</div>
            {k.extra}
          </div>
        ))}
      </div>
      <div className="grid items-stretch gap-[18px] @min-[1080px]/replay:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        {steps.length > 0 && (
          <div className={GROUP}>
            <CardHead icon="receipt">Where the money went</CardHead>
            <div className="overflow-x-auto [-webkit-overflow-scrolling:touch]"><Bridge steps={steps} /></div>
            <details className="mt-1.5"><summary className="mb-1.5 cursor-pointer text-sm text-accent">Show as a list</summary><Waterfall steps={steps} /></details>
          </div>
        )}
        <div className={GROUP}>
          <CardHead icon="layers">Trades</CardHead>
          <div className="grid grid-cols-2 gap-x-5 gap-y-4">{facts.map(([l, v]) => <Stat key={l} label={l} value={v} />)}</div>
        </div>
      </div>
      {m.note && m.final_pretax == null && <p className="m-0 rounded-lg border border-line bg-panel-2 px-4 py-3 text-sm leading-[1.6] text-muted">{m.note}</p>}
    </section>
  );
}
