/** A label over a value (the "Trades" facts on a backtest). */
export default function Stat({ label, value }) {
  return <div className="min-w-0"><div className="text-sm leading-[1.35] font-medium text-muted">{label}</div><div className="mt-1 text-lg leading-[1.2] font-semibold tracking-[-.01em] tabular-nums [overflow-wrap:anywhere] [&_.up]:whitespace-nowrap [&_.down]:whitespace-nowrap">{value}</div></div>;
}
