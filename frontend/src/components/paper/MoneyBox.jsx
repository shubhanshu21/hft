import { useState } from "react";
import { inr, signed } from "../../lib/format.js";
import { ledgerRows } from "../../lib/pnl.js";
import { BTN_MAIN, ERROR, NOTE_SM, SEG, segBtn } from "../../lib/ui.js";

/** Money in / out of a paper account (2026-12-10): add a top-up or take money out (at most the free cash), and the ledger of every
 *  move. The server backs up the database first and moves the money under the engine's lock; the engines size from it at their
 *  next run. Profit does not change: money put in and booked money move together. */
export default function MoneyBox({ acc, ledger, onMove }) {
  const [kind, setKind] = useState("add");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const free = Math.max(0, acc.free_cash ?? acc.current_capital ?? 0);
  const n = Number(amount);
  const ok = n > 0 && (kind === "add" || n <= free);
  const rows = ledgerRows(acc.initial_capital ?? 0, ledger ?? [], acc.created_at);
  const go = (e) => {
    e.preventDefault();
    setBusy(true); setErr(""); setMsg("");
    onMove(kind, n, note)
      .then((r) => { setMsg(`${kind === "add" ? "Added" : "Took out"} ${inr(r.amount)}. Money put in is now ${inr(r.put_in)}; the engine uses it from its next run.`); setAmount(""); setNote(""); })
      .catch((x) => setErr(x.message))
      .finally(() => setBusy(false));
  };
  return (
    <>
      <form className="flex flex-col gap-2" onSubmit={go}>
        <div className={SEG} role="group" aria-label="Add or take out">
          <button type="button" className={`${segBtn(kind === "add", true)} flex-1 max-sm:min-h-11`} onClick={() => setKind("add")}>Add money</button>
          <button type="button" className={`${segBtn(kind === "withdraw", true)} flex-1 max-sm:min-h-11`} onClick={() => setKind("withdraw")}>Take out</button>
        </div>
        <label className="flex flex-col gap-1 text-xs font-medium text-muted">Amount (Rs)
          <input type="number" min="1" step="1" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder={kind === "add" ? "e.g. 20000" : `up to ${Math.floor(free)}`} />
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-muted">Note (optional)
          <input type="text" maxLength={80} value={note} onChange={(e) => setNote(e.target.value)} placeholder={kind === "add" ? "e.g. salary" : "e.g. rent"} />
        </label>
        <p className={`${NOTE_SM} m-0`}>{kind === "add" ? "Counts as money put in, not profit." : `Free cash ${inr(free)}; money in open trades can't be taken out.`}</p>
        <button type="submit" className={`${BTN_MAIN} max-sm:min-h-11`} disabled={busy || !ok}>{busy ? "Saving..." : kind === "add" ? `Add ${n > 0 ? inr(n) : "money"}` : `Take out ${n > 0 ? inr(n) : "money"}`}</button>
        {msg && <p className={`${NOTE_SM} m-0`} role="status">{msg}</p>}
        {err && <p className={`${ERROR} m-0`} role="alert">{err}</p>}
      </form>
      <table className="mt-4 w-full border-collapse text-sm tabular-nums [&_td]:border-t [&_td]:border-line [&_td]:py-2 [&_th]:pb-1.5 [&_th]:text-left [&_th]:text-xs [&_th]:font-semibold [&_th]:text-muted [&_th]:uppercase [&_.n]:text-right">
        <caption className="mb-1.5 text-left text-xs font-semibold text-fg-2">Ledger</caption>
        <thead><tr><th>Date</th><th className="n">In / out</th><th className="n">Put in after</th></tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>{r.day}{r.note && <small className="block text-xs text-muted">{r.note}</small>}</td>
              <td className={`n font-semibold ${r.kind === "out" ? "text-loss" : r.kind === "in" ? "text-gain" : ""}`}>{r.kind === "start" ? inr(r.amount) : signed(r.amount)}</td>
              <td className="n">{inr(r.after)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
