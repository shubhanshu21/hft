import Loader from "../components/ui/Loader.jsx";
import { useEffect, useRef, useState } from "react";
import { createChart } from "lightweight-charts";
import { getBinanceDemo } from "../api/client.js";
import { baseOptions } from "../components/charts/chartOptions.js";
import PageHead from "../components/ui/PageHead.jsx";
import Pane from "../components/ui/Pane.jsx";
import Tile from "../components/ui/Tile.jsx";
import { useTheme, withAlpha } from "../hooks/useTheme.js";
import { inr, signed, tone } from "../lib/format.js";
import { BLOTTER, CARDS, ERROR, NONE, TABLE_WRAP, plPill } from "../lib/ui.js";

const usd = (v, d = 2) => (v == null ? "-" : `${v < 0 ? "-" : ""}$${Math.abs(Number(v)).toLocaleString("en-US", { maximumFractionDigits: d })}`);
const when = (s) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }) : "-");
const P_NONE = `m-0 ${NONE}`;

/** Binance futures DEMO account (fake money) that copies the crypto paper book: value curve, open positions, finished trades, every order. */
export default function BinanceDemoPage() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const box = useRef(null);
  const colors = useTheme();
  useEffect(() => {
    const load = () => getBinanceDemo().then((x) => { setD(x); setErr(""); }).catch((e) => setErr(String(e.message || e)));
    load();
    const id = setInterval(load, 60000);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    if (!box.current || !d) return undefined;
    const rows = [...d.curve, [Math.floor(Date.now() / 1000), d.totals.pnl_inr]]
      .reduce((a, [t, v]) => { if (a.length && a.at(-1).time >= t) a.at(-1).value = v; else a.push({ time: t, value: v }); return a; }, []);
    if (rows.length < 2) rows.unshift({ time: rows[0].time - 3600, value: 0 });
    const chart = createChart(box.current, baseOptions(colors, 260));
    const s = chart.addBaselineSeries({ baseValue: { type: "price", price: 0 }, lineWidth: 2, priceLineVisible: false, priceFormat: { type: "custom", formatter: signed },
      topLineColor: colors.gain, topFillColor1: withAlpha(colors.gain, 0.3), topFillColor2: withAlpha(colors.gain, 0.03),
      bottomLineColor: colors.loss, bottomFillColor1: withAlpha(colors.loss, 0.03), bottomFillColor2: withAlpha(colors.loss, 0.3) });
    s.setData(rows.map((r) => ({ time: r.time, value: r.value })));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [d, colors]);

  if (err) return <p className={ERROR}>Could not reach the Binance demo account: {err}</p>;
  if (!d) return <Loader text="Loading the Binance demo account…" />;
  const t = d.totals;
  const U = (v, dp) => <span title={v == null ? undefined : `≈ ${inr(v * d.fx)}`} className="cursor-help">{usd(v, dp)}</span>;   // hover = rupees
  return (
    <div>
      <PageHead title="Binance demo account" sub={`Same figures as Binance's futures demo (fake money) · the engine copies every crypto paper trade here (${d.enabled ? "on" : "switched off"}, ${d.leverage}x, at most ${inr(d.budget_inr)} of margin)`} />
      <p className="-mt-2 mb-3 text-sm text-fg-2">Binance's whole demo wallet: <b>{U(d.usdt)} USDT</b> (≈ {inr(t.wallet_inr)}) · all trades on it incl. by hand: <b className={tone(t.pnl_inr)}>{signed(t.pnl_inr)}</b>. Our engine uses only its ₹1L of it.</p>
      <div className="grid grid-cols-4 gap-3 max-md:grid-cols-2">
        <Tile label="Our money (₹1L)" value={inr(d.ours.value_inr)} sub={`in use ${inr(d.ours.margin_inr)} · free ${inr(d.ours.free_inr)}`} />
        <Tile label="Our profit / loss" value={signed(d.ours.pnl_inr)} tone={tone(d.ours.pnl_inr)} sub="only the engine's own trades" />
        <Tile label="Fees + funding" value={U(t.fees_usdt + t.funding_usdt, 4)} />
        <Tile label="Open now" value={<>{d.positions.length} · {U(t.open_usdt)}</>} />
      </div>
      <Pane icon="chart" title="Profit / loss since the account began" meta={`in rupees at ₹${d.fx.toFixed(2)} a dollar · Binance's own records (realized profit, fees, funding)`} className="mt-4">
        <div ref={box} className="h-[300px] max-sm:h-[240px]" />
      </Pane>
      <Pane icon="coins" title={`Open on Binance demo (${d.positions.length})`} className="mt-4">
        {!d.positions.length ? <p className={P_NONE}>Nothing open.</p> : (
          <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
            <thead><tr><th>Coin</th><th className="n">Qty</th><th className="n">Bought at</th><th className="n">Now</th><th className="n">Profit now</th></tr></thead>
            <tbody>{d.positions.map((p) => <tr key={p.coin}><td className="c-name"><b>{p.coin}</b></td><td className="n" data-label="Qty">{p.qty}</td>
              <td className="n" data-label="Bought at">{U(p.entry, 4)}</td><td className="n" data-label="Now">{U(p.mark, 4)}</td>
              <td className="n" data-label="Profit now"><span className={plPill(p.pnl_usdt)}>{U(p.pnl_usdt)}</span></td></tr>)}</tbody>
          </table></div>)}
      </Pane>
      <Pane icon="receipt" title="Trades on Binance" meta={`${d.fills.length} fills · Binance keeps the last 7 days · Mirror = placed by our engine`} className="mt-4">
        {!d.fills.length ? <p className={P_NONE}>No trades on Binance in the last 7 days.</p> : (
          <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
            <thead><tr><th>When</th><th>Coin</th><th>Side</th><th className="n">Qty</th><th className="n">Price</th><th className="n">Profit</th><th className="n">Fee</th><th>Placed by</th></tr></thead>
            <tbody>{d.fills.map((o, i) => <tr key={i}><td data-label="When">{when(o.at)}</td><td className="c-name"><b>{o.coin}</b></td><td data-label="Side">{o.side === "buy" ? "Buy" : "Sell"}</td>
              <td className="n" data-label="Qty">{o.qty}</td><td className="n" data-label="Price">{U(o.price, 4)}</td>
              <td className="n" data-label="Profit">{o.pnl_usdt ? <span className={plPill(o.pnl_usdt)}>{U(o.pnl_usdt, 4)}</span> : "-"}</td>
              <td className="n" data-label="Fee">{U(o.fee_usdt, 4)}</td><td data-label="Placed by">{o.mirror ? "Mirror" : "By hand / test"}</td></tr>)}</tbody>
          </table></div>)}
      </Pane>
      <Pane fold icon="inbox" title="Engine orders vs paper" meta={`${d.orders.length} sent by the mirror · Binance fill next to the paper price`} className="mt-4">
        {!d.orders.length ? <p className={P_NONE}>No orders yet. The next paper trade will show here.</p> : (
          <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
            <thead><tr><th>When</th><th>Coin</th><th>Side</th><th className="n">Qty</th><th className="n">Binance fill</th><th className="n">Paper price</th><th>Result</th></tr></thead>
            <tbody>{d.orders.map((o, i) => <tr key={i}><td data-label="When">{when(o.at)}</td><td className="c-name"><b>{o.coin}</b></td><td data-label="Side">{o.side === "buy" ? "Buy" : "Sell"}</td>
              <td className="n" data-label="Qty">{o.qty}</td><td className="n" data-label="Binance fill">{o.fill ? U(o.fill, 4) : "-"}</td>
              <td className="n" data-label="Paper price">{o.paper_px ? U(o.paper_px, 4) : "-"}</td>
              <td data-label="Result" className={o.error ? "text-loss" : ""}>{o.error ? `Failed: ${o.error}` : "Filled"}</td></tr>)}</tbody>
          </table></div>)}
      </Pane>
    </div>
  );
}
