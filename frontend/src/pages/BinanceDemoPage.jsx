import Loader from "../components/ui/Loader.jsx";
import { useEffect, useRef, useState } from "react";
import { createChart } from "lightweight-charts";
import { getBinanceDemo, getPaper } from "../api/client.js";
import { baseOptions } from "../components/charts/chartOptions.js";
import PageHead from "../components/ui/PageHead.jsx";
import Pane from "../components/ui/Pane.jsx";
import Tile from "../components/ui/Tile.jsx";
import { useTheme, withAlpha } from "../hooks/useTheme.js";
import { inr, signed, tone, whyText } from "../lib/format.js";
import { BLOTTER, CARDS, ERROR, NONE, TABLE_WRAP, plPill } from "../lib/ui.js";

const usd = (v, d = 2) => (v == null ? "-" : `${v < 0 ? "-" : ""}$${Math.abs(Number(v)).toLocaleString("en-US", { maximumFractionDigits: d })}`);
const when = (s) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }) : "-");
const P_NONE = `m-0 ${NONE}`;

/** Binance futures DEMO account (fake money) as Binance shows it: wallet, profit curve, open positions, waiting stop / target orders, fills. */
export default function BinanceDemoPage() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [acct, setAcct] = useState(null);                         // the strategy's own Rs1L account (our database)
  const box = useRef(null);
  const colors = useTheme();
  useEffect(() => {
    const load = () => {
      getBinanceDemo().then((x) => { setD(x); setErr(""); }).catch((e) => setErr(String(e.message || e)));
      getPaper("BINANCE_DEMO").then(setAcct).catch(() => {});
    };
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
      <PageHead title="Binance demo account" sub={`Binance's own figures for the futures demo (fake money) · the crypto strategy trades its own ₹1L here (${d.enabled ? "on" : "switched off"}, ${d.leverage}x)`}>
        <a href="#/paper/BINANCE_DEMO" className="text-sm font-semibold text-indigo-700">The strategy's ₹1L account →</a>
      </PageHead>
      {acct?.account && <StrategyAccount a={acct} />}
      <h2 className="m-0 mt-6 mb-2 text-sm font-bold text-gray-900">On Binance (its own figures, the whole demo wallet)</h2>
      <div className="grid grid-cols-4 gap-3 max-md:grid-cols-2">
        <Tile label="Wallet" value={<>{U(d.usdt)} USDT</>} sub={`≈ ${inr(t.wallet_inr)}`} />
        <Tile label="Profit / loss (all trades)" value={signed(t.pnl_inr)} tone={tone(t.pnl_inr)} sub="incl. open, Binance's records" />
        <Tile label="Fees + funding" value={U(t.fees_usdt + t.funding_usdt, 4)} />
        <Tile label="Open now" value={<>{d.positions.length} · {U(t.open_usdt)}</>} />
      </div>
      <Pane icon="chart" title="Binance profit / loss since the demo account began" meta={`in rupees at ₹${d.fx.toFixed(2)} a dollar · Binance's own records (realized profit, fees, funding)`} className="mt-4">
        <div ref={box} className="h-[300px] max-sm:h-[240px]" />
      </Pane>
      <Pane fold icon="coins" title={`Open on Binance demo (${d.positions.length})`} className="mt-4">
        {!d.positions.length ? <p className={P_NONE}>Nothing open.</p> : (
          <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
            <thead><tr><th>Coin</th><th className="n">Qty</th><th className="n">Bought at</th><th className="n">Now</th><th className="n">Profit now</th></tr></thead>
            <tbody>{d.positions.map((p) => <tr key={p.coin}><td className="c-name"><b>{p.coin}</b></td><td className="n" data-label="Qty">{p.qty}</td>
              <td className="n" data-label="Bought at">{U(p.entry, 4)}</td><td className="n" data-label="Now">{U(p.mark, 4)}</td>
              <td className="n" data-label="Profit now"><span className={plPill(p.pnl_usdt)}>{U(p.pnl_usdt)}</span></td></tr>)}</tbody>
          </table></div>)}
      </Pane>
      <Pane fold icon="receipt" title="Trades on Binance" meta={`${d.fills.length} fills · Binance keeps the last 7 days`} className="mt-4">
        {!d.fills.length ? <p className={P_NONE}>No trades on Binance in the last 7 days.</p> : (
          <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
            <thead><tr><th>When</th><th>Coin</th><th>Side</th><th className="n">Qty</th><th className="n">Price</th><th className="n">Profit</th><th className="n">Fee</th></tr></thead>
            <tbody>{d.fills.map((o, i) => <tr key={i}><td data-label="When">{when(o.at)}</td><td className="c-name"><b>{o.coin}</b></td><td data-label="Side">{o.side === "buy" ? "Buy" : "Sell"}</td>
              <td className="n" data-label="Qty">{o.qty}</td><td className="n" data-label="Price">{U(o.price, 4)}</td>
              <td className="n" data-label="Profit">{o.pnl_usdt ? <span className={plPill(o.pnl_usdt)}>{U(o.pnl_usdt, 4)}</span> : "-"}</td>
              <td className="n" data-label="Fee">{U(o.fee_usdt, 4)}</td></tr>)}</tbody>
          </table></div>)}
      </Pane>
      <Pane fold icon="clock" title={`Waiting stop / target orders (${d.waiting.length})`} meta="sit on Binance and fill the moment the price touches them" className="mt-4">
        {!d.waiting.length ? <p className={P_NONE}>None waiting.</p> : (
          <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
            <thead><tr><th>Coin</th><th>Order</th><th className="n">Price</th></tr></thead>
            <tbody>{d.waiting.map((o, i) => <tr key={i}><td className="c-name"><b>{o.coin}</b></td><td data-label="Order">{o.type === "stop" ? "Stop (sell if it falls to)" : o.type === "target" ? "Target (sell at)" : o.type}</td>
              <td className="n" data-label="Price">{U(o.price, 4)}</td></tr>)}</tbody>
          </table></div>)}
      </Pane>
    </div>
  );
}

