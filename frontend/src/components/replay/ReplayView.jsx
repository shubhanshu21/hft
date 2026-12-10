import { useState } from "react";
import Panel from "../ui/Panel.jsx";
import EquityLine from "../charts/EquityLine.jsx";
import DrawdownChart from "../charts/DrawdownChart.jsx";
import PlayerControls from "./PlayerControls.jsx";
import PriceChartPanel from "./PriceChartPanel.jsx";
import HoldingsList from "./HoldingsList.jsx";
import TradeFeed, { STRAT_NAME } from "./TradeFeed.jsx";
import MetricsGrid from "../backtest/MetricsGrid.jsx";
import TaxYears from "../backtest/TaxYears.jsx";
import Icon from "../ui/Icon.jsx";
import Sparkline from "../ui/Sparkline.jsx";
import SettingsChips from "../analysis/SettingsChips.jsx";
import MonthlyGrid from "../analysis/MonthlyGrid.jsx";
import YearTable from "../analysis/YearTable.jsx";
import StockTable from "../analysis/StockTable.jsx";
import { usePlayer } from "../../hooks/usePlayer.js";
import { inr, longDate, pct, signed, tone, inrWords } from "../../lib/format.js";
import { splitChange, tally, unitNoun } from "../../lib/replay.js";
import { download, tradesCsv } from "../../lib/analysis.js";
import { STACK, TABLE, TABLE_WRAP } from "../../lib/ui.js";

const MUTED = "text-sm text-muted";
const KEY = "mr-1.5 inline-block h-0 w-4 align-middle";

