import { useState } from "react";
import { saveTaxSettings } from "../../api/client.js";
import { inr, tone } from "../../lib/format.js";
import { BTN_MAIN, ERROR } from "../../lib/ui.js";
import Pane from "../ui/Pane.jsx";

const CRYPTO = { business: "Business, speculative (CA view)", nonspec: "Business, non-speculative", strict: "Strict 30% crypto rule (115BBH)" };
const NAME = { CRYPTO_DIP_REVERSAL: "crypto", RESULTS_GAP: "equity" };
const SWING = { capital_gains: "Capital gains", business: "Business income" };

/** Desk card: this year's income tax on both paper accounts as one person, and its settings (saved on the server, 2026-12-10). */
export default function TaxPane({ tax: first }) {
  const [tax, setTax] = useState(first);
  const [edit, setEdit] = useState(null);
  const [err, setErr] = useState("");
  // the saved answer until the minute refresh catches up with the new settings, then the live one again
  const t = tax && JSON.stringify(tax.settings) !== JSON.stringify(first.settings) ? tax : first, s = t.settings;
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try { setTax(await saveTaxSettings(edit)); setEdit(null); } catch (x) { setErr(x.message); }
  };
  const carried = Object.values(t.carried_losses ?? {}).reduce((a, b) => a + b, 0);
  return (
    <Pane icon="receipt" title="Income tax this year" meta={`${t.fy} · both accounts as one person`} className="col-span-12"
      actions={!edit && <button type="button" onClick={() => setEdit({ ...s })}>Tax settings</button>}>
      <div className="flex flex-wrap items-baseline gap-x-8 gap-y-2 text-sm">
        <span>Tax so far <b className="text-lg">{inr(t.tax_so_far)}</b></span>
        <span>Intraday + crypto <b className={tone(t.speculative)}>{inr(t.speculative)}</b></span>
        <span>Swing gains <b>{inr(t.short_term + t.long_term)}</b></span>
        {carried > 0 && <span>Losses to carry <b>{inr(carried)}</b></span>}
        <span>Paid from the accounts <b>{inr(t.paid_total ?? 0)}</b>
          {Object.keys(t.paid ?? {}).length > 0 && <span className="text-muted"> ({Object.entries(t.paid).map(([a, v]) => `${NAME[a] ?? a} ${inr(v)}`).join(", ")})</span>}</span>
        {t.unpaid_due > 0 && <span className="text-red-600">Due, waiting for free cash <b>{inr(t.unpaid_due)}</b></span>}
        {t.next_due && <span>{t.advance_tax_needed ? <>Pay by {t.next_due.date}: <b>{inr(t.next_due.amount)}</b> in all</> : "No advance tax needed yet (under ₹10,000)"}</span>}
      </div>
      {edit && (
        <form onSubmit={save} className="mt-3 flex flex-wrap items-end gap-3 text-sm">
          <label className="grid gap-1">Other income this year (₹)
            <input type="number" min="0" step="1000" value={edit.other_income} onChange={(e) => setEdit({ ...edit, other_income: e.target.value })} /></label>
          <label className="grid gap-1">Crypto futures taxed as
            <select value={edit.crypto} onChange={(e) => setEdit({ ...edit, crypto: e.target.value })}>{Object.entries(CRYPTO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="grid gap-1">Swing trades taxed as
            <select value={edit.swing} onChange={(e) => setEdit({ ...edit, swing: e.target.value })}>{Object.entries(SWING).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <button type="submit" className={BTN_MAIN}>Save</button>
          <button type="button" onClick={() => { setEdit(null); setErr(""); }}>Cancel</button>
        </form>)}
      {err && <p className={ERROR}>{err}</p>}
      <p className="mt-2 text-xs text-muted">Paper trades, as per Indian law: intraday and crypto profits and losses share one pot, swing gains are taxed apart.
        Other income {inr(s.other_income)}, crypto as {CRYPTO[s.crypto] ?? s.crypto}, swing as {SWING[s.swing] ?? s.swing}. A Telegram reminder comes 1-3 days before each advance-tax date; after each date the due tax is taken out of the accounts (shown as 'Income tax FY…' in each account's Money in / out list). Confirm with a CA.</p>
    </Pane>
  );
}
