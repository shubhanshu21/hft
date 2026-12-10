import { Suspense, lazy, useEffect, useRef, useState } from "react";
import { getPaper } from "../api/client.js";
import { inr, signed, tone, whyText } from "../lib/format.js";
import { ACCOUNT_COLOR, ACCOUNT_SHORT, donutSlices, nextRun, pctOf, statusTone, sumByDate } from "../lib/overview.js";
import { minutesUntil, untilText } from "../lib/palette.js";
import { useCountUp } from "../hooks/useCountUp.js";
import { useOverview } from "../hooks/useOverview.js";
import Sparkline from "../components/ui/Sparkline.jsx";
import Pane from "../components/ui/Pane.jsx";
import Tile from "../components/ui/Tile.jsx";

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

  if (error && !d) return <div className="panel error" role="alert">{error}</div>;
  if (!d) return <div className="panel none">Loading your accounts...</div>;
  const t = d.totals, gain = t.value - t.start;
  const ok = d.accounts.filter((a) => !a.error);
  const problems = d.accounts.filter((a) => a.error || statusTone(a.engine) === "bad");
  const positions = ok.flatMap((a) => a.open.map((p) => ({ ...p, acct: a })));
  const slices = donutSlices(d.accounts);
  const R = 52, C = 2 * Math.PI * R;
  const schedule = ok.map((a) => ({ a, ...nextRun(a.engine, new Date(), minutesUntil) })).sort((x, y) => (x.mins ?? 1e9) - (y.mins ?? 1e9));
  const attention = ok.filter((a) => a.differ?.length);
  return (
    <div className="desk">
      <div className="mb-4"><h1 className="m-0 text-[1.75rem] font-extrabold tracking-tight text-gray-900">Desk</h1>
        <p className="m-0 mt-1 text-[15px] text-gray-600">Every paper account, live: its value, open trades and what each engine does next.</p></div>
      {threeOk && (
        <section className="hero3d" data-tilt="1.5">
          <div className="hero3d-copy">
            <span className="eyebrow-k">Your paper accounts</span>
            <b className="hero3d-v">{inr(total)}</b>
            <small className={tone(gain)}>{signed(gain)} since start · {d.accounts.length} accounts</small>
            <p>Each tower is one account, as tall as its money. Hover to lift it, click to open.</p>
          </div>
          <Suspense fallback={<div className="towers" />}>
            <AccountTowers accounts={ok} onFail={() => setThreeOk(false)} />
          </Suspense>
        </section>)}
      <section className="mb-4 grid grid-cols-[1.5fr_repeat(4,minmax(0,1fr))] gap-3 max-xl:grid-cols-2">
        <Tile className="max-xl:col-span-2" big icon="wallet" label={`Total value · ${d.accounts.length} accounts`} value={inr(total)} sub="paper money, updated every minute" />
        <Tile icon={gain >= 0 ? "up" : "down"} color={gain >= 0 ? "#10b981" : "#ef4444"} label="Since start" value={signed(gain)} tone={tone(gain)} subTone={tone(gain)}
          sub={`${gain >= 0 ? "▲" : "▼"} ${Math.abs(pctOf(t.value, t.start)).toFixed(2)}% on ${inr(t.start)}`} />
        <Tile icon="calendar" color="#f59e0b" label="Today" value={signed(t.today_pnl)} tone={t.today_pnl ? tone(t.today_pnl) : ""}
          sub={`${d.recent.filter((r) => String(r.exit_dt).slice(0, 10) === d.as_of.slice(0, 10)).length} sold today`} />
        <Tile icon="coins" color="#0ea5e9" label="Open positions" value={t.open_count} sub={positions.length ? positions.map((p) => p.symbol).join(", ") : "none"} />
        <Tile icon="clock" color={problems.length ? "#ef4444" : "#9ca3af"} label="Engines" tone={problems.length ? "down" : "up"}
          value={<><span className={`pulse ${problems.length ? "bad" : ""}`} />{problems.length ? `${problems.length} down` : `${ok.length} / ${d.accounts.length} up`}</>} sub="checked every 15 min" />
      </section>

      {attention.length > 0 && (
        <div className="attention" role="status">
          <b>Paper vs backtest:</b>
          {attention.map((a) => (
            <a key={a.id} href={`#/paper/${a.id}`} style={{ "--c": ACCOUNT_COLOR[a.id] }}>
              <i />{ACCOUNT_SHORT[a.id]}: {a.differ.map((x) => `${x.sym} ${new Date(x.day).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} (${x.side === "only_paper" ? "paper only" : "backtest only"})`).join(", ")}
            </a>))}
          <small>trades of the last 5 days that differ from the strategy's backtest -- open the account for why</small>
        </div>)}

      <div className="desk-grid">
        <Pane icon="chart" title="Portfolio value" meta={`all accounts · since ${inr(t.start)} start`} className="g-chart">
          {curve && curve.length > 1 ? <Sparkline className="grow" values={curve} baseline={t.start} height={230} color="var(--fg-2)" />
            : <p className="none">The line fills in day by day.</p>}
        </Pane>

        <Pane icon="layers" title="Allocation" meta="share of money" className="g-alloc">
          <div className="donut">
            <svg viewBox="0 0 150 150" role="img" aria-label="Share of money in each account">
              <circle cx="75" cy="75" r={R} className="donut-bg" />
              {slices.map((s) => <circle key={s.id} cx="75" cy="75" r={R} className="donut-seg" stroke={ACCOUNT_COLOR[s.id]}
                strokeDasharray={`${Math.max(0, s.share * C - 3)} ${C}`} strokeDashoffset={-s.start * C} transform="rotate(-90 75 75)" />)}
              <text x="75" y="72" textAnchor="middle" className="donut-v">{slices.length}</text>
              <text x="75" y="90" textAnchor="middle" className="donut-l">accounts</text>
            </svg>
            <div className="legend">{slices.map((s) => {
              const a = d.accounts.find((x) => x.id === s.id);
              return <div key={s.id}><i style={{ background: ACCOUNT_COLOR[s.id] }} /><span className="lg-n">{ACCOUNT_SHORT[s.id]}<small>{inr(a.value)}</small></span><span>{Math.round(s.share * 100)}%</span></div>;
            })}</div>
          </div>
        </Pane>

        <Pane icon="wallet" title="Accounts" meta="click a row to open it" className="g-accts">
          <div className="table-wrap"><table className="blotter">
            <thead><tr><th>Account</th><th className="n">Value</th><th className="n">Since start</th><th className="n">Today</th><th className="n">Open</th><th>Market</th></tr></thead>
            <tbody>{d.accounts.map((a) => {
              if (a.error) return <tr key={a.id}><td>{a.label}</td><td colSpan={5} className="down">{a.error}</td></tr>;
              const pc = pctOf(a.value, a.start);
              return (
                <tr key={`${a.id}-${flash}`} className="flash" onClick={() => { window.location.hash = `#/paper/${a.id}`; }}>
                  <td><a className="acct" href={`#/paper/${a.id}`}><i style={{ background: ACCOUNT_COLOR[a.id] }} /><span>{a.label}<small>{WHAT[a.id]}</small></span></a></td>
                  <td className="n"><b>{inr(a.value)}</b></td>
                  <td className="n"><span className={tone(pc)}>{pc >= 0 ? "+" : ""}{pc.toFixed(1)}%</span>
                    <span className="bar"><span style={{ width: `${Math.min(100, Math.abs(pc) * 3)}%`, background: pc >= 0 ? "var(--gain)" : "var(--loss)" }} /></span></td>
                  <td className={`n ${a.today_pnl ? tone(a.today_pnl) : ""}`}>{a.today_pnl ? signed(a.today_pnl) : "₹0"}</td>
                  <td className="n">{a.open_count}</td>
                  <td><span className={`mk ${a.market_open ? "open" : "closed"}`}><i />{a.market_open ? "Open" : "Closed"}</span></td>
                </tr>);
            })}</tbody>
          </table></div>
        </Pane>

        <Pane icon="clock" title="Engine schedule" meta="next check" className="g-sched">
          <ul className="sched">{schedule.map(({ a, mins, label }) => (
            <li key={a.id}><i className={`led ${statusTone(a.engine)}`} /><span>{ACCOUNT_SHORT[a.id]}<small>{WHAT[a.id]}</small></span>
              <b>{label}<small>{untilText(mins)}</small></b></li>))}
          </ul>
        </Pane>

        <Pane icon="coins" title="Open positions" meta={`${positions.length} live · prices every minute`} className="g-pos">
          {!positions.length ? <p className="none">Nothing open. Each engine buys on its own signal; the schedule shows when each one looks next.</p> : (
            <div className="table-wrap"><table className="blotter">
              <thead><tr><th>Symbol</th><th>Account</th><th className="n">Move</th><th className="n">Profit now</th></tr></thead>
              <tbody>{positions.map((p) => (
                <tr key={`${p.acct.id}-${p.symbol}-${flash}`} className="flash" onClick={() => { window.location.hash = `#/paper/${p.acct.id}`; }}>
                  <td><b>{p.symbol}</b></td>
                  <td><span className="tag" style={{ "--c": ACCOUNT_COLOR[p.acct.id] }}>{ACCOUNT_SHORT[p.acct.id]}</span></td>
                  <td className={`n ${p.move_pct == null ? "" : tone(p.move_pct)}`}>{p.move_pct == null ? "-" : `${p.move_pct >= 0 ? "+" : ""}${p.move_pct.toFixed(2)}%`}</td>
                  <td className={`n ${p.profit_now == null ? "" : tone(p.profit_now)}`}><b>{p.profit_now == null ? "no price" : signed(p.profit_now)}</b></td>
                </tr>))}</tbody>
            </table></div>)}
        </Pane>

        <Pane icon="receipt" title="Latest fills" meta="sold trades, all accounts" className="g-fills">
          {!d.recent.length ? <p className="none">No closed trades yet.</p> : (
            <ul className="fills">{d.recent.slice(0, 8).map((r, i) => (
              <li key={i}><span className="tag" style={{ "--c": ACCOUNT_COLOR[r.account] }}>{ACCOUNT_SHORT[r.account]}</span>
                <span className="f-s">{r.symbol}<small title={whyText(r.exit_reason)}>{when(r.exit_dt)} · {whyText(r.exit_reason)}</small></span>
                <b className={tone(r.net_pnl ?? 0)}>{signed(r.net_pnl ?? 0)}</b></li>))}
            </ul>)}
        </Pane>
      </div>
    </div>
  );
}
