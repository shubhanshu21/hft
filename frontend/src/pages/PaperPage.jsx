import Loader from "../components/ui/Loader.jsx";
import { BLOTTER, CARD, CARDS, ERROR, FLASH_ROW, LINK_BTN, NONE, NOTE_SM, SEG, TABLE_WRAP, led, plPill, segBtn } from "../lib/ui.js";
import PageHead from "../components/ui/PageHead.jsx";
import { useEffect, useRef, useState } from "react";
import { createChart } from "lightweight-charts";
import { baseOptions } from "../components/charts/chartOptions.js";
import { getPaper, moveMoney, resetPaper } from "../api/client.js";
import MoneyBox from "../components/paper/MoneyBox.jsx";
import ResetAccount from "../components/paper/ResetAccount.jsx";
import TableFilters, { FILTERS, STRATEGY, TableFoot } from "../components/paper/TableFilters.jsx";
import Pane from "../components/ui/Pane.jsx";
import { usePaged } from "../hooks/usePaged.js";
import { useTheme, withAlpha } from "../hooks/useTheme.js";
import { useCountUp } from "../hooks/useCountUp.js";
import { inr, longDate, signed, tone, whyText, inrWords, qty } from "../lib/format.js";
import { ACCOUNT_COLOR, ACCOUNT_SHORT } from "../lib/overview.js";
import { chartRows, dayChange, dayKey, pnlByDay } from "../lib/pnl.js";
import { filterRows, sortRows, totals } from "../lib/tableFilter.js";

const STRATEGY_LABEL = { dip_reversal: "Crypto dip-reversal", results_gap: "Results-day gap-up", momentum_12_1: "12-month momentum", earnings_drift: "Earnings drift (swing)" };
const ABOUT = {
  CRYPTO_DIP_REVERSAL: "Buys a sharp dip on 11 coins' perpetual futures, 5 seconds after every 5-minute candle closes -- but skips it when Binance open interest rose during the dip (new sellers piling in). Exits at +15%, -7%, the middle band or after 24 hours.",
  RESULTS_GAP: "Your one equity account: three strategies share it. Results gap (4x of the whole account since 12 Dec 2026, same day): at 09:30 it buys liquid stocks that opened 7%+ above the market after results and kept rising, and sells them at 15:20. Earnings drift (75% of the account since 12 Dec 2026, up to 5 stocks): buys at the open stocks whose results jumped 4%+ vs the market on 2x volume, and sells them at the open 40 trading days later. Momentum (75% of the account, since 23 Nov 2026): on the first trading day of each month, the 20 stocks with the best 12-month return among the 300 most-traded, bought at the open and kept while they stay in the top 20. Swing holdings are cash only.",
};
const when = (s) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }) : "-");
const qtyFmt = (q) => (q == null ? "-" : Number(q).toLocaleString("en-IN", { maximumFractionDigits: 4 }));
const pxFmt = (p) => (p == null ? "-" : Number(p).toFixed(Math.abs(p) < 10 ? 4 : 2));   // small coin prices (DOGE 0.09) need more decimals
const ACCOUNTS = ["CRYPTO_DIP_REVERSAL", "RESULTS_GAP"];
/** "show more" with a small chevron that turns when open */
const MORE = "group/more mt-2.5";
const MORE_SUM = "inline-flex min-h-8 cursor-pointer list-none items-center gap-2 text-sm font-semibold text-accent [&::-webkit-details-marker]:hidden "
  + "before:size-1.5 before:-rotate-45 before:border-r-2 before:border-b-2 before:border-current before:transition-transform before:content-[''] group-open/more:before:rotate-45 "
  + "focus-visible:rounded focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";
