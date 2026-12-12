import Icon from "../ui/Icon.jsx";
import { useEffect, useMemo, useState } from "react";
import Panel from "../ui/Panel.jsx";
import MultiSelect from "../ui/MultiSelect.jsx";
import { BTN_MAIN, CHECK, LINK_BTN, NOTE, ROW, SEG, STACK, chipBtn, segBtn } from "../../lib/ui.js";

const GRID = "grid grid-cols-[repeat(auto-fit,minmax(190px,1fr))] gap-x-[18px] gap-y-4";
/** a label over its input, a small grey hint under it */
const FIELD = "flex min-w-0 flex-col gap-1.5 [&>label]:text-sm [&>label]:font-medium [&>label]:text-fg-2 [&_input:not([type=checkbox])]:w-full [&_input]:min-w-0 [&_select]:w-full [&_select]:min-w-0";
const HINT = "mt-1 max-w-[110ch] text-xs leading-[1.45] text-muted";
const HINT_P = "mt-1 max-w-[110ch] text-sm leading-[1.55] text-muted";
const WARN = "mt-1 block rounded-lg bg-loss-bg px-3 py-2 text-sm leading-[1.45] text-loss";
import { niceDate } from "../../lib/format.js";
import { openDates } from "../../lib/runs.js";

const today = () => new Date().toLocaleDateString("en-CA");   // the browser's own date as YYYY-MM-DD (toISOString gave yesterday before 05:30 IST)
const THIS_YEAR = new Date().getFullYear();
const FIRST_YEAR = 2022;                    // the Year list starts here; each strategy's own data start is labelled (since)
const YEARS = Array.from({ length: THIS_YEAR - FIRST_YEAR + 1 }, (_, i) => THIS_YEAR - i);
// Remembers the last market, strategy and dates used (this browser only; 2026-10-24) so a repeat test needs no re-typing.
const SAVED_KEY = "lastBacktest";
const loadSaved = () => { try { return JSON.parse(localStorage.getItem(SAVED_KEY) || "null"); } catch { return null; } };
const isoDaysAgo = (n) => new Date(Date.now() - n * 86400000).toISOString().slice(0, 10);
const yearRange = (y) => ({ start: `${y}-01-01`, end: y === THIS_YEAR ? today() : `${y}-12-31` });
// Only the chosen market's costs are shown (2026-10-29: all three markets' fee rules used to sit in one long paragraph).
const FEES = {
  commodity: "Brokerage, CTT, stamp duty, exchange charges, GST and half the buy-sell gap on every trade, real MCX prices including the cost of switching to the next contract; whole lots only.",
  crypto: "Delta Exchange India: 0.05% taker fee + 18% GST and slippage on market orders, 0.02% maker fee + GST on limit take-profits, real funding payments; a stop that gaps is filled at the next price, not at the stop.",
  equity: "Upstox Basic: Rs20 per order, STT 0.025% on the sale, exchange, SEBI and stamp charges, GST, plus 0.1% slippage each way.",
};
// Equity holds two kinds of strategy (2026-10-29): intraday on 5-minute data and swing on daily data, so costs follow the strategy.
const STRATEGY_FEES = {
  earnings_drift: "Upstox delivery: brokerage up to Rs20 per order (Basic plan), STT 0.1% on the buy and the sale, stamp duty, exchange and SEBI charges, Rs20 DP charge on each sale, GST, plus the slippage you set.",
};
// The share of the money each strategy gets when several are tested as one account -- the live equity account's rule
// (engine/combined_backtest.py): results gap a multiple of the whole account, drift half (all without momentum), momentum 75%.
const SHARE_TEXT = {
  results_gap: (p, x) => `results gap buys ${x}x the whole account each results morning`,
  earnings_drift: (p) => `earnings drift gets ${p.includes("momentum_12_1") ? "half" : "all"} of it`,
  momentum_12_1: () => "momentum 75%",
};
const MARKET_LABEL = { commodity: "Commodity (MCX futures)", crypto: "Crypto (Delta Exchange India futures)", equity: "Equity (NSE)" };