// The strategy's own Rs1L (booked in our database, sized from its own money): value, open trades, closed trades.
function StrategyAccount({ a }) {
  const acc = a.account, pos = a.positions ?? [], trades = a.trades ?? [];
  const open = pos.reduce((s, p) => s + (p.profit_now ?? 0), 0), booked = acc.current_capital - acc.initial_capital;
  const won = trades.filter((t) => (t.net_pnl ?? 0) > 0).length;
  return (<>
    <h2 className="m-0 mb-2 text-sm font-bold text-gray-900">Strategy's ₹1L account</h2>
    <div className="grid grid-cols-4 gap-3 max-md:grid-cols-2">
      <Tile label="Value" value={inr(acc.current_capital + open)} color="#d97706" />
      <Tile label="Booked profit" value={signed(booked)} tone={tone(booked)} color="#d97706" sub={`${trades.length} trades, ${won} won`} />
      <Tile label="Open trades now" value={signed(open)} tone={tone(open)} color="#d97706" sub={`${pos.length} open`} />
      <Tile label="Fees paid" value={inr(trades.reduce((s, t) => s + (t.total_friction ?? 0), 0))} color="#d97706" />
    </div>
    <Pane fold icon="coins" title={`Open trades (${pos.length})`} className="mt-4">
      {!pos.length ? <p className={P_NONE}>Nothing open. It buys on the next sharp dip.</p> : (
        <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
          <thead><tr><th>Coin</th><th className="n">Qty</th><th className="n">Bought at</th><th className="n">Now</th><th className="n">Profit now</th><th>Since</th></tr></thead>
          <tbody>{pos.map((p) => <tr key={p.symbol}><td className="c-name"><b>{p.symbol}</b></td><td className="n" data-label="Qty">{p.qty}</td>
            <td className="n" data-label="Bought at">{usd(p.entry_price, 4)}</td><td className="n" data-label="Now">{usd(p.price_now, 4)}</td>
            <td className="n" data-label="Profit now">{p.profit_now == null ? "-" : <span className={plPill(p.profit_now)}>{signed(p.profit_now)}</span>}</td>
            <td data-label="Since">{when(p.entry_time)}</td></tr>)}</tbody>
        </table></div>)}
    </Pane>
    <Pane fold icon="receipt" title="Closed trades" meta={`${trades.length} in all · profit after fees`} className="mt-4">
      {!trades.length ? <p className={P_NONE}>No closed trades yet.</p> : (
        <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
          <thead><tr><th>Coin</th><th>Bought</th><th>Sold</th><th className="n">Qty</th><th className="n">Buy</th><th className="n">Sell</th><th className="n">Profit after fees</th><th>Why it ended</th></tr></thead>
          <tbody>{trades.map((t, i) => <tr key={i}><td className="c-name"><b>{t.symbol}</b></td><td data-label="Bought">{when(t.entry_dt)}</td><td data-label="Sold">{when(t.exit_dt)}</td>
            <td className="n" data-label="Qty">{t.qty}</td><td className="n" data-label="Buy">{usd(t.entry_price, 4)}</td><td className="n" data-label="Sell">{usd(t.exit_price, 4)}</td>
            <td className="n" data-label="Profit after fees"><span className={plPill(t.net_pnl ?? 0)}>{signed(t.net_pnl ?? 0)}</span></td>
            <td data-label="Why it ended">{whyText(t.exit_reason)}</td></tr>)}</tbody>
        </table></div>)}
    </Pane>
  </>);
}
