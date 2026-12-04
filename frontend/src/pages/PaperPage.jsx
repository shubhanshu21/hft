import { useEffect, useRef, useState } from "react";
import { createChart } from "lightweight-charts";
import { baseOptions } from "../components/charts/chartOptions.js";
import { getPaper, resetPaper } from "../api/client.js";
import ResetAccount from "../components/paper/ResetAccount.jsx";
import TableFilters, { FILTERS, STRATEGY, TableFoot } from "../components/paper/TableFilters.jsx";
import Pane from "../components/ui/Pane.jsx";
import { usePaged } from "../hooks/usePaged.js";
import { useTheme, withAlpha } from "../hooks/useTheme.js";
import { useCountUp } from "../hooks/useCountUp.js";
import { inr, longDate, signed, tone, whyText } from "../lib/format.js";
import { ACCOUNT_COLOR, ACCOUNT_SHORT } from "../lib/overview.js";
import { dayChange, dayKey, pnlByDay } from "../lib/pnl.js";
import { filterRows, sortRows, totals } from "../lib/tableFilter.js";

const STRATEGY_LABEL = { dip_reversal: "Crypto dip-reversal", results_gap: "Results-day gap-up", nr7_breakout: "Quiet-day breakout", d55_breakout: "55-day high", momentum_12_1: "12-month momentum", earnings_drift: "Earnings drift (swing)" };
const ABOUT = {
  CRYPTO_DIP_REVERSAL: "Buys a sharp dip on 10 coins' perpetual futures, 5 seconds after every 5-minute candle closes -- but skips it when Binance open interest rose during the dip (new sellers piling in). Exits at +15%, -7%, the middle band or after 24 hours.",
  RESULTS_GAP: "Your one equity account: three strategies share it. Results gap (3x of the whole account, same day): at 09:30 it buys liquid stocks that opened 7%+ above the market after results and kept rising, and sells them at 15:20. Earnings drift (half the account): buys at the open stocks whose results jumped 4%+ vs the market on 2x volume, and sells them at the open 40 trading days later. Momentum (75% of the account, since 23 Nov 2026): on the first trading day of each month, the 20 stocks with the best 12-month return among the 300 most-traded, bought at the open and kept while they stay in the top 20. Swing holdings are cash only.",
  EQUITY_BREAKOUT: "Closed on 23 Nov 2026 (one equity account now): everything was sold at that day's open and it buys nothing; this page is history only. It ran two swing strategies, half the money each (since 19 Nov 2026). Breakouts on the day's 200 most-traded NSE stocks, only while at least half of them are above their 50-day average: a quarter of the money buys quiet-day (NR7) breakouts when the price passes that day's high (up to 5 stocks), a quarter buys stocks that closed at a 55-day high, at the next open (up to 3); each has a trailing stop, and one still below its buy price after 20 trading days is sold. Momentum: on the first trading day of each month, the 20 stocks with the best 12-month return among the 300 most-traded, bought at the open and kept while they stay in the top 20.",
};
const when = (s) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }) : "-");
const qtyFmt = (q) => (q == null ? "-" : Number(q).toLocaleString("en-IN", { maximumFractionDigits: 4 }));
const pxFmt = (p) => (p == null ? "-" : Number(p).toFixed(Math.abs(p) < 10 ? 4 : 2));   // small coin prices (DOGE 0.09) need more decimals
const ACCOUNTS = ["CRYPTO_DIP_REVERSAL", "RESULTS_GAP", "EQUITY_BREAKOUT"];
const EQUITY = new Set(["RESULTS_GAP", "EQUITY_BREAKOUT"]);

/** Accounts (2026-10-29 layout redesign): one paper account -- a headline strip, the value chart and the engine card side by side,
 *  then blotters of open positions and closed trades. Read-only, refreshed every minute; no real orders are ever placed. */
