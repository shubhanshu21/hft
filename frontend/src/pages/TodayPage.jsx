import { Suspense, lazy, useEffect, useRef, useState } from "react";
import { getPaper } from "../api/client.js";
import { inr, signed, tone, whyText } from "../lib/format.js";
import { ACCOUNT_COLOR, ACCOUNT_SHORT, donutSlices, nextRun, pctOf, statusTone, sumByDate } from "../lib/overview.js";
import { minutesUntil, untilText } from "../lib/palette.js";
import { useCountUp } from "../hooks/useCountUp.js";
import { useOverview } from "../hooks/useOverview.js";
import Sparkline from "../components/ui/Sparkline.jsx";
import PageHead from "../components/ui/PageHead.jsx";
import Pane from "../components/ui/Pane.jsx";
import Tile from "../components/ui/Tile.jsx";
import { BLOTTER, CARD, ERROR, FLASH_ROW, NONE, TABLE_WRAP, led } from "../lib/ui.js";

const P_NONE = `m-0 ${NONE}`;
const TAG = "inline-flex items-center rounded-md bg-[color-mix(in_srgb,var(--c)_12%,#fff)] px-2 py-[3px] text-xs font-bold text-(--c)";
const LIST = "m-0 list-none p-0 [&>li]:grid [&>li]:items-center [&>li]:border-t [&>li]:border-line [&>li:first-child]:border-t-0";
const SUB = "block text-xs font-normal text-muted";
const TOWERS = "relative h-full min-h-[320px] max-[900px]:min-h-[250px]";   // same box as AccountTowers while it loads

const AccountTowers = lazy(() => import("../components/three/AccountTowers.jsx"));   // three.js only loads here
const webgl = () => { try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; } };

const WHAT = { CRYPTO_DIP_REVERSAL: "Perpetual futures", RESULTS_GAP: "NSE intraday + swing" };
const when = (s) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }) : "-");

/** Desk (2026-10-29 layout redesign): a headline strip, then a dense grid -- value chart, allocation, open positions, engine schedule,
 *  accounts and the latest fills -- like a trading desk's home screen. */
