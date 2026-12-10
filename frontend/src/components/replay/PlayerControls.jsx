import { BTN_MAIN, CARD, CHECK } from "../../lib/ui.js";

/** Play / step / speed / day slider for a replay. `sticky` keeps it under the page tabs while scrolling (2026-12-10: below the 129px header). */
export default function PlayerControls({ player, idp = "", summary = null, sticky = false }) {
  const { playing, atEnd, toggle, seek, cur, speed, setSpeed, count, nextTrade, stopOnTrade, setStopOnTrade } = player;
  return (
    <div className={`${CARD} flex flex-wrap items-center gap-2.5 [:fullscreen_&]:mt-1.5 [:fullscreen_&]:mb-2.5 [:fullscreen_&]:shadow-none ${sticky ? "sticky top-[137px] z-[4] shadow-[0_4px_18px_rgba(15,23,42,.08)] max-md:static" : ""}`}>
      <button className={`${BTN_MAIN} min-w-[140px]`} type="button" onClick={toggle}>{playing ? "Pause" : atEnd ? "Play from start" : "Play"}</button>
      <button type="button" onClick={() => seek(cur - 1)}>&lsaquo; Day</button>
      <button type="button" onClick={() => seek(cur + 1)}>Day &rsaquo;</button>
      <button type="button" onClick={nextTrade}>Next trade &raquo;</button>
      <label htmlFor={`${idp}speed`} className="text-sm text-muted">Speed</label>
      <select id={`${idp}speed`} value={speed} onChange={(e) => setSpeed(+e.target.value)}>
        <option value={1000}>Very slow (1 day per second)</option><option value={450}>Slow</option><option value={180}>Normal</option><option value={60}>Fast</option><option value={15}>Very fast</option>
      </select>
      <label className={CHECK} htmlFor={`${idp}stop`}><input id={`${idp}stop`} type="checkbox" checked={stopOnTrade} onChange={(e) => setStopOnTrade(e.target.checked)} /> Pause at each trade</label>
      <input className="min-w-0 flex-[1_1_220px] accent-accent" type="range" min={0} max={count - 1} value={cur} aria-label="Day" onChange={(e) => seek(+e.target.value)} />
      {summary && <div className="flex basis-full flex-wrap gap-x-[22px] gap-y-1.5 border-t border-line pt-2 text-sm text-muted [&_b]:font-semibold [&_b]:tabular-nums [&_b:not(.up):not(.down)]:text-fg">{summary}</div>}
    </div>
  );
}
