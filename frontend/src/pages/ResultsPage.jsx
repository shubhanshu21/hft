import Loader from "../components/ui/Loader.jsx";
import { Suspense, lazy, useEffect, useMemo, useState } from "react";
const CompareChart = lazy(() => import("../components/charts/CompareChart.jsx"));
import ReplayView from "../components/replay/ReplayView.jsx";
import Pane from "../components/ui/Pane.jsx";
import Icon from "../components/ui/Icon.jsx";
import { clearRuns, deleteRun, getRun, getSample, listRuns, listSamples, renameRun } from "../api/client.js";
import { go } from "../hooks/useHashRoute.js";
import { compareRows, defaultRunKey, groupRuns, runNote } from "../lib/runs.js";
import { filterItems } from "../lib/palette.js";
import PageHead from "../components/ui/PageHead.jsx";
import { BTN_DANGER, BTN_MAIN, CARD, ERROR, LINK_BTN, NONE, NOTE, NOTE_SM, RUN_TITLE, STACK, TABLE, TABLE_WRAP, runItem } from "../lib/ui.js";

const title = (r) => r.label || `${r.strategy} on ${r.market}`;
const dates = (r) => `${r.params?.start ?? ""} → ${r.params?.end ?? ""}`;

/** Research (2026-10-29 layout redesign): saved backtests listed on the left (searchable, grouped: live strategies first), the chosen
 *  result replayed on the right with its actions in the header. */