export default function TodayPage() {
  const { data: d, error } = useOverview();
  const [curve, setCurve] = useState(null);
  const [flash, setFlash] = useState(0);
  const last = useRef("");
  useEffect(() => {
    if (!d) return;
    const sig = d.accounts.map((a) => a.value).join();
    if (last.current && sig !== last.current) setFlash((f) => f + 1);
    last.current = sig;
  }, [d]);
  useEffect(() => {                                            // the value line: each account's daily values added up (once per visit)
    if (!d || curve) return;
    const ok = d.accounts.filter((a) => !a.error);
    Promise.all(ok.map((a) => getPaper(a.id).catch(() => ({})))).then((rs) => {
      setCurve([d.totals.start, ...sumByDate(ok, rs.map((r) => r.equity ?? []), d.totals.value)]);   // added up by date, not by position
    });
  }, [d, curve]);
  const total = useCountUp(d?.totals.value ?? 0);
  const [threeOk, setThreeOk] = useState(() => webgl());

  if (error && !d) return <div className={`${CARD} ${ERROR}`} role="alert">{error}</div>;
  if (!d) return <div className={`${CARD} text-sm text-muted`}>Loading your accounts...</div>;
  const t = d.totals, gain = t.value - t.start;
  const ok = d.accounts.filter((a) => !a.error);
  const problems = d.accounts.filter((a) => a.error || statusTone(a.engine) === "bad");
  const positions = ok.flatMap((a) => a.open.map((p) => ({ ...p, acct: a })));
  const slices = donutSlices(d.accounts);
  const R = 52, C = 2 * Math.PI * R;
  const schedule = ok.map((a) => ({ a, ...nextRun(a.engine, new Date(), minutesUntil) })).sort((x, y) => (x.mins ?? 1e9) - (y.mins ?? 1e9));
  const attention = ok.filter((a) => a.differ?.length);
  return (
    <div>
      <PageHead title="Desk" sub="Every paper account, live: its value, open trades and what each engine does next." />
      {threeOk && (
        <section className="relative mb-4 grid min-h-[320px] grid-cols-[minmax(240px,.9fr)_2fr] items-stretch overflow-hidden rounded-[18px] border border-gray-200 bg-white shadow-xs transition-transform duration-[180ms] ease-out will-change-transform [transform:perspective(1000px)_rotateX(var(--rx,0deg))_rotateY(var(--ry,0deg))] motion-reduce:[transform:none] max-[900px]:min-h-0 max-[900px]:grid-cols-1" data-tilt="1.5">
          <div className="z-[1] flex flex-col justify-center gap-1.5 px-[30px] py-7 max-[900px]:px-5 max-[900px]:pt-5 max-[900px]:pb-0">
            <span className="text-sm font-semibold text-muted">Your paper accounts</span>
            <b className="text-3xl leading-[1.05] max-sm:text-2xl font-bold tracking-[-.02em] text-fg tabular-nums">{inr(total)}</b>
            <small className={`text-sm font-semibold ${tone(gain)}`}>{signed(gain)} since start · {d.accounts.length} accounts</small>
            <p className="mt-2.5 mb-0 max-w-[34ch] text-sm leading-normal text-fg-2">Each tower is one account, as tall as its money. Hover to lift it, click to open.</p>
          </div>
          <Suspense fallback={<div className={TOWERS} />}>
            <AccountTowers accounts={ok} onFail={() => setThreeOk(false)} />
          </Suspense>
        </section>)}
      <section className={`mb-4 grid gap-3 max-xl:grid-cols-2 ${threeOk ? "grid-cols-4" : "grid-cols-[1.5fr_repeat(4,minmax(0,1fr))]"}`}>
        {/* the 3D box above already shows the total in big type */}
        <Tile className={threeOk ? "hidden" : "max-xl:col-span-2"} big icon="wallet" label={`Total value · ${d.accounts.length} accounts`} value={inr(total)} sub="paper money, updated every minute" />
        <Tile icon={gain >= 0 ? "up" : "down"} color={gain >= 0 ? "#10b981" : "#ef4444"} label="Since start" value={signed(gain)} tone={tone(gain)} subTone={tone(gain)}
          sub={`${gain >= 0 ? "▲" : "▼"} ${Math.abs(pctOf(t.value, t.start)).toFixed(2)}% on ${inr(t.start)}`} />
        <Tile icon="calendar" color="#f59e0b" label="Today" value={signed(t.today_pnl)} tone={t.today_pnl ? tone(t.today_pnl) : ""}
          sub={`${d.recent.filter((r) => String(r.exit_dt).slice(0, 10) === d.as_of.slice(0, 10)).length} sold today`} />
        <Tile icon="coins" color="#0ea5e9" label="Open positions" value={t.open_count} sub={positions.length ? positions.map((p) => p.symbol).join(", ") : "none"} />
        <Tile icon="clock" color={problems.length ? "#ef4444" : "#9ca3af"} label="Engines" tone={problems.length ? "down" : "up"}
          value={<><span className={`mr-[7px] inline-block size-2 animate-[blink_1.6s_infinite] rounded-full align-middle motion-reduce:animate-none ${problems.length ? "bg-loss" : "bg-gain"}`} />{problems.length ? `${problems.length} down` : `${ok.length} / ${d.accounts.length} up`}</>} sub="checked every 15 min" />
      </section>

      {attention.length > 0 && (
        <div className="mb-3.5 flex flex-wrap items-center gap-x-3.5 gap-y-1.5 rounded-[10px] border border-[color-mix(in_srgb,#d97706_30%,#fff)] bg-[color-mix(in_srgb,#d97706_10%,#fff)] px-3.5 py-2.5 text-sm text-fg" role="status">
          <b>Paper vs backtest:</b>
          {attention.map((a) => (
            <a key={a.id} className="inline-flex items-center gap-1.5 font-semibold text-fg" href={`#/paper/${a.id}`} style={{ "--c": ACCOUNT_COLOR[a.id] }}>
              <i className="size-2 rounded-full bg-(--c)" />{ACCOUNT_SHORT[a.id]}: {a.differ.map((x) => `${x.sym} ${new Date(x.day).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} (${x.side === "only_paper" ? "paper only" : "backtest only"})`).join(", ")}
            </a>))}
          <small className="basis-full text-xs text-muted">trades of the last 5 days that differ from the strategy's backtest -- open the account for why</small>
        </div>)}

      <div className="grid grid-cols-12 gap-4 max-[1280px]:grid-flow-dense">
        <Pane icon="chart" title="Portfolio value" meta={`all accounts · since ${inr(t.start)} start`} className="col-span-8 max-[1280px]:col-span-12">
          {curve && curve.length > 1 ? <Sparkline className="w-full [&_polygon]:animate-fade-in [&_polyline]:animate-fade-in motion-reduce:[&_polygon]:animate-none motion-reduce:[&_polyline]:animate-none" values={curve} baseline={t.start} height={230} color="var(--fg-2)" />
            : <p className={P_NONE}>The line fills in day by day.</p>}
        </Pane>

        <Pane icon="layers" title="Allocation" meta="share of money" className="col-span-4 max-[1280px]:col-span-6 max-[900px]:col-span-12">
          <div className="mt-2.5 flex items-center gap-5">
            <svg className="size-[150px] flex-none" viewBox="0 0 150 150" role="img" aria-label="Share of money in each account">
              <circle cx="75" cy="75" r={R} className="fill-none stroke-grid [stroke-width:16]" />
              {slices.map((s) => <circle key={s.id} cx="75" cy="75" r={R} className="animate-donut fill-none [stroke-width:16] motion-reduce:animate-none" stroke={ACCOUNT_COLOR[s.id]}
                strokeDasharray={`${Math.max(0, s.share * C - 3)} ${C}`} strokeDashoffset={-s.start * C} transform="rotate(-90 75 75)" />)}
              <text x="75" y="72" textAnchor="middle" className="fill-fg font-sans text-sm font-bold">{slices.length}</text>
              <text x="75" y="90" textAnchor="middle" className="fill-muted text-xs">accounts</text>
            </svg>
            <div className="flex min-w-0 flex-1 flex-col">{slices.map((s) => {
              const a = d.accounts.find((x) => x.id === s.id);
              return <div key={s.id} className="my-2 flex items-center gap-2 text-sm font-semibold"><i className="size-2.5 shrink-0 rounded-[3px]" style={{ background: ACCOUNT_COLOR[s.id] }} /><span className="flex flex-col">{ACCOUNT_SHORT[s.id]}<small className={SUB}>{inr(a.value)}</small></span><span className="ml-auto pl-3.5 text-muted">{Math.round(s.share * 100)}%</span></div>;
            })}</div>
          </div>
        </Pane>

        <Pane icon="wallet" title="Accounts" meta="click a row to open it" className="col-span-8 max-[1280px]:col-span-12">
          <div className={TABLE_WRAP}><table className={BLOTTER}>
            <thead><tr><th>Account</th><th className="n">Value</th><th className="n">Since start</th><th className="n">Today</th><th className="n">Open</th><th>Market</th></tr></thead>
            <tbody>{d.accounts.map((a) => {
              if (a.error) return <tr key={a.id}><td>{a.label}</td><td colSpan={5} className="down">{a.error}</td></tr>;
              const pc = pctOf(a.value, a.start);
              return (
                <tr key={`${a.id}-${flash}`} className={FLASH_ROW} onClick={() => { window.location.hash = `#/paper/${a.id}`; }}>
                  <td><a className="flex items-center gap-2.5 text-inherit no-underline" href={`#/paper/${a.id}`}><i className="h-[30px] w-1.5 flex-none rounded-[3px]" style={{ background: ACCOUNT_COLOR[a.id] }} /><span>{a.label}<small>{WHAT[a.id]}</small></span></a></td>
                  <td className="n"><b>{inr(a.value)}</b></td>
                  <td className="n"><span className={tone(pc)}>{pc >= 0 ? "+" : ""}{pc.toFixed(1)}%</span>
                    <span className="mt-1.5 ml-auto block h-[5px] w-[100px] overflow-hidden rounded-[3px] bg-grid"><span className="block h-full origin-left animate-grow-x motion-reduce:animate-none" style={{ width: `${Math.min(100, Math.abs(pc) * 3)}%`, background: pc >= 0 ? "var(--gain)" : "var(--loss)" }} /></span></td>
                  <td className={`n ${a.today_pnl ? tone(a.today_pnl) : ""}`}>{a.today_pnl ? signed(a.today_pnl) : "₹0"}</td>
                  <td className="n">{a.open_count}</td>
                  <td><span className="text-xs font-semibold text-fg-2"><i className={`mr-1.5 inline-block size-[7px] rounded-full align-middle ${a.market_open ? "bg-gain shadow-[0_0_0_3px_var(--gain-bg)]" : "bg-line-strong"}`} />{a.market_open ? "Open" : "Closed"}</span></td>
                </tr>);
            })}</tbody>
          </table></div>
        </Pane>

        <Pane icon="clock" title="Engine schedule" meta="next check" className="col-span-4 max-[1280px]:col-span-6 max-[900px]:col-span-12">
          <ul className={`${LIST} [&>li]:grid-cols-[10px_minmax(0,1fr)_auto] [&>li]:gap-3 [&>li]:py-2.5`}>{schedule.map(({ a, mins, label }) => (
            <li key={a.id}><i className={led(statusTone(a.engine), true)} /><span className="text-sm font-semibold">{ACCOUNT_SHORT[a.id]}<small className={SUB}>{WHAT[a.id]}</small></span>
              <b className="text-right text-sm">{label}<small className={SUB}>{untilText(mins)}</small></b></li>))}
          </ul>
        </Pane>

        {d.tax && <Pane icon="receipt" title="Income tax this year" meta={`${d.tax.fy} · both accounts as one person`} className="col-span-12">
          <div className="flex flex-wrap items-baseline gap-x-8 gap-y-2 text-sm">
            <span>Tax so far <b className="text-lg">{inr(d.tax.tax_so_far)}</b></span>
            <span>Intraday + crypto <b className={tone(d.tax.speculative)}>{inr(d.tax.speculative)}</b></span>
            <span>Swing gains <b>{inr(d.tax.short_term + d.tax.long_term)}</b></span>
            {Object.values(d.tax.carried_losses ?? {}).some((v) => v > 0) && <span>Losses to carry <b>{inr(Object.values(d.tax.carried_losses).reduce((a, b) => a + b, 0))}</b></span>}
            {d.tax.next_due && <span>{d.tax.advance_tax_needed ? <>Pay by {d.tax.next_due.date}: <b>{inr(d.tax.next_due.amount)}</b> in all</> : "No advance tax needed yet (under Rs10,000)"}</span>}
          </div>
          <p className="mt-2 text-xs text-muted">Paper trades, as per Indian law: intraday and crypto profits and losses share one pot, swing gains are taxed apart. Other income {inr(d.tax.settings.other_income)} (TAX_OTHER_INCOME in .env). A Telegram reminder comes 1-3 days before each advance-tax date. Confirm with a CA.</p>
        </Pane>}

        <Pane icon="coins" title="Open positions" meta={`${positions.length} live · prices every minute`} className="col-span-8 max-[1280px]:col-span-12">
          {!positions.length ? <p className={P_NONE}>Nothing open. Each engine buys on its own signal; the schedule shows when each one looks next.</p> : (
            <div className={TABLE_WRAP}><table className={`${BLOTTER} max-sm:[&_td:first-child]:min-w-[7ch] max-sm:[&_td:first-child]:[overflow-wrap:anywhere] max-sm:[&_td:first-child]:whitespace-normal`}>
              <thead><tr><th>Symbol</th><th>Account</th><th className="n">Move</th><th className="n">Profit now</th></tr></thead>
              <tbody>{positions.map((p) => (
                <tr key={`${p.acct.id}-${p.symbol}-${flash}`} className={FLASH_ROW} onClick={() => { window.location.hash = `#/paper/${p.acct.id}`; }}>
                  <td><b>{p.symbol}</b></td>
                  <td><span className={TAG} style={{ "--c": ACCOUNT_COLOR[p.acct.id] }}>{ACCOUNT_SHORT[p.acct.id]}</span></td>
                  <td className={`n ${p.move_pct == null ? "" : tone(p.move_pct)}`}>{p.move_pct == null ? "-" : `${p.move_pct >= 0 ? "+" : ""}${p.move_pct.toFixed(2)}%`}</td>
                  <td className={`n ${p.profit_now == null ? "" : tone(p.profit_now)}`}><b>{p.profit_now == null ? "no price" : signed(p.profit_now)}</b></td>
                </tr>))}</tbody>
            </table></div>)}
        </Pane>

        <Pane icon="receipt" title="Latest fills" meta="sold trades, all accounts" className="col-span-4 max-[1280px]:col-span-12">
          {!d.recent.length ? <p className={P_NONE}>No closed trades yet.</p> : (
            <ul className={`${LIST} [&>li]:grid-cols-[auto_minmax(0,1fr)_auto] [&>li]:gap-2.5 [&>li]:py-[9px]`}>{d.recent.slice(0, 8).map((r, i) => (
              <li key={i}><span className={TAG} style={{ "--c": ACCOUNT_COLOR[r.account] }}>{ACCOUNT_SHORT[r.account]}</span>
                <span className="min-w-0 text-sm font-semibold">{r.symbol}<small className={`${SUB} truncate`} title={whyText(r.exit_reason)}>{when(r.exit_dt)} · {whyText(r.exit_reason)}</small></span>
                <b className={tone(r.net_pnl ?? 0)}>{signed(r.net_pnl ?? 0)}</b></li>))}
            </ul>)}
        </Pane>
      </div>
    </div>
  );
}
