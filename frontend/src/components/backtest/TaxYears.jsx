import Panel from "../ui/Panel.jsx";
import { TABLE, TABLE_WRAP, NOTE_SM } from "../../lib/ui.js";
import { inr } from "../../lib/format.js";

const MODE = {
  law_capital_gains: "as per law, swing trades as capital gains", law_business: "as per law, swing trades as business income",
  business: "crypto as speculative business income", nonspec: "crypto as non-speculative business income", strict: "strict crypto rule (30% of every winning trade)",
};

/** One row per financial year: the trading income of each kind (after losses set off), the tax the account paid and the losses left over. */
export default function TaxYears({ tax }) {
  if (!tax?.years?.length) return null;
  const rows = tax.years;
  const has = (k) => rows.some((r) => Math.abs(r[k] ?? 0) >= 1);
  const cols = [["speculative", "Intraday / crypto profit"], ["business", "Business profit"], ["short_term", "Short-term gains"], ["long_term", "Long-term gains"], ["crypto_vda", "Crypto gains (30%)"]].filter(([k]) => has(k));
  const carried = (r) => Object.values(r.carried_losses ?? {}).reduce((a, b) => a + b, 0);
  return (
    <Panel title={`Income tax by year (${MODE[tax.mode] ?? tax.mode})`}>
      <p className={`${NOTE_SM} sm:hidden`}>Wide table: swipe it sideways to see every column.</p>
      <div className={TABLE_WRAP}>
        <table className={TABLE}>
          <thead><tr><th>Year (Apr-Mar)</th>{cols.map(([k, l]) => <th key={k}>{l}</th>)}<th>Tax paid</th><th>of it interest</th><th>Losses carried on</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.fy}><td>{r.fy}</td>{cols.map(([k]) => <td key={k}>{inr(r[k] ?? 0)}</td>)}<td>{inr((r.trading_tax ?? 0) + (r.interest_234c ?? 0))}</td><td>{inr(r.interest_234c ?? 0)}</td><td>{inr(carried(r))}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <p className={NOTE_SM}>Profit columns are after this year's and earlier years' losses are set off, before the tax-free limits{tax.other_income ? `; your other income of ${inr(tax.other_income)} sets the slab` : "; no other income"}.
        Tax leaves the account on the advance-tax dates (15 Jun / Sep / Dec / Mar) and the rest on 31 March, so later trades are smaller. A year with no tax was under the tax-free limit or the Rs12L rebate. Confirm with a CA before filing.</p>
    </Panel>
  );
}