export default function PaperPage({ accountId }) {
  const colors = useTheme();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [loadedAt, setLoadedAt] = useState(null);
  const saved = () => { try { return localStorage.getItem("paperAccount"); } catch { return null; } };
  const account = ACCOUNTS.includes(accountId) ? accountId : ACCOUNTS.includes(saved()) ? saved() : "CRYPTO_DIP_REVERSAL";
  const pick = (id) => { window.location.hash = `#/paper/${id}`; };
  const box = useRef(null);
  const tip = useRef(null);
  const [pf, setPf] = useState(FILTERS);                              // open-positions filters
  const [tf, setTf] = useState(FILTERS);                              // closed-trades filters
  const posRows = sortRows(filterRows(d?.positions ?? [], pf), pf.sort);
  const tradeRows = sortRows(filterRows(d?.trades ?? [], tf), tf.sort);
  const posPaged = usePaged(posRows, pf.size);
  const tradePaged = usePaged(tradeRows, tf.size);
  const setter = (set, paged) => (k, v) => { set((f) => (k == null ? { ...FILTERS, sort: f.sort, size: f.size } : { ...f, [k]: v })); paged.setPage(0); };
  useEffect(() => { setPf(FILTERS); setTf(FILTERS); }, [account]);   // another account: its own strategies, start clean
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    setD(null);
    try { localStorage.setItem("paperAccount", account); } catch { /* private window */ }
    const load = () => getPaper(account).then((x) => { setD(x); setError(""); setLoadedAt(new Date()); }).catch((e) => setError(e.message));
    load();
    const id = setInterval(load, 60000);
    return () => clearInterval(id);
  }, [account, reloadKey]);

  useEffect(() => {
    if (!box.current || (d?.equity?.length ?? 0) < 2) return undefined;
    const chart = createChart(box.current, baseOptions(colors, 260));
    const money = { type: "custom", formatter: signed };            // the axis reads in rupees of profit / loss: +₹1,754 / -₹12,000
    const initial = d.account?.initial_capital ?? 0;
    const pnl = pnlByDay(d.equity.map((e) => [e.date, e.current_capital]), initial, d.deposits);
    const s = chart.addBaselineSeries({ baseValue: { type: "price", price: 0 }, lineWidth: 2, priceLineVisible: false, priceFormat: money,
      topLineColor: colors.gain, topFillColor1: withAlpha(colors.gain, 0.3), topFillColor2: withAlpha(colors.gain, 0.03),
      bottomLineColor: colors.loss, bottomFillColor1: withAlpha(colors.loss, 0.03), bottomFillColor2: withAlpha(colors.loss, 0.3),
      crosshairMarkerRadius: 5, crosshairMarkerBorderColor: colors.panel });
    s.setData(pnl);
    s.createPriceLine({ price: 0, color: withAlpha(colors.muted, 0.7), lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: "start" });
    const exp = pnlByDay(Object.entries(d.vs_backtest?.expected ?? {}), initial, d.deposits);
    let b = null;
    if (exp.length) {                                              // the backtest over the same days, checked nightly
      b = chart.addLineSeries({ color: colors.muted ?? "#64748b", lineWidth: 2, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, priceFormat: money });
      b.setData(exp);
    }
    chart.subscribeCrosshairMove((p) => {                          // the hover card: that day's profit / loss in rupees
      const el = tip.current;
      const v = p.time && p.point && p.seriesData.get(s);
      if (!el) return;
      if (!v) { el.hidden = true; return; }
      const day = dayKey(p.time), ch = dayChange(pnl, day), bv = b && p.seriesData.get(b);
      el.innerHTML = `<span class="t-day">${longDate(day)}</span><b class="${tone(v.value)}">${signed(v.value)}</b><span class="t-k">since the start</span>`
        + (ch == null ? "" : ch === 0 ? `<span class="t-row">that day: no change</span>` : `<span class="t-row">that day <b class="${tone(ch)}">${signed(ch)}</b></span>`)
        + (bv ? `<span class="t-row">backtest <b>${signed(bv.value)}</b></span>` : "");
      el.hidden = false;
      const w = el.offsetWidth, max = box.current.clientWidth - w - 70;   // keep clear of the price axis
      el.style.left = `${Math.max(6, Math.min(p.point.x + 16 > max ? p.point.x - w - 16 : p.point.x + 16, max))}px`;
    });
    chart.priceScale("right").applyOptions({ scaleMargins: { top: 0.12, bottom: 0.08 } });   // the top price label was cut off
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [d, colors]);

  const acc = d?.account ?? {};
  const open = (d?.positions ?? []).reduce((a, p) => a + (p.profit_now ?? 0), 0);
  const value = (acc.current_capital ?? 0) + open;
  const shown = useCountUp(d ? value : 0);

  const switcher = (
    <div className="seg" role="tablist" aria-label="Paper account">
      {ACCOUNTS.filter((id) => !d?.accounts || d.accounts.some((a) => a.id === id)).map((id) => <button key={id} type="button" role="tab" aria-selected={id === account} className={id === account ? "on" : ""} style={{ "--c": ACCOUNT_COLOR[id] }} onClick={() => pick(id)}><i />{ACCOUNT_SHORT[id]}</button>)}
    </div>
  );
  if (error) return <div className="acct-page">{switcher}<div className="panel error" role="alert">{error}</div></div>;
  if (!d) return <div className="acct-page">{switcher}<div className="panel none">Loading the paper account...</div></div>;
  if (!d.available) return <div className="panel none">There is no paper-trading account yet.</div>;

  const tab = d.accounts?.find((a) => a.id === d.account_id) ?? {};
  const gain = value - (acc.initial_capital ?? 0);
  const crypto = d.account_id.startsWith("CRYPTO");
  const noun = crypto ? "Coin" : EQUITY.has(d.account_id) ? "Stock" : "Contract";
  const byStrategy = Object.values([...d.positions.map((p) => ({ k: p.strategy, openPnl: p.profit_now ?? 0, booked: 0 })),
    ...d.trades.map((t) => ({ k: t.strategy, openPnl: 0, booked: t.net_pnl ?? 0 }))].reduce((m, x) => {
    const r = m[x.k] ?? (m[x.k] = { name: x.k, label: STRATEGY_LABEL[x.k] ?? x.k, openPnl: 0, booked: 0 });
    r.openPnl += x.openPnl; r.booked += x.booked; return m;
  }, {}));
  const pct = acc.initial_capital ? (gain / acc.initial_capital) * 100 : 0;
  const strategies = (rows) => [...new Set(rows.map((r) => r.strategy).filter(Boolean))];
  const shownTotals = totals(tradeRows);
  const chip = (s) => s && <span className="st-chip" style={{ "--sc": STRATEGY[s]?.[1] ?? "#64748b" }}>{STRATEGY[s]?.[0] ?? s}</span>;
  const none = (rows, all, what, clear) => (rows.length ? null : <p className="none">{all.length ? <>No {what} match these filters. <button type="button" className="linkish" onClick={() => clear(null)}>Clear filters</button></> : null}</p>);
  const setP = setter(setPf, posPaged), setT = setter(setTf, tradePaged);
  return (
    <div className="acct-page ac" style={{ "--c": ACCOUNT_COLOR[d.account_id] }}>
      <div className="acct-head">
        <div className="ah-t"><i className="sw" /><div><h1>{tab.label ?? d.account_id}</h1><span className="ah-s">{tab.strategies} · {tab.market_text}</span></div></div>
        {switcher}
      </div>

      <section className="ac-top">
        <div className="ac-hero">
          <div className="ac-head">
            <div className="ac-value">
              <span className="k">Account value</span>
              <b className="ac-big">{inr(shown)}</b>
              <span className={`ac-gain ${tone(gain)}`}><b>{signed(gain)}</b> {pct >= 0 ? "+" : "-"}{Math.abs(pct).toFixed(1)}%<small>since the start on {inr(acc.initial_capital ?? 0)}</small></span>
            </div>
            <dl className="ac-stats">
              <div><dt>Open trades now</dt><dd className={tone(open)}>{signed(open)}</dd><small>{d.positions.length} open</small></div>
              <div><dt>Booked profit</dt><dd className={tone(d.stats.net)}>{signed(d.stats.net)}</dd><small>{d.stats.closed ? `${d.stats.closed} sold, ${d.stats.wins} won` : "nothing sold yet"}</small></div>
              <div><dt>Blocked as margin</dt><dd>{inr(acc.margin_used ?? 0)}</dd><small>free {inr(acc.free_cash ?? 0)}</small></div>
              <div><dt>Fees paid</dt><dd>{inr(d.stats.fees)}</dd><small>on closed trades</small></div>
            </dl>
          </div>
          <div className="ac-chart-h"><h2>Profit / loss by day</h2>{loadedAt && <span>updated {loadedAt.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}, every minute</span>}</div>
          {d.equity.length > 1 ? <div className="tv-wrap"><div ref={box} className="tv-box" /><div ref={tip} className="pnl-tip" hidden /></div> : <p className="none">The line starts after the account's second day; today it is {inr(d.equity[0]?.current_capital ?? acc.initial_capital ?? 0)}.</p>}
          {d.vs_backtest?.expected && <p className="chart-key"><i className="k-real" />profit / loss from sold trades, green above the start and red below <i className="k-bt" />its backtest over the same days, incl. open trades (checked nightly)</p>}
        </div>

        <aside className="ac-side">
          <Pane title="Engine" meta={ACCOUNT_SHORT[d.account_id]}>
            <div className={`engine-line ${d.engine?.ok === false ? "bad" : "good"}`}><i className={`led ${d.engine?.ok === false ? "bad" : "good"}`} />{d.engine?.text}</div>
            <details className="ac-more"><summary>How this account trades</summary>
              <p className="about">{ABOUT[d.account_id]}</p>
              <p className="note">Practice money, live prices from {crypto ? "Delta Exchange India" : "Upstox"}. Open trades are valued every minute; the account changes only when a trade is sold.</p>
              {acc.business_value != null && <p className="note">If all sold now: {inr(acc.pretax_value)} before tax, {inr(acc.business_value)} as business income, {inr(acc.strict_value)} under the strict crypto rule.</p>}
              <ResetAccount accountId={d.account_id} startMoney={acc.initial_capital} onReset={(acct, typed) => resetPaper(acct, typed).then((r) => { setReloadKey((k) => k + 1); return r; })} />
            </details>
          </Pane>
          <Pane title="Today" meta="this morning's decisions">
            {d.plan?.length ? <ul className="today-list">{d.plan.map((line) => <li key={line}>{line}</li>)}</ul>
              : <p className="none">{crypto ? "Checks all 10 coins after every 5-minute candle; a buy shows up under open positions." : "Nothing decided yet today. This fills after the engine's morning run."}</p>}
          </Pane>
          {byStrategy.length > 1 && (
            <Pane title="By strategy" meta="open now / booked">
              <ul className="by-st">{byStrategy.map((r) => <li key={r.name}>{chip(r.name)}<span className={tone(r.openPnl)}>{signed(r.openPnl)}</span><b className={tone(r.booked)}>{signed(r.booked)}</b></li>)}</ul>
            </Pane>)}
          <Pane title="Paper vs backtest" meta="checked every night">
            {d.vs_backtest ? <VsBacktest v={d.vs_backtest} /> : <p className="none">The first check runs tonight at 00:30.</p>}
          </Pane>
        </aside>
      </section>

      <Pane title={`Open positions (${d.positions.length})`} meta="profit now = the price move; if sold now also takes off fees and the buy-sell gap" className="ac-table">
        {!d.positions.length ? <p className="none">Nothing open right now. {ABOUT[d.account_id]}</p> : (<>
          <TableFilters f={pf} set={setP} strategies={strategies(d.positions)} noun={noun} words={["In profit", "In loss"]} periodWord="Bought" />
          {none(posRows, d.positions, "positions", setP) ?? (
            <div className="table-wrap"><table className="blotter cards">
              <thead><tr><th>{noun}</th><th className="n">Bought at</th><th className="n">Now</th><th className="n">Move</th>
                <th className="n">Profit now</th><th className="n">If sold now</th><th className="n">{EQUITY.has(d.account_id) ? "Money in it" : "Margin"}</th><th>Since</th></tr></thead>
              <tbody>{posPaged.rows.map((p) => (
                <tr key={p.symbol} className="flash">
                  <td className="c-name"><b>{p.symbol}</b>{p.direction === "short" && <span className="side sell">SELL</span>}{chip(p.strategy)}<small>{p.size_text ?? qtyFmt(p.qty)}</small></td>
                  <td className="n" data-label="Bought at">{pxFmt(p.entry_price)}</td>
                  <td className="n" data-label="Now"><b>{pxFmt(p.price_now)}</b>{p.bid != null && p.ask != null && <small>buyers {pxFmt(p.bid)} / sellers {pxFmt(p.ask)}</small>}</td>
                  <td className={`n ${p.move_pct == null ? "" : tone(p.move_pct)}`} data-label="Move">{p.move_pct == null ? "-" : `${p.move_pct >= 0 ? "+" : ""}${p.move_pct.toFixed(2)}%`}</td>
                  <td className="n" data-label="Profit now">{p.profit_now == null ? "-" : <span className={`pl ${tone(p.profit_now)}`}>{signed(p.profit_now)}</span>}</td>
                  <td className={`n ${p.net_if_sold == null ? "" : tone(p.net_if_sold)}`} data-label="If sold now">{p.net_if_sold == null ? "-" : signed(p.net_if_sold)}</td>
                  <td className="n" data-label={EQUITY.has(d.account_id) ? "Money in it" : "Margin"}>{inr(p.margin_used ?? 0)}</td>
                  <td data-label="Since">{when(p.entry_time)}</td>
                </tr>))}</tbody>
            </table><TableFoot f={pf} set={setP} paged={posPaged} /></div>)}
        </>)}
      </Pane>

      <Pane title="Closed trades" meta={d.trades.length ? `${d.trades.length} in all` : ""} className="ac-table">
        {!d.trades.length ? <p className="none">No closed trades yet. Finished trades and their profit after fees appear here.</p> : (<>
          <TableFilters f={tf} set={setT} strategies={strategies(d.trades)} noun={noun} />
          <p className="tf-sum">{shownTotals.n} trade{shownTotals.n === 1 ? "" : "s"} shown, {shownTotals.won} won, <b className={tone(shownTotals.net)}>{signed(shownTotals.net)}</b> after fees</p>
          {none(tradeRows, d.trades, "trades", setT) ?? (
            <div className="table-wrap"><table className="blotter cards">
              <thead><tr><th>{noun}</th><th>Bought</th><th>Sold</th><th className="n">Qty</th><th className="n">Buy</th><th className="n">Sell</th><th className="n">Fees</th><th className="n">Profit after fees</th><th>Why it ended</th></tr></thead>
              <tbody>{tradePaged.rows.map((t, i) => <tr key={`${t.symbol}${t.exit_dt}${i}`}>
                <td className="c-name"><b>{t.symbol}</b>{chip(t.strategy)}</td><td data-label="Bought">{when(t.entry_dt)}</td><td data-label="Sold">{when(t.exit_dt)}</td>
                <td className="n" data-label="Qty">{qtyFmt(t.qty)}</td><td className="n" data-label="Buy">{pxFmt(t.entry_price)}</td><td className="n" data-label="Sell">{pxFmt(t.exit_price)}</td>
                <td className="n" data-label="Fees">{inr(t.total_friction ?? 0)}</td>
                <td className="n" data-label="Profit after fees"><span className={`pl ${tone(t.net_pnl ?? 0)}`}>{signed(t.net_pnl ?? 0)}</span></td>
                <td className="c-why" data-label="Why it ended">{whyText(t.exit_reason)}</td></tr>)}</tbody>
            </table><TableFoot f={tf} set={setT} paged={tradePaged} /></div>)}
        </>)}
      </Pane>
    </div>
  );
}

const day = (s) => new Date(s).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
function VsBacktest({ v }) {
  if (!v) return null;
  if (v.note) return <p className="none">Not compared yet: {v.note}.</p>;
  const diff = [...v.only_paper.map((x) => `${x.sym} ${day(x.day)}: paper bought, backtest did not`),
    ...v.only_backtest.map((x) => `${x.sym} ${day(x.day)}: backtest bought, paper did not`)];
  return (
    <div className="vs2">
      <div className="vs2-n"><span><b>{v.matched}</b> buys match</span><span className={diff.length ? "warn" : ""}><b>{diff.length}</b> differ</span></div>
      <p className="note">Since {day(v.start)}{v.avg_fill_gap_pct != null ? `. Paper fills are ${v.avg_fill_gap_pct >= 0 ? "+" : ""}${v.avg_fill_gap_pct}% vs the backtest on average` : ""}.</p>
      {diff.length > 0 && <details className="ac-more"><summary>Show the {diff.length} difference{diff.length === 1 ? "" : "s"}</summary><ul>{diff.map((x) => <li key={x}>{x}</li>)}</ul></details>}
    </div>
  );
}
