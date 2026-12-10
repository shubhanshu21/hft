import { useEffect, useState } from "react";
import Icon from "../ui/Icon.jsx";
import Ticker from "./Ticker.jsx";
import { useOverview } from "../../hooks/useOverview.js";

const istNow = () => new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });

/** Navy top bar (2026-12-10 theme): brand, the price tape, search (Ctrl K), open/closed lights for the markets and a live IST clock. */
export default function TopBar({ onSearch }) {
  const { data } = useOverview();
  const [clock, setClock] = useState(istNow);
  useEffect(() => { const id = setInterval(() => setClock(istNow()), 1000); return () => clearInterval(id); }, []);
  const mkt = (id) => data?.accounts?.find((a) => a.id === id);
  const lights = [["NSE", mkt("RESULTS_GAP")], ["Crypto", mkt("CRYPTO_DIP_REVERSAL")]];
  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-4 bg-linear-to-r from-navy-900 to-navy-800 px-6 text-slate-300 max-md:h-14 max-md:gap-3 max-md:px-3">
      <a href="#/today" className="flex shrink-0 items-center gap-2.5 text-lg font-bold tracking-tight text-white no-underline">
        <span className="grid size-9 place-items-center rounded-lg bg-white/10"><span className="relative inline-block h-[22px] w-[26px] [&>i]:absolute [&>i]:size-[11px] [&>i]:rounded-[3px]" aria-hidden="true"><i className="bottom-0 left-0 bg-accent" /><i className="bottom-0 left-[13px] bg-[#059669]" /><i className="top-0 left-[6.5px] bg-[#d97706]" /></span></span>
        <span className="max-sm:hidden">HFT Lab</span>
      </a>
      <span className="h-6 w-px shrink-0 bg-white/20 max-lg:hidden" aria-hidden="true" />
      <span className="shrink-0 text-base font-semibold text-indigo-200 max-lg:hidden">Paper desk</span>
      <Ticker />
      <button type="button" onClick={onSearch} aria-label="Search (Ctrl K)"
        className="flex h-10 w-80 min-h-0 shrink-0 items-center justify-start gap-2.5 whitespace-nowrap rounded-xl border border-white/15 bg-white/5 px-3.5 text-sm font-normal text-slate-400 hover:border-white/25 hover:bg-white/10 hover:text-white max-xl:w-60 max-md:w-10 max-md:justify-center max-md:px-0">
        <Icon name="search" size={17} /><span className="truncate max-md:hidden">Find an account, run or page…</span>
        <kbd className="ml-auto shrink-0 rounded-md border-0 font-sans bg-white/90 px-1.5 py-0.5 text-xs font-bold text-slate-900 opacity-100 max-md:hidden">Ctrl K</kbd>
      </button>
      <div className="flex shrink-0 items-center gap-4 text-xs font-bold whitespace-nowrap">
        {lights.map(([name, a]) => (
          <span key={name} title={a?.market_text} className="inline-flex items-center gap-1.5 max-md:hidden">
            <i className={`size-2 rounded-full ${a?.market_open ? "bg-emerald-400 ring-3 ring-emerald-400/25" : "bg-slate-500"}`} />{name}</span>))}
        <span className="text-sm text-white tabular-nums">{clock} <small className="text-slate-400">IST</small></span>
      </div>
    </header>
  );
}