const MORE_LIST = "mt-1.5 mb-0 max-h-[260px] overflow-auto pl-[18px] text-sm leading-[1.55] text-fg-2";
const P_NONE = `m-0 ${NONE}`;
const EQUITY = new Set(["RESULTS_GAP"]);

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
    const live = (d.account?.current_capital ?? 0) + (d.positions ?? []).reduce((a, p) => a + (p.profit_now ?? 0), 0);
    const pnl = pnlByDay(chartRows(d.equity, new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), live), initial, d.deposits);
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
      const row = "mt-[3px]", fig = "font-semibold tabular-nums";
      el.innerHTML = `<span class="font-semibold text-fg-2">${longDate(day)}</span><b class="mt-0.5 text-base ${fig} ${tone(v.value)}">${signed(v.value)}</b><span>since the start</span>`
        + (ch == null ? "" : ch === 0 ? `<span class="${row}">that day: no change</span>` : `<span class="${row}">that day <b class="${fig} ${tone(ch)}">${signed(ch)}</b></span>`)
        + (bv ? `<span class="${row}">backtest <b class="${fig} text-fg-2">${signed(bv.value)}</b></span>` : "");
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
    <div className={`${SEG} max-sm:flex max-sm:w-full`} role="tablist" aria-label="Paper account">
      {ACCOUNTS.filter((id) => !d?.accounts || d.accounts.some((a) => a.id === id)).map((id) => <button key={id} type="button" role="tab" aria-selected={id === account} className={`${segBtn(id === account)} max-sm:flex-1`} onClick={() => pick(id)}><i className="size-2 rounded-full" style={{ background: ACCOUNT_COLOR[id] }} />{ACCOUNT_SHORT[id]}</button>)}
    </div>
  );
  if (error) return <div className="flex flex-col gap-4">{switcher}<div className={`${CARD} ${ERROR}`} role="alert">{error}</div></div>;
  if (!d) return <div className="flex flex-col gap-4">{switcher}<Loader text="Loading the account…" /></div>;
  if (!d.available) return <div className={`${CARD} text-sm text-muted`}>There is no paper-trading account yet.</div>;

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
  const chip = (s) => s && <span className="inline-flex items-center gap-[5px] rounded-full bg-[color-mix(in_srgb,var(--sc)_10%,#fff)] py-0.5 pr-2 pl-[7px] text-xs font-semibold whitespace-nowrap text-(--sc) before:size-1.5 before:rounded-full before:bg-(--sc) before:content-['']"
    style={{ "--sc": STRATEGY[s]?.[1] ?? "#64748b" }}>{STRATEGY[s]?.[0] ?? s}</span>;
  const none = (rows, all, what, clear) => (rows.length ? null : <p className={P_NONE}>{all.length ? <>No {what} match these filters. <button type="button" className={LINK_BTN} onClick={() => clear(null)}>Clear filters</button></> : null}</p>);
  const setP = setter(setPf, posPaged), setT = setter(setTf, tradePaged);
  return (
    <div style={{ "--c": ACCOUNT_COLOR[d.account_id] }}>
      <PageHead title={tab.label ?? d.account_id} sub={`${tab.strategies} · ${tab.market_text}`} lead={<i className="h-10 w-1.5 shrink-0 rounded-[3px] bg-(--c)" />}>{switcher}</PageHead>

      <section className="grid grid-cols-[minmax(0,1fr)_360px] items-start gap-4 max-[1280px]:grid-cols-[minmax(0,1fr)_320px] max-[1100px]:grid-cols-1">
        <div className="flex min-w-0 flex-col gap-4">
        <div className="relative flex min-w-0 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white px-[22px] pt-[22px] pb-4 shadow-xs before:absolute before:inset-x-0 before:top-0 before:h-[3px] before:bg-(--c) before:content-[''] max-sm:px-3.5 max-sm:pt-[18px] max-sm:pb-3">
          <div className="flex flex-wrap items-end justify-between gap-x-7 gap-y-[18px] border-b border-line pb-4">
            <div>
              <span className="block text-sm font-medium text-muted">Account value</span>
              <span className="mt-0.5 mb-2.5 flex flex-wrap items-baseline gap-x-3 gap-y-1"><b className="text-3xl leading-[1.05] max-sm:text-2xl font-bold tracking-[-.04em] tabular-nums">{inr(shown)}</b><span className="text-sm font-medium tracking-normal text-muted">{inrWords(shown)}</span></span>
              <span className={`inline-flex flex-wrap items-baseline gap-x-2 gap-y-0.5 rounded-full px-3 py-[5px] text-sm font-semibold tabular-nums ${gain >= 0 ? "bg-gain-bg text-gain" : "bg-loss-bg text-loss"}`}><b className="text-sm font-bold">{signed(gain)}</b> {pct >= 0 ? "+" : "-"}{Math.abs(pct).toFixed(1)}%<small className="text-xs font-normal text-fg-2">since the start on {inr(acc.initial_capital ?? 0)}</small></span>
              {(d.stats.dividends > 0 || d.stats.tax_paid > 0) && <span className="mt-2 block text-xs text-muted">{d.stats.dividends > 0 && <>includes dividends <b className="text-gain">{inr(d.stats.dividends)}</b></>}{d.stats.dividends > 0 && d.stats.tax_paid > 0 && " · "}{d.stats.tax_paid > 0 && <>income tax already taken out <b className="text-fg">{inr(d.stats.tax_paid)}</b></>}</span>}
            </div>
            <dl className="m-0 grid grid-cols-[repeat(4,auto)] max-[1280px]:grid-cols-[repeat(2,auto)] max-[1280px]:gap-y-2.5 max-sm:w-full max-sm:grid-cols-2 [&>div]:min-w-0 [&>div]:border-l [&>div]:border-line [&>div]:px-[18px] [&>div]:py-0.5 max-sm:[&>div]:px-2.5 max-sm:[&>div:nth-child(odd)]:border-l-0 max-sm:[&>div:nth-child(odd)]:pl-0 [&_dt]:text-sm [&_dt]:font-medium [&_dt]:text-muted [&_dd]:mx-0 [&_dd]:mt-[3px] [&_dd]:mb-px [&_dd]:text-lg [&_dd]:font-bold [&_dd]:tracking-[-.02em] [&_dd]:whitespace-nowrap [&_dd]:tabular-nums [&_small]:text-xs [&_small]:whitespace-nowrap [&_small]:text-muted">
              <div><dt>Open trades now</dt><dd className={tone(open)}>{signed(open)}</dd><small>{d.positions.length} open</small></div>
              <div><dt>Booked profit</dt><dd className={tone(d.stats.net)}>{signed(d.stats.net)}</dd><small>{d.stats.closed ? `${d.stats.closed} sold, ${d.stats.wins} won` : "nothing sold yet"}</small></div>
              <div><dt>Blocked as margin</dt><dd>{inr(acc.margin_used ?? 0)}</dd><small>free {inr(acc.free_cash ?? 0)}</small></div>
              <div><dt>Fees paid</dt><dd>{inr(d.stats.fees)}</dd><small>on closed trades</small></div>
            </dl>
          </div>
          <div className="mt-4 mb-2 flex flex-wrap items-baseline gap-x-2.5 gap-y-1"><h2 className="m-0 text-sm font-bold text-gray-900">Profit / loss by day</h2>{loadedAt && <span className="text-xs text-muted">updated {loadedAt.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}, every minute</span>}</div>
          {d.equity.length > 1 ? <div className="relative h-[380px] max-sm:h-[260px]"><div ref={box} className="absolute inset-0 overflow-hidden rounded-lg" /><div ref={tip} className="pointer-events-none absolute top-2.5 left-0 z-[3] grid min-w-[150px] gap-px rounded-[10px] border border-line bg-panel px-3 pt-[9px] pb-2.5 text-xs text-muted shadow-[0_8px_24px_rgba(11,18,32,.10)] [&[hidden]]:hidden" hidden /></div> : <p className={P_NONE}>The line starts after the account's second day; today it is {inr(d.equity[0]?.current_capital ?? acc.initial_capital ?? 0)}.</p>}
          {d.vs_backtest?.expected && <p className="mt-1.5 mb-0 flex items-center gap-1.5 text-xs text-muted"><i className="ml-2 inline-block h-[3px] w-[18px] shrink-0 rounded-sm bg-linear-to-r from-gain from-50% to-loss to-50%" />profit / loss incl. open trades (open part saved nightly; today live), green above the start and red below <i className="ml-2 inline-block h-0 w-[18px] shrink-0 [border-top:2px_dashed_var(--muted)]" />its backtest over the same days, incl. open trades (checked nightly)</p>}
        </div>
          {/* 2026-12-11: these sit under the chart so the left column has no empty gap beside the tall Engine + Money cards */}
          <div className="grid grid-cols-3 items-start gap-4 max-[760px]:grid-cols-1">
            <Pane icon="calendar" title="Today" meta="this morning's decisions">
              {d.plan?.length ? <ul className="m-0 pl-[18px] text-sm leading-normal text-fg [&>li+li]:mt-1.5">{d.plan.map((line) => <li key={line}>{line}</li>)}</ul>
                : <p className={P_NONE}>{crypto ? "Checks all 11 coins after every 5-minute candle; a buy shows up under open positions." : "Nothing decided yet today. This fills after the engine's morning run."}</p>}
            </Pane>
            {byStrategy.length > 1 && (
              <Pane icon="layers" title="By strategy" meta="open now / booked">
                <ul className="m-0 list-none p-0">{byStrategy.map((r) => <li key={r.name} className="grid grid-cols-[1fr_auto_auto] items-center gap-3.5 border-b border-line py-2 text-sm font-semibold tabular-nums last:border-b-0 [&>span:first-child]:justify-self-start">{chip(r.name)}<span className={tone(r.openPnl)}>{signed(r.openPnl)}</span><b className={tone(r.booked)}>{signed(r.booked)}</b></li>)}</ul>
              </Pane>)}
            <Pane icon="percent" title="Paper vs backtest" meta="checked every night">
              {d.vs_backtest ? <VsBacktest v={d.vs_backtest} /> : <p className={P_NONE}>The first check runs tonight at 00:30.</p>}
            </Pane>
          </div>
        </div>

        <aside className="flex min-w-0 flex-col gap-4 max-[1100px]:grid max-[1100px]:grid-cols-2 max-sm:flex">
          <Pane icon="clock" title="Engine" meta={ACCOUNT_SHORT[d.account_id]}>
            <div className={`flex items-center gap-[9px] rounded-[10px] px-3 py-2.5 text-sm font-semibold ${d.engine?.ok === false ? "bg-loss-bg text-loss" : "bg-gain-bg text-fg"}`}><i className={led(d.engine?.ok === false ? "bad" : "good")} />{d.engine?.text}</div>
            <details className={MORE}><summary className={MORE_SUM}>How this account trades</summary>
              <p className="mt-3 mb-1.5 text-sm leading-[1.55] text-fg-2">{ABOUT[d.account_id]}</p>
              <p className={NOTE_SM}>Practice money, live prices from {crypto ? "Delta Exchange India" : "Upstox"}. Open trades are valued every minute; the account changes only when a trade is sold.</p>
              {acc.pretax_value != null && <p className={NOTE_SM}>If all sold now: {inr(acc.pretax_value)} before income tax (this year's tax for you as one person is on the Desk).</p>}
              <ResetAccount accountId={d.account_id} startMoney={acc.initial_capital} onReset={(acct, typed) => resetPaper(acct, typed).then((r) => { setReloadKey((k) => k + 1); return r; })} />
            </details>
          </Pane>
          <Pane icon="wallet" title="Money in / out" meta={`put in ${inr(acc.initial_capital ?? 0)}`}>
            <MoneyBox acc={acc} ledger={d.ledger} onMove={(kind, amount, note) => moveMoney(d.account_id, kind, amount, note).then((r) => getPaper(d.account_id).then((x) => { setD(x); return r; }))} />
          </Pane>
        </aside>
      </section>

      <Pane fold icon="coins" title={`Open positions (${d.positions.length})`} meta="profit now = the price move; if sold now also takes off fees and the buy-sell gap" className="mt-4">
        {!d.positions.length ? <p className={P_NONE}>Nothing open right now. {ABOUT[d.account_id]}</p> : (<>
          <TableFilters f={pf} set={setP} strategies={strategies(d.positions)} noun={noun} words={["In profit", "In loss"]} periodWord="Bought" />
          {none(posRows, d.positions, "positions", setP) ?? (
            <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
              <thead><tr><th>{noun}</th><th className="n">Qty</th><th className="n">Bought at</th><th className="n">Now</th><th className="n">Move</th>
                <th className="n">Profit now</th><th className="n">If sold now</th><th className="n">{EQUITY.has(d.account_id) ? "Money in it" : "Margin"}</th><th>Since</th>{EQUITY.has(d.account_id) && <th>Sells</th>}</tr></thead>
              <tbody>{posPaged.rows.map((p) => (
                <tr key={p.symbol} className={FLASH_ROW}>
                  <td className="c-name max-sm:col-span-full"><b className="mr-2">{p.symbol}</b>{p.direction === "short" && <span className="ml-1 rounded-[5px] bg-loss-bg px-1.5 py-0.5 text-xs font-bold text-loss">SELL</span>}{chip(p.strategy)}<small>{p.size_text ?? qtyFmt(p.qty)}</small></td>
                  <td className="n" data-label="Qty">{qty(p.qty)}</td>
                  <td className="n" data-label="Bought at">{pxFmt(p.entry_price)}</td>
                  <td className="n" data-label="Now" title={p.bid != null && p.ask != null ? `buyers ${pxFmt(p.bid)} / sellers ${pxFmt(p.ask)}` : undefined}><b>{pxFmt(p.price_now)}</b></td>
                  <td className={`n ${p.move_pct == null ? "" : tone(p.move_pct)}`} data-label="Move">{p.move_pct == null ? "-" : `${p.move_pct >= 0 ? "+" : ""}${p.move_pct.toFixed(2)}%`}</td>
                  <td className="n" data-label="Profit now">{p.profit_now == null ? "-" : <span className={plPill(p.profit_now)}>{signed(p.profit_now)}</span>}</td>
                  <td className={`n ${p.net_if_sold == null ? "" : tone(p.net_if_sold)}`} data-label="If sold now">{p.net_if_sold == null ? "-" : signed(p.net_if_sold)}</td>
                  <td className="n" data-label={EQUITY.has(d.account_id) ? "Money in it" : "Margin"}>{inr(p.margin_used ?? 0)}</td>
                  <td className="max-sm:col-span-2" data-label="Since">{when(p.entry_time)}</td>
                  {EQUITY.has(d.account_id) && <td className="max-sm:col-span-2" data-label="Sells" title={p.sell_plan?.why}>{p.sell_plan ? <>{day(p.sell_plan.date)}<small className="block text-muted">{p.sell_plan.why.split(":")[0]}{p.strategy === "momentum_12_1" ? " check" : ""}</small></> : "-"}</td>}
                </tr>))}</tbody>
            </table><TableFoot f={pf} set={setP} paged={posPaged} /></div>)}
        </>)}
      </Pane>

      <Pane fold icon="receipt" title="Closed trades" meta={d.trades.length ? `${d.trades.length} in all` : ""} className="mt-4">
        {!d.trades.length ? <p className={P_NONE}>No closed trades yet. Finished trades and their profit after fees appear here.</p> : (<>
          <TableFilters f={tf} set={setT} strategies={strategies(d.trades)} noun={noun} />
          <p className="-mt-1 mb-1 text-sm text-muted">{shownTotals.n} trade{shownTotals.n === 1 ? "" : "s"} shown, {shownTotals.won} won, <b className={tone(shownTotals.net)}>{signed(shownTotals.net)}</b> after fees</p>
          {none(tradeRows, d.trades, "trades", setT) ?? (
            <div className={TABLE_WRAP}><table className={`${BLOTTER} ${CARDS}`}>
              <thead><tr><th>{noun}</th><th>Bought</th><th>Sold</th><th className="n">Qty</th><th className="n">Buy</th><th className="n">Sell</th><th className="n">Fees</th><th className="n">Profit after fees</th><th>Why it ended</th></tr></thead>
              <tbody>{tradePaged.rows.map((t, i) => <tr key={`${t.symbol}${t.exit_dt}${i}`}>
                <td className="c-name max-sm:col-span-full"><b className="mr-2">{t.symbol}</b>{chip(t.strategy)}</td><td className="max-sm:col-span-2" data-label="Bought">{when(t.entry_dt)}</td><td className="max-sm:col-span-2" data-label="Sold">{when(t.exit_dt)}</td>
                <td className="n" data-label="Qty">{qtyFmt(t.qty)}</td>{t.exit_reason === "dividend" ? <td className="n text-muted" data-label="Buy / sell" colSpan={2}>held, not sold</td> : <><td className="n" data-label="Buy">{pxFmt(t.entry_price)}</td><td className="n" data-label="Sell">{pxFmt(t.exit_price)}</td></>}
                <td className="n" data-label="Fees">{inr(t.total_friction ?? 0)}</td>
                <td className="n" data-label="Profit after fees"><span className={plPill(t.net_pnl ?? 0)}>{signed(t.net_pnl ?? 0)}</span></td>
                <td className={`max-w-[30ch] whitespace-normal! max-sm:col-span-full max-sm:max-w-none ${t.exit_reason === "disaster_stop" || t.exit_reason === "stop" ? "font-semibold text-loss" : t.exit_reason === "dividend" ? "font-semibold text-gain" : "text-fg-2"}`} data-label="Why it ended">{whyText(t.exit_reason)}</td></tr>)}</tbody>
            </table><TableFoot f={tf} set={setT} paged={tradePaged} /></div>)}
        </>)}
      </Pane>
    </div>
  );
}

const day = (s) => new Date(s).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
function VsBacktest({ v }) {
  if (!v) return null;
  if (v.note) return <p className={P_NONE}>Not compared yet: {v.note}.</p>;
  const diff = [...v.only_paper.map((x) => `${x.sym} ${day(x.day)}: paper bought, backtest did not`),
    ...v.only_backtest.map((x) => `${x.sym} ${day(x.day)}: backtest bought, paper did not`)];
  return (
    <div>
      <div className="flex gap-2.5 [&>span]:flex-1 [&>span]:rounded-[10px] [&>span]:px-3 [&>span]:py-2.5 [&>span]:text-sm [&>span]:font-medium [&>span]:text-fg-2 [&_b]:block [&_b]:text-lg [&_b]:font-bold [&_b]:tracking-[-.02em] [&_b]:text-fg"><span className="bg-gain-bg">
        <b>{v.matched}</b> buys match</span><span className={diff.length ? "bg-[color-mix(in_srgb,#d97706_12%,#fff)]" : "bg-gain-bg"}><b>{diff.length}</b> differ</span></div>
      <p className={`mt-2 mb-0 ${NOTE_SM}`}>Since {day(v.start)}{v.avg_fill_gap_pct != null ? `. Paper fills are ${v.avg_fill_gap_pct >= 0 ? "+" : ""}${v.avg_fill_gap_pct}% vs the backtest on average` : ""}.</p>
      {diff.length > 0 && <details className={MORE}><summary className={MORE_SUM}>Show the {diff.length} difference{diff.length === 1 ? "" : "s"}</summary><ul className={MORE_LIST}>{diff.map((x) => <li key={x}>{x}</li>)}</ul></details>}
    </div>
  );
}
