import { useEffect, useMemo, useRef, useState } from "react";
import Icon from "../ui/Icon.jsx";
import { listRuns } from "../../api/client.js";
import { useOverview } from "../../hooks/useOverview.js";
import { filterItems, paletteItems } from "../../lib/palette.js";

/** Ctrl+K (or "/") opens a search over every page, paper account and saved backtest; arrows + Enter jump there, Esc closes.
 *  Enter filters by what is in the box right now: on a busy device the list could still show the previous keystroke (2026-11-18). */
export default function CommandPalette({ open, setOpen }) {
  const { data } = useOverview();
  const [runs, setRuns] = useState([]);
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const input = useRef(null);
  useEffect(() => {
    const key = (e) => {
      if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !/input|textarea|select/i.test(e.target.tagName))) { e.preventDefault(); setOpen(true); }
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [setOpen]);
  useEffect(() => { if (open) { setQ(""); setSel(0); listRuns().then((r) => setRuns(r.filter((x) => x.status === "done"))).catch(() => {}); setTimeout(() => input.current?.focus(), 0); } }, [open]);
  const items = useMemo(() => filterItems(paletteItems(data?.accounts ?? [], runs), q), [data, runs, q]);
  if (!open) return null;
  const go = (it) => { if (it) { window.location.hash = it.href; setOpen(false); } };
  return (
    <div className="fixed inset-0 z-50 flex justify-center bg-slate-900/40 px-4 pt-[12vh] backdrop-blur-[2px]" onClick={() => setOpen(false)}>
      <div className="pal h-fit w-full max-w-[560px] overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-2xl" role="dialog" aria-label="Search" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2.5 border-b border-gray-100 px-4 text-muted"><Icon name="search" size={18} />
          <input className="min-h-[52px] min-w-0 flex-1 border-0 bg-transparent px-0 text-base text-fg shadow-none focus-visible:shadow-none" ref={input} autoFocus value={q} placeholder="Jump to a page, account or saved backtest…" aria-label="Search"
            onChange={(e) => { setQ(e.target.value); setSel(0); }}
            onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, items.length - 1)); }
              if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); } if (e.key === "Enter") go((e.target.value === q ? items : filterItems(paletteItems(data?.accounts ?? [], runs), e.target.value))[sel]); }} />
          <kbd className="rounded-md border border-line bg-panel-2 px-1.5 py-0.5 font-sans text-xs text-muted">Esc</kbd></div>
        <ul className="m-0 max-h-[50vh] list-none overflow-y-auto p-2">
          {items.length ? items.map((it, i) => (
            <li key={it.href} className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2.5 ${i === sel ? "bg-accent-bg" : ""}`} onMouseEnter={() => setSel(i)} onClick={() => go(it)}>
              <span className="min-w-0 text-sm font-semibold text-fg">{it.label}<small className="block truncate text-xs font-normal text-muted">{it.hint}</small></span><em className="shrink-0 text-xs text-muted not-italic">{it.group}</em></li>
          )) : <li className="px-3 py-2 text-sm text-muted">Nothing matches "{q}".</li>}
        </ul>
      </div>
    </div>
  );
}