export default function BacktestForm({ strategies, onSubmit, busy }) {
  const markets = useMemo(() => [...new Set(strategies.map((s) => s.market))], [strategies]);
  const saved = useMemo(loadSaved, []);
  const [market, setMarket] = useState(saved && markets.includes(saved.market) ? saved.market : markets[0] ?? "equity");
  const options = strategies.filter((s) => s.market === market);
  // Several strategies can be ticked (2026-12-10): they run as ONE account, each with its live share of the money. `name` is the first
  // ticked (catalog order), which drives the strategy-specific boxes exactly as a single run.
  const [picked, setPicked] = useState(() => { const w = saved?.strategies ?? (saved?.strategy ? [saved.strategy] : []); const ok = w.filter((n) => options.some((s) => s.name === n)); return ok.length ? ok : options[0] ? [options[0].name] : []; });
  const name = options.find((s) => picked.includes(s.name))?.name ?? options[0]?.name ?? "";
  const many = picked.length > 1;
  const pick = (n) => setPicked((w) => (w.includes(n) ? (w.length > 1 ? w.filter((x) => x !== n) : w) : options.map((s) => s.name).filter((x) => x === n || w.includes(x))));
  const strategy = options.find((s) => s.name === name) ?? options[0];
  useEffect(() => { if (strategy) setF((x) => ({ ...x, risk_pct: strategy.default_risk_pct ?? 2, exposure: strategy.exposure ?? 1, capital: strategy.default_capital ?? x.capital })); }, [strategy?.market, strategy?.name]);
  useEffect(() => {                                   // pre-tick the strategy's own list (what its paper trading uses) when it is narrower than the market
    const own = strategy?.default_symbols ?? [];
    const narrower = own.length > 0 && own.length < (strategy?.symbols?.length ?? 0);
    setAll(!narrower); setChosen(narrower ? own : []);
  }, [strategy?.market, strategy?.name]);   // start from the risk the strategy was tested with
  const safeRisk = Math.max(3, strategy?.default_risk_pct ?? 0);
  const monthly = !!strategy?.monthly_rank;          // commodity/trend_carry: ranks the chosen contracts together each month; exposure is editable
  const crypto = !!strategy?.crypto;
  const gap = strategy?.name === "results_gap";      // equity intraday: its own 414-stock list, size 1-5x
  const scalp = !!strategy?.scalp;                   // a crypto scalper (dip_reversal): coins chosen, no leverage box (risk-based sizing, leverage barely matters)
  const auto = !!strategy?.auto_universe;            // equity swing (earnings_drift, momentum_12_1): picks its own stocks from the most-traded NSE stocks
  const since = strategy?.data?.from ?? (monthly ? "2023-01-01" : "2022-01-01");   // where this strategy's own data starts
  const [all, setAll] = useState(true);
  const [chosen, setChosen] = useState([]);
  const [f, setF] = useState({ ...(openDates(saved, today()) ?? yearRange(THIS_YEAR)), capital: 100000, slippage_bp: 5, risk_pct: 2, max_positions: 3, leverage: 1, label: "", exposure: 1.5, tax: "business", other_income: 0, swing: "capital_gains" });
  const [year, setYear] = useState(saved?.year ?? String(THIS_YEAR));       // "custom" once the dates are edited by hand

  useEffect(() => { const o = strategies.filter((s) => s.market === market); setPicked((w) => { const ok = w.filter((n) => o.some((s) => s.name === n)); return ok.length ? ok : o[0] ? [o[0].name] : []; });
    setF((x) => ({ ...x, slippage_bp: market === "currency" ? 0 : 5, tax: market === "crypto" ? "business" : "law" }));   // currency: costs include the real spread; futures margin is ~2-3%
  }, [market, strategies]);

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const pickYear = (v) => { setYear(v); if (v !== "custom") setF({ ...f, ...yearRange(Number(v)) }); };
  const setDate = (k) => (e) => { setYear("custom"); setF({ ...f, [k]: e.target.value }); };
  const toggle = (s) => setChosen(chosen.includes(s) ? chosen.filter((x) => x !== s) : [...chosen, s]);

  const quick = (start, end, label) => { setYear(label); setF({ ...f, start, end }); };
  const submit = (e) => {
    e.preventDefault();
    try { localStorage.setItem(SAVED_KEY, JSON.stringify({ market, strategy: name, strategies: picked, start: f.start, end: f.end, year })); } catch { /* private window */ }
    onSubmit({
      market, strategy: name, ...(many ? { strategies: picked } : {}), symbols: all ? strategy.symbols : chosen,
      start: f.start, end: f.end, capital: +f.capital, slippage_bp: market === "currency" ? 0 : +f.slippage_bp, risk_pct: +f.risk_pct, max_positions: +f.max_positions,
      exposure: +f.exposure, tax: f.tax, other_income: +f.other_income || 0, swing: f.swing,
      label: f.label,   // exits, trailing stops and adding to winners are the strategy's own (the extra overrides were removed from the form)
    });
  };

  return (
    <form onSubmit={submit} className={STACK}>
      <Panel step={1} title="What to test">
        <div className={GRID}>
          <div className={FIELD}><label htmlFor="market">Market</label>
            <select id="market" value={market} onChange={(e) => setMarket(e.target.value)}>
              {markets.map((m) => <option key={m} value={m}>{MARKET_LABEL[m] ?? m}</option>)}
            </select></div>
          <div className={FIELD}><label htmlFor="strategy">{options.length > 1 ? "Strategies (one or more)" : "Strategy"}</label>
            <MultiSelect id="strategy" value={picked} onToggle={pick} options={options.map((s) => ({ value: s.name, label: s.name, disabled: !s.supported }))} />
            {many ? <span className={HINT}>Tested as ONE account, like your live equity account: {picked.map((n) => SHARE_TEXT[n](picked, f.exposure)).join("; ")}.
              Each strategy's profit is added to the account (they do not compete for cash on a busy day).</span>
              : strategy?.data && <span className={HINT}>Data: {strategy.data.text}{strategy.data.from && `, ${niceDate(strategy.data.from)} to ${niceDate(strategy.data.to)}`}{strategy.data.last_trade && strategy.data.last_trade !== strategy.data.to && ` (last results-day gap-up ${niceDate(strategy.data.last_trade)})`}.</span>}
          </div>
        </div>
        <div className={`${GRID} mt-4 grid-cols-[repeat(auto-fit,minmax(170px,1fr))]`}>
          <div className={FIELD}><label htmlFor="year">Year</label>
            <select id="year" value={/^\d{4}$/.test(year) ? year : "custom"} onChange={(e) => pickYear(e.target.value)}>
              {YEARS.map((y) => <option key={y} value={y}>{y}{y === Number(since.slice(0, 4)) ? ` (data from ${niceDate(since)})` : y === THIS_YEAR ? " (so far)" : ""}</option>)}
              <option value="custom">Custom dates</option>
            </select>
            </div>
          <div className={FIELD}><label htmlFor="start">From</label><input id="start" type="date" value={f.start} onChange={setDate("start")} required /><span className={`${HINT} font-medium text-fg-2`}>{niceDate(f.start)}</span></div>
          <div className={FIELD}><label htmlFor="end">To</label><input id="end" type="date" value={f.end} onChange={setDate("end")} required /><span className={`${HINT} font-medium text-fg-2`}>{niceDate(f.end)}</span></div>
          <div className={FIELD}><label htmlFor="label">Name this run (optional)</label><input id="label" type="text" maxLength={60} placeholder="e.g. 5x, last 12 months" value={f.label} onChange={set("label")} /></div>
          <div className={`${FIELD} col-span-full`}><span className={HINT}>Quick dates</span><div className={`${SEG} self-start`}>
            <button type="button" className={segBtn(year === String(THIS_YEAR))} onClick={() => pickYear(String(THIS_YEAR))}>This year</button>
            <button type="button" className={segBtn(year === "12m")} onClick={() => quick(isoDaysAgo(365), today(), "12m")}>Last 12 months</button>
            <button type="button" className={segBtn(year === "since")} onClick={() => quick(since, today(), "since")}>Since {since.slice(0, 4)} (all)</button>
          </div></div>
        </div>
        {strategy && !many && (
          <details className="mt-3.5 rounded-lg border border-line bg-panel-2 px-3.5 py-2.5 [&_p]:mt-2 [&_p]:mb-0">
            <summary className="cursor-pointer text-sm font-semibold text-fg-2">How {strategy.name} works</summary>
            {!monthly && !gap && !auto && !crypto && <p className={HINT_P}>{strategy.summary}</p>}
        {monthly && (
          <p className={HINT_P}>Every 2 weeks (10 trading days) it ranks the chosen MCX commodities against each other on 12-month trend and carry (next contract cheaper), and holds the best 3 (with fewer than 6 chosen, the best half); a holding that stays in the top 3 is kept. Pick at least 2. History starts December 2021; the first trade is in January 2023 (it needs about a year of trend).</p>
        )}
        {gap && (
          <p className={HINT_P}>Intraday, buys only: the morning after a company's quarterly results, it buys at 09:30 if the stock opened 7% or more above the
            market and is still above its 09:15 opening price, and sells everything at 15:20. It skips stocks that were frozen at 09:30 or had under Rs50 lakh
            traded then. Stocks: every NSE stock with at least Rs10 crore traded a day over the previous 20 days at the time (no hindsight list). Real Upstox intraday costs + 0.1% slippage
            each way are always charged.</p>
        )}
        {auto && !gap && (
          <p className={HINT_P}>This strategy chooses its own stocks from the most-traded NSE stocks of each day (about 4,250 checked, no fixed list).
            {strategy.name === "earnings_drift"
              ? " Swing, daily data: from the day's 200 most-traded, it buys a stock at the open two days after quarterly results that beat the market by more than 4% on double volume, up to 5 at a time (a fifth of the money each, since 12 Dec 2026), and sells at the open after 40 trading days, with no stop. It buys only while half of those 200 stocks are above their 50-day average. Its paper trading shares the Rs1 lakh equity account with results_gap."
              : " On the first trading day of each month it holds the 20 with the best 12-month return (skipping the latest month) among the 300 most-traded, a twentieth of the money each, kept while they stay in the top 20; no stop. Risk per trade does not apply."}
            {" "}Daily data starts January 2022, so the first signals are in late 2022.</p>
        )}
        {crypto && (
          <p className={HINT_P}>5-minute dip-reversal on up to 11 coins' perpetual futures: buys a sharp one-sided dip (Bollinger-band squeeze or a slip under the lower band), exits at a 15% target, a 7% stop, or the price closing back above the middle band. 6% risk per trade -- worst fall seen was -75% on a continuously-compounding account (8% made only ~3-4% more for -88%); up to 5 positions open together. Real taker/maker fees + GST, slippage and funding included.</p>
        )}
          </details>
        )}
        {strategy && !auto && (
          <div className={FIELD}>
            <label className={`${CHECK} font-medium text-fg-2`} htmlFor="all"><input id="all" type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> All {strategy.symbols.length} symbols</label>
            {(strategy.default_symbols?.length ?? 0) > 0 && strategy.default_symbols.length < strategy.symbols.length && (
              <span className={HINT}>Its own list is ticked: the {strategy.default_symbols.length} symbols its paper trading uses
                {" "}(<button type="button" className={LINK_BTN} onClick={() => { setAll(false); setChosen(strategy.default_symbols); }}>tick only those again</button>). Tick more to test it on other stocks.</span>
            )}
            {!all && (
              <div className="flex max-h-[150px] flex-wrap gap-x-3.5 gap-y-1.5 overflow-y-auto py-1.5 [&_label]:flex [&_label]:items-center [&_label]:gap-1.5 [&_label]:text-sm [&_label]:text-fg">
                {strategy.symbols.map((s) => <label key={s}><input type="checkbox" checked={chosen.includes(s)} onChange={() => toggle(s)} /> {s}</label>)}
              </div>
            )}
          </div>
        )}
      </Panel>

      <Panel step={2} title="Money, fees and slippage">
        <div className={`${ROW} mb-3.5`}>
          <button type="button" className={chipBtn(false)} onClick={() => { setF((x) => ({ ...x, capital: strategy?.default_capital ?? x.capital, exposure: strategy?.exposure ?? x.exposure,
            risk_pct: strategy?.default_risk_pct ?? x.risk_pct })); const own = strategy?.default_symbols ?? []; setAll(!(own.length && own.length < (strategy?.symbols?.length ?? 0))); setChosen(own); }}>
            Same as my paper account</button>
          <span className={HINT_P}>Fills in the money, size and coins the live paper account uses.</span>
        </div>
        <div className={GRID}>
          <div className={FIELD}><label htmlFor="capital">Starting money (INR)</label><input id="capital" type="number" min="10000" max="1000000000" step="1" value={f.capital} onChange={set("capital")} /></div>
          {market === "equity" && (!gap || many) && (
            <div className={FIELD}><label htmlFor="slip">Slippage per side (basis points)</label><input id="slip" type="number" min="0" max="100" step="0.5" value={f.slippage_bp} onChange={set("slippage_bp")} />
              <span className={HINT}>5 bp = 0.05%, charged when buying and again when selling.</span></div>
          )}
          {crypto ? (<>
            <div className={FIELD}><label htmlFor="crisk">Risk per trade (% of account)</label>
              <input id="crisk" type="number" min="0.1" max="20" step="0.1" value={f.risk_pct} onChange={set("risk_pct")} />
              <span className={HINT}>Default 6%. Tested 2022-26: worst fall -75% (8%: -88%, 4%: -58%). Higher risk makes more on average but falls further in a bad stretch;
                position size scales directly with this, leverage below is just a safety ceiling.</span>
            </div>
            {!scalp && <div className={FIELD}><label htmlFor="exposure">Leverage (x the account)</label>
              <input id="exposure" type="number" min={strategy.exposure_min ?? 1} max={strategy.exposure_max ?? 3.8} step="0.1" value={f.exposure} onChange={set("exposure")} />
              <span className={HINT}>Leverage multiple (capped at 3.8x max per trade to protect against gap liquidation; tested at 3.8x).</span>
            </div>}
          </>) : gap ? (
            <div className={FIELD}><label htmlFor="exposure">Size (x the account)</label>
              <input id="exposure" type="number" min={strategy.exposure_min} max={strategy.exposure_max} step="0.5" value={f.exposure} onChange={set("exposure")} />
              <span className={HINT}>How much stock each morning buys, as a multiple of your money (Upstox intraday allows up to 5x), split across that
                morning's buys, never more than Upstox allows on that stock. The paper account uses {strategy.exposure}x. Whole equity account (results gap + drift + momentum), Rs1L Jan 2022-Dec 2026 after tax, with the 1% size cap (re-test 12 Dec 2026): 1x Rs3.8L (worst fall -13%), 2x Rs8.0L (-18%), 3x Rs13.8L (-26%), 4x Rs17.5L (-31%), 5x Rs17.9L (-32%) -- past 4x Upstox limits and the size cap add little.</span>
              {+f.exposure >= 4 && <span className={WARN} role="alert">At {f.exposure}x a bad results day hurts a lot: at 5x the worst single day was -28% and the worst fall -34%.</span>}</div>
          ) : monthly ? (
            <div className={FIELD}><label htmlFor="exposure">Exposure (x the account)</label>
              <input id="exposure" type="number" min={strategy.exposure_min} max={strategy.exposure_max} step="0.25" value={f.exposure} onChange={set("exposure")} />
              <span className={HINT}>Total value of contracts held, as a multiple of your money: {strategy.exposure_min}x to {strategy.exposure_max}x (the most Upstox margin allows;
                each contract is also held to its own margin, at most 80% of the account in all). The paper account uses {strategy.exposure}x.</span>
              {+f.exposure > 2 && (
                <span className={WARN} role="alert">
                  High exposure: profits and losses grow together. In June 2026 all three holdings fell ~15%: at 3x the worst fall was −44%, and at full Upstox
                  leverage (~8x) that one month lost about 85% of the account.
                </span>
              )}</div>
          ) : auto ? null : (<>
          <div className={FIELD}><label htmlFor="risk">Risk per trade (% of account)</label><input id="risk" type="number" min="0.1" max="10" step="0.1" value={f.risk_pct} onChange={set("risk_pct")} />
            {+f.risk_pct > safeRisk && (
              <span className={WARN} role="alert">
                High risk: one losing trade can cost about {(+f.risk_pct).toFixed(1)}% of the account, and positions get {(+f.risk_pct / (strategy?.default_risk_pct ?? 2)).toFixed(1)}x bigger than the tested {strategy?.default_risk_pct ?? 2}%.
                Profits AND losses grow together: at 10% the currency strategy made +64% in 2026 but lost 87% in 2013-22. Check other years before trusting it.
              </span>
            )}</div>
          {!auto && <div className={FIELD}><label htmlFor="maxpos">Most holdings at once</label><input id="maxpos" type="number" min="1" max="10" value={f.max_positions} onChange={set("max_positions")} /></div>}
          </>)}
        </div>
        <p className="rounded-lg border border-line bg-panel-2 px-3.5 py-3 text-sm leading-[1.6] text-fg-2 [&_b]:text-fg"><b>Real costs on every trade</b> (they cannot be switched off): {many ? "each strategy's own Upstox costs (intraday for results gap, delivery for the swing ones) plus the slippage set above." : STRATEGY_FEES[strategy?.name] ?? FEES[market] ?? "the strategy's own cost model."}
          {!many && strategy?.slippage && <><br />Slippage per buy or sell (each coin's real Delta India buy-sell gap, in % of the price): {Object.entries(strategy.slippage).map(([c, bp]) => `${c} ${(bp / 100).toFixed(4).replace(/0+$/, "")}%`).join(" · ")}</>}</p>
      </Panel>

      <Panel step={3} title="Income tax (Indian law)">
        <div className={GRID}>
          <div className={FIELD}><label htmlFor="tax">Tax rule</label>
            <select id="tax" value={f.tax} onChange={set("tax")}>
              {crypto ? (<>
                <option value="business">Business income, speculative (base case)</option>
                <option value="strict">Strict crypto rule: 30% of every winning trade (worst case)</option>
                <option value="nonspec">Business income, non-speculative (best case)</option>
                <option value="none">No income tax (before tax)</option>
              </>) : (<>
                <option value="law">As per law</option>
                <option value="none">No income tax (before tax)</option>
              </>)}
            </select>
            <span className={HINT}>{crypto
              ? "The law on crypto futures is not settled. Base case: taxed at your slab rate on the year's net profit, fees and funding deducted, a loss carried 4 years. Strict: 30% + cess on each winning trade, nothing deducted, losses ignored."
              : "Intraday (results gap): your slab rate on the year's net profit, all costs incl. STT deducted, a loss only against later intraday profit for 4 years. Swing: 20% short-term (15% before 23 Jul 2024), 12.5% above Rs1.25L long-term, STT not deducted, a loss carried 8 years."}</span></div>
          {f.tax !== "none" && <div className={FIELD}><label htmlFor="other">Your other yearly income (INR)</label>
            <input id="other" type="number" min="0" max="1000000000" step="1000" value={f.other_income} onChange={set("other_income")} />
            <span className={HINT}>Salary or other taxable income after its own deductions. It decides your slab; only the trading part of the tax is taken from the account.</span></div>}
          {f.tax === "law" && !crypto && picked.some((n) => n !== "results_gap") && <div className={FIELD}><label htmlFor="swing">Swing trades taxed as</label>
            <select id="swing" value={f.swing} onChange={set("swing")}>
              <option value="capital_gains">Capital gains (usual)</option>
              <option value="business">Business income (CBDT circular 2016 choice)</option>
            </select>
            <span className={HINT}>Business: slab rate, STT deductible, a loss can also cut other gains. Once chosen in a real return it must stay the same in later years.</span></div>}
        </div>
        <p className={HINT_P}>New tax regime, resident individual: slabs, 4% cess, surcharge, the Rs60k rebate (income up to Rs12L; not on swing gains from FY 2025-26), advance tax on 15 Jun / Sep / Dec / Mar with 1% a month interest when short. Tax rules as researched in Dec 2026. Confirm with a CA before filing.</p>
      </Panel>

      <div className="sticky bottom-[33px] z-[3] flex flex-wrap items-center gap-3.5 border-t border-line bg-page py-3 shadow-[0_-10px_18px_-12px_rgba(11,18,32,.18)] max-md:bottom-[62px]"><button className={`${BTN_MAIN} inline-flex min-h-[40px] items-center gap-2 rounded-xl px-[22px] py-2 text-sm`} type="submit" disabled={busy || !strategy?.supported}><Icon name="play" size={16} /> {busy ? "Running..." : "Run backtest"}</button><span className={NOTE}>Takes a few seconds to a minute; the result replays day by day.</span></div>
    </form>
  );
}