export default function ReplayView({ result, title, blurb, params, live = false, fileName = "trades.csv" }) {
  const count = result.days.length;
  const player = usePlayer(count, result.events);
  if (live) player.cur = count - 1;                     // a run in progress: always show the newest day
  const [focus, setFocus] = useState(null);             // { sym, at, token }: a clicked trade or stock, shown on the chart
  const select = (f) => { setFocus({ ...f, token: Date.now() }); document.getElementById("price-chart")?.scrollIntoView({ behavior: "smooth", block: "start" }); };
  const start = result.metrics?.start_capital ?? result.equity[0];
  const eq = result.equity[player.cur], change = eq - start;
  const bench = result.benchmark?.[player.cur];
  const totals = tally(result, player.cur);
  const { open: openPnl, tax, nOpen } = splitChange(result, player.cur);   // sold + open + tax = the change (2026-11-21: tax was shown as an open loss)
  return (
    <div className={`@container/replay ${STACK}`}>
      <section className="grid grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] items-center gap-x-8 gap-y-2 rounded-2xl border border-gray-200 bg-white px-7 pt-6 pb-[18px] shadow-xs max-[900px]:grid-cols-1 max-[900px]:px-5 max-[900px]:pt-[22px] max-[900px]:pb-4 max-sm:px-4 max-sm:pt-[18px] max-sm:pb-3.5">
        <div className="flex min-w-0 flex-col gap-1.5">
          {live && <div className="flex flex-wrap items-center gap-2 text-sm font-semibold"><Icon name="chart" size={15} /> {title ?? "Backtest replay"}{blurb && <span className="text-sm font-normal text-muted">{blurb}</span>}</div>}
          <div className={`mt-2 ${MUTED}`}>{live ? "Running: " : ""}{longDate(result.days[player.cur])}</div>
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1"><span className="text-3xl leading-none font-bold tracking-[-.03em] tabular-nums max-sm:text-2xl">{inr(eq)}</span><span className="text-sm font-medium tracking-normal text-muted">{inrWords(eq)}</span></div>
          <div className="mt-1 text-sm text-muted"><span className={`mr-1 rounded-lg px-[9px] py-[3px] font-semibold ${change >= 0 ? "bg-gain-bg text-gain" : "bg-loss-bg text-loss"}`}>{change >= 0 ? "▲" : "▼"} {signed(change)} ({pct(change / start * 100)})</span> since {inr(start)}</div>
          {((nOpen > 0 && Math.abs(openPnl) >= 1) || Math.abs(tax) >= 1) && (
            <div className={MUTED}>= {signed(totals.profit)} from sold trades
              {Math.abs(tax) >= 1 && <> {tax <= 0 ? "−" : "+"} {inr(Math.abs(tax))} income tax</>}
              {nOpen > 0 && Math.abs(openPnl) >= 1 && <> {openPnl >= 0 ? "+" : "−"} {inr(Math.abs(openPnl))} {openPnl >= 0 ? "gain" : "loss"} on {nOpen} open trade{nOpen > 1 ? "s" : ""} (not sold yet)</>}
            </div>
          )}
          {bench != null && (() => {
            const b = (bench / start - 1) * 100, gap = change / start * 100 - b;
            return <div className={`mt-2 self-start rounded-full border border-line bg-panel-2 px-3 py-[5px] text-sm font-medium ${gap >= 0 ? "text-gain" : "text-loss"}`}>{gap >= 0 ? "Beat" : "Behind"} {result.benchmark_label ?? "buy and hold"} ({pct(b)}) by {Math.abs(gap).toFixed(1)} points</div>;
          })()}
          {!live && result.metrics?.final_equity != null && (() => {
            const m = result.metrics, gain = m.final_equity >= m.start_capital;
            const taxed = m.final_pretax != null && Math.abs(m.final_pretax - m.final_equity) > 0.5;
            return (
              <p className="m-0 mt-2.5 max-w-[58ch] text-sm leading-[1.55] text-fg-2 [&_b]:font-semibold [&_b]:text-fg">
                <b>{inr(m.start_capital)}</b> {gain ? "grew to" : "fell to"} <b>{inr(m.final_equity)}</b> after fees{taxed ? " and tax" : ""} between {longDate(result.days[0])} and {longDate(result.days[count - 1])}
                {m.max_drawdown_pct < 0 ? <> — on the way it dropped as much as <b>{Math.abs(m.max_drawdown_pct).toFixed(1)}%</b> below its high point.</> : "."}
              </p>
            );
          })()}
        </div>
        <div className="flex min-w-0 flex-col justify-center gap-2 self-stretch text-accent [&_polyline:last-of-type]:animate-draw-in motion-reduce:[&_polyline:last-of-type]:animate-none">
          <Sparkline values={result.equity.slice(0, player.cur + 1)} bench={result.benchmark ? result.benchmark.slice(0, player.cur + 1) : null} baseline={start} height={190} />
          <div className="flex flex-wrap gap-3.5 text-xs text-muted"><span><i className={`${KEY} border-t-2 border-accent`} /> account value</span>{result.benchmark && <span><i className={`${KEY} [border-top:2px_dashed_color-mix(in_srgb,var(--accent)_60%,transparent)]`} /> {result.benchmark_label ?? "buy and hold"}</span>}<span><i className={`${KEY} [border-top:1px_dashed_color-mix(in_srgb,var(--accent)_50%,transparent)]`} /> starting money</span></div>
        </div>
        <details className="group col-span-full mt-3 border-t border-line pt-2.5"><summary className={`inline-flex cursor-pointer list-none items-center gap-1.5 ${MUTED} before:transition-transform before:content-['▸'] group-open:before:rotate-90`}>Settings used for this run</summary><SettingsChips params={params} /></details>
      </section>
      {result.metrics && (() => {
        const sells = result.events.flatMap((ev, k) => ev.filter((e) => e.t === "sell" && e.pnl != null).map((e) => ({ sym: e.sym, pnl: e.pnl, day: result.days[k] })));
        const by = (f) => sells.length ? sells.reduce((a, b) => (f(b.pnl, a.pnl) ? b : a)) : null;
        return <MetricsGrid metrics={result.metrics} equity={result.equity} best={by((x, y) => x > y)} worst={by((x, y) => x < y)} />;
      })()}
      <TaxYears tax={result.tax} />
      {!live && <PlayerControls sticky player={{ ...player, count }} summary={<><span>Up to <b>{longDate(result.days[player.cur])}</b></span><span><b>{totals.n}</b> trades · <b>{totals.wins}</b> won</span><span>Profit so far (before tax) <b className={tone(totals.profit)}>{signed(totals.profit)}</b></span><span>Fees + funding <b>{inr(totals.fees)}</b></span><span><b>{nOpen}</b> open now</span></>} />}
      <div className="grid items-start gap-[18px] @min-[1080px]/replay:grid-cols-[minmax(0,1fr)_400px]">
        <div className={STACK}>
          <div id="price-chart"><PriceChartPanel result={result} at={player.cur} focus={focus} onSelect={select} controls={!live && <PlayerControls player={{ ...player, count }} idp="fs-" />} /></div>
          <Panel title={result.benchmark ? `Account value (dashed line: ${result.benchmark_label ?? `buying every ${unitNoun(result)} and holding`})` : "Account value"}><EquityLine result={result} upto={player.cur} start={start} /></Panel>
          <Panel title="Drop from the highest account value"><DrawdownChart result={result} upto={player.cur} /></Panel>
        </div>
        <aside className={`${STACK} @min-[1080px]/replay:sticky @min-[1080px]/replay:top-[137px]`}>
          <Panel title="Holding now"><HoldingsList result={result} at={player.cur} /></Panel>
          <Panel title="Trades (click one to see it on the chart)"><TradeFeed result={result} upto={player.cur} onSelect={select} />{!live && <button type="button" className="mt-2.5 w-full" onClick={() => download(fileName, tradesCsv(result))}>Download all trades (CSV)</button>}</Panel>
        </aside>
      </div>
      {!live && result.parts?.length > 1 && (() => {
        const dd = result.parts.some((x) => x.max_drawdown_pct != null), cash = result.parts.some((x) => x.skipped_for_cash != null);
        return (
        <Panel title={result.shared_cash ? "By strategy (one pot of money: each one's share and what it made)" : "By strategy (each one's share of the money and what it made)"}>
          <div className={TABLE_WRAP}><table className={TABLE}>
            <thead><tr><th>Strategy</th><th className="n">Its money</th><th className="n">Profit</th><th className="n">Trades</th><th className="n">Won</th>
              {cash && <th className="n">Skipped, no cash</th>}{dd && <th className="n">Worst fall on its own</th>}</tr></thead>
            <tbody>{result.parts.map((x) => (
              <tr key={x.strategy}><td><b>{STRAT_NAME[x.strategy] ?? x.strategy}</b></td><td className="n">{x.money ?? inr(x.capital)}</td>
                <td className={`n ${tone(x.profit)}`}>{signed(x.profit)}</td><td className="n">{x.trades}</td>
                <td className="n">{x.trades ? `${Math.round(x.wins / x.trades * 100)}%` : "-"}</td>
                {cash && <td className="n">{x.skipped_for_cash ?? "-"}</td>}{dd && <td className="n">{x.max_drawdown_pct != null ? `${x.max_drawdown_pct}%` : "-"}</td>}</tr>))}
            </tbody>
          </table></div>
        </Panel>);
      })()}
      {!live && (
        <div className="grid items-start gap-[18px] [&_.panel]:overflow-x-auto @min-[1080px]/replay:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <div className={STACK}><YearTable result={result} start={start} />
          <MonthlyGrid result={result} start={start} /></div>
          <StockTable result={result} onPick={(sym) => select({ sym, at: -1 })} />
        </div>
      )}
    </div>
  );
}
