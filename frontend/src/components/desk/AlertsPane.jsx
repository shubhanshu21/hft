import Pane from "../ui/Pane.jsx";

const when = (iso) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Desk card (2026-12-11): what Telegram is telling you -- the engine monitor's open problems and the last messages sent. */
export default function AlertsPane({ a }) {
  const meta = !a.on ? "Telegram is not set up" : a.problems.length ? `${a.problems.length} problem${a.problems.length > 1 ? "s" : ""} open now` : "no problems open";
  return (
    <Pane fold icon="inbox" title="Telegram alerts" meta={meta} className="col-span-12">
      {a.problems.length > 0 && (
        <ul className="m-0 mb-3 list-none rounded-[10px] bg-loss-bg p-0 px-3 py-2 text-sm text-loss">
          {a.problems.map((p) => <li key={p.key}><b>{p.key.replaceAll("_", " ")}</b> -- since {when(p.since)}</li>)}
        </ul>)}
      {a.recent.length ? (
        <ul className="m-0 list-none p-0 text-sm">{a.recent.map((m) => (
          <li key={m.at + m.text} className="grid grid-cols-[110px_minmax(0,1fr)_auto] gap-3 border-b border-line py-1.5 last:border-b-0">
            <span className="text-muted tabular-nums">{when(m.at)}</span><span className="truncate">{m.text}</span>
            <span className={m.ok ? "text-gain" : "text-loss"}>{m.ok ? "sent" : "failed"}</span></li>))}
        </ul>) : <p className="m-0 text-sm text-muted">No messages saved yet. They show here from the next one sent.</p>}
    </Pane>
  );
}
