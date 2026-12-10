import { useEffect, useRef, useState } from "react";

// A dropdown that looks like the other selects but ticks several options (2026-12-10: the strategy chips looked messy).
// options: [{ value, label, disabled }]; value: the ticked values; onToggle(value) adds or removes one.
export default function MultiSelect({ id, options, value, onToggle }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (!box.current?.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === "Escape") { setOpen(false); box.current?.querySelector("button")?.focus(); } };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);
  const shown = options.filter((o) => value.includes(o.value)).map((o) => o.label);
  return (
    <div className="relative" ref={box}>
      <button type="button" id={id} aria-haspopup="listbox" aria-expanded={open} onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2 bg-white text-left font-normal hover:border-gray-400 hover:bg-white">
        <span className="min-w-0 flex-1 truncate">{shown.join(", ") || "Pick one"}</span>
        {shown.length > 1 && <span className="msel-count shrink-0 rounded-full bg-indigo-50 px-2 text-xs font-semibold text-indigo-600">{shown.length}</span>}
        <svg className={`size-3 w-3 shrink-0 text-gray-500 transition-transform ${open ? "rotate-180" : ""}`} viewBox="0 0 12 8" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M1 1l5 5 5-5" /></svg>
      </button>
      {open && (
        <div role="listbox" aria-multiselectable="true" className="msel-list absolute inset-x-0 top-full z-40 mt-1 rounded-lg border border-gray-200 bg-white p-1 shadow-lg">
          {options.map((o) => (
            <label key={o.value} className={`msel-opt flex min-h-10 cursor-pointer items-center gap-2.5 rounded-md px-2.5 text-sm hover:bg-gray-50 has-disabled:cursor-not-allowed has-disabled:opacity-50 ${value.includes(o.value) ? "font-medium text-indigo-700" : "text-gray-800"}`}>
              <input type="checkbox" checked={value.includes(o.value)} disabled={o.disabled} onChange={() => onToggle(o.value)} />
              {o.label}
            </label>))}
        </div>)}
    </div>
  );
}