export default function ResultsPage({ runId }) {
  const [samples, setSamples] = useState([]);
  const [saved, setSaved] = useState([]);
  const [loaded, setLoaded] = useState(null);       // { title, blurb, params, result }
  const [error, setError] = useState("");
  const [confirm, setConfirm] = useState(null);      // "one" | "all": the button asks once more before deleting (no browser dialogs)
  const [naming, setNaming] = useState(null);        // text while renaming
  const [q, setQ] = useState("");
  const [vs, setVs] = useState("");                  // id of a second saved run to compare with
  const [vsResult, setVsResult] = useState(null);     // its full result, for the curves chart
  useEffect(() => { setVsResult(null); if (vs) getRun(vs).then((r) => setVsResult(r.result ?? null)).catch(() => {}); }, [vs]);

  const refresh = () => listRuns().then((r) => setSaved(r.filter((x) => x.status === "done"))).catch(() => {});
  useEffect(() => { listSamples().then(setSamples).catch(() => {}); refresh(); }, [runId]);

  const key = defaultRunKey(runId, saved, samples);          // newest run of a live strategy, not an old example
  const current = saved.find((r) => r.id === key);
  const groups = useMemo(() => {
    const words = q.trim();
    if (!words) return groupRuns(saved, samples);
    const keep = new Set(filterItems(saved.map((r) => ({ id: r.id, label: title(r), hint: `${r.strategy} ${r.market} ${dates(r)}`, group: "" })), words, 500).map((x) => x.id));
    return groupRuns(saved.filter((r) => keep.has(r.id)), []);
  }, [saved, samples, q]);

  useEffect(() => {
    if (!key) return;
    setError(""); setLoaded(null); setNaming(null);
    if (key.startsWith("sample:")) {
      const s = samples.find((x) => `sample:${x.file}` === key);
      getSample(key.slice(7)).then((result) => setLoaded({ title: s?.title, blurb: s?.blurb, result })).catch(() => setError("Could not load this result"));
    } else {
      getRun(key).then((r) => (r.result
        ? setLoaded({ title: title(r), blurb: `${r.strategy} on ${r.market}, ${r.params.start} to ${r.params.end}`, params: { ...r.params, market: r.market, strategy: r.strategy }, result: r.result })
        : setError(r.error ?? "This run has no result"))).catch((e) => setError(e.message));
    }
  }, [key, samples.length]);

  const remove = async (what) => {
    setError(""); setConfirm(null);
    try { if (what === "all") await clearRuns(); else await deleteRun(key); await refresh(); go("results"); } catch (e) { setError(e.message); }
  };
  const saveName = async () => {
    try { await renameRun(key, naming); await refresh(); setLoaded((l) => l && { ...l, title: naming || l.blurb }); setNaming(null); } catch (e) { setError(e.message); }
  };

  const list = (
    <Pane icon="inbox" title="Saved results" meta={`${saved.length}`} className="max-h-full w-full" bodyClass="overflow-y-auto px-2.5 pt-2.5 pb-3 max-[1100px]:max-h-[300px]" actions={<a href="#/new" className="inline-flex items-center gap-1.5 rounded-lg bg-accent-bg px-3.5 py-2 text-sm font-semibold whitespace-nowrap text-accent no-underline hover:bg-[color-mix(in_srgb,var(--accent-bg)_70%,var(--accent)_12%)]"><Icon name="play" size={13} /> New</a>}>
      <div className="mb-2 flex items-center gap-2 rounded-[9px] border border-line px-2.5 text-muted"><Icon name="search" size={15} /><input className="min-h-[34px] min-w-0 flex-1 border-0 bg-transparent px-0 py-2 shadow-none focus-visible:shadow-none" type="text" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by strategy, market, date" aria-label="Filter saved results" /></div>
      {groups.map((g) => (
        <div key={g.label}>
          <div className="px-1.5 pt-2.5 pb-1 text-xs font-bold text-muted">{g.label}</div>
          {g.items.map((it) => {
            const r = it.run, ret = r?.metrics?.return_pct;
            return (
              <a key={it.key} href={`#/results/${it.key}`} className={runItem(it.key === key)}>
                <span className={RUN_TITLE}>{r ? title(r) : `Example: ${it.sample.title}`}<small>{r ? `${r.market} · ${dates(r)}` : "shipped example"}</small>{r && (() => { const n = runNote(r); return <small>{n.text}{n.old && <span className="ml-1.5 rounded bg-[#fef3c7] px-1 text-[#92400e]" title={`${n.why} -- run it again for today's rules`}>old rules: {n.why}</span>}</small>; })()}</span>
                {ret != null && <b className={ret >= 0 ? "up" : "down"}>{ret >= 0 ? "+" : ""}{Math.round(ret)}%</b>}
              </a>);
          })}
        </div>
      ))}
      {!groups.length && <p className={`m-0 ${NONE}`}>{q ? `Nothing matches "${q}".` : "No results yet. Run a backtest to see one here."}</p>}
      {saved.length > 0 && (confirm === "all"
        ? <div className="mt-2.5 flex flex-wrap items-center gap-1.5"><span className={NOTE_SM}>Delete all {saved.length} saved results? This cannot be undone.</span><button type="button" className={BTN_DANGER} onClick={() => remove("all")}>Yes, clear all</button><button type="button" onClick={() => setConfirm(null)}>Cancel</button></div>
        : <button type="button" className={`${LINK_BTN} mx-1.5 mt-3 text-xs text-loss hover:text-loss`} onClick={() => setConfirm("all")}>Clear all saved results…</button>)}
    </Pane>
  );

  return (
    <div className="grid grid-cols-[300px_minmax(0,1fr)] items-start gap-4 max-[1100px]:grid-cols-1">
      <div className="sticky top-[140px] flex max-h-[calc(100vh-190px)] max-[1100px]:static max-[1100px]:max-h-none">{list}</div>
      <div className="min-w-0">
        <PageHead title={loaded?.title ?? "Research"} sub={current && `${current.strategy} · ${current.market} · ${dates(current)}`}>
          {current && <>
            {naming == null
              ? <button type="button" onClick={() => setNaming(current.label ?? "")}>Rename</button>
              : <><input className="w-[200px] min-w-0" type="text" maxLength={60} value={naming} onChange={(e) => setNaming(e.target.value)} placeholder="e.g. 3x, last 12 months" aria-label="Name" /><button type="button" className={BTN_MAIN} onClick={saveName}>Save name</button><button type="button" onClick={() => setNaming(null)}>Cancel</button></>}
            <select className="max-w-[220px]" value={vs} onChange={(e) => setVs(e.target.value)} aria-label="Compare with another saved run">
              <option value="">Compare with...</option>
              {saved.filter((r) => r.id !== key).map((r) => <option key={r.id} value={r.id}>{title(r)} ({dates(r)})</option>)}
            </select>
            {confirm === "one"
              ? <><span className={NOTE}>Delete this result?</span><button type="button" className={BTN_DANGER} onClick={() => remove("one")}>Yes, delete</button><button type="button" onClick={() => setConfirm(null)}>Cancel</button></>
              : <button type="button" onClick={() => setConfirm("one")}>Delete</button>}
          </>}
        </PageHead>
        {current && vs && saved.find((r) => r.id === vs) && (() => { const o = saved.find((r) => r.id === vs); return (
          <div className={`${CARD} mb-4`}>
            <div className="mb-2 flex items-center justify-between gap-2"><b className="text-sm">Side by side</b><button type="button" onClick={() => setVs("")}>Close</button></div>
            <div className={TABLE_WRAP}><table className={TABLE}>
              <thead><tr><th /><th className="n">{title(current)}</th><th className="n">{title(o)}</th></tr></thead>
              <tbody>{compareRows(current, o).map(([k, a, b]) => <tr key={k}><td>{k}</td><td className="n">{a}</td><td className="n">{b}</td></tr>)}</tbody>
            </table></div>
            {loaded?.result && vsResult && <div className="mt-3"><p className="m-0 mb-1.5 text-xs text-muted">Account value, % change from each run's own start money (solid: this run, dashed: the other)</p>
              <Suspense fallback={null}><CompareChart a={loaded.result} b={vsResult} labels={[title(current), title(o)]} /></Suspense></div>}
          </div>); })()}
        {error && <div className={`${CARD} ${ERROR}`} role="alert">{error}</div>}
        {!loaded && !error && (key ? <Loader text="Loading the result…" /> : <div className={`${CARD} text-sm text-muted`}>No results yet. Run a backtest to see one here.</div>)}
        {loaded && <div className={STACK}><ReplayView key={key} result={loaded.result} title={loaded.title} blurb={loaded.blurb} params={loaded.params} fileName={`trades_${key.replace("sample:", "")}.csv`} /></div>}
      </div>
    </div>
  );
}
