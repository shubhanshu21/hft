import { ERROR, NOTE } from "../../lib/ui.js";
import Panel from "../ui/Panel.jsx";

export default function RunStatus({ run, error }) {
  if (!run && !error) return null;
  return (
    <Panel title="Backtest">
      {error && <div className={ERROR} role="alert">{error}</div>}
      {run && !error && (
        <>
          <div className={NOTE}>{run.status === "queued" ? "Queued" : "Running"}: {run.strategy} on {run.market}</div>
          <div className="h-2.5 overflow-hidden rounded-full bg-grid" role="progressbar" aria-valuenow={run.progress ?? 0} aria-valuemin={0} aria-valuemax={100}><div className="h-full rounded-full bg-linear-to-r from-accent to-gain transition-[width] duration-300" style={{ width: `${run.progress ?? 0}%` }} /></div>
        </>
      )}
    </Panel>
  );
}
