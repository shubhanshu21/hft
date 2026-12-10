import { useState } from "react";
import Icon from "./Icon.jsx";

/** A card (2026-12-10 theme): an optional icon tile, the title with a short note under it, actions on the right.
 *  fold (2026-12-11): the header opens / closes the body; closed at first. */
export default function Pane({ title, meta, actions, icon, className = "", bodyClass = "px-5 py-4", children, id, fold = false }) {
  const [open, setOpen] = useState(!fold);
  const head = <>
    {icon && <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-600"><Icon name={icon} size={18} /></span>}
    <div className="min-w-0 flex-1"><h2 className="m-0 text-sm font-bold text-gray-900">{title}</h2>{meta && <p className="m-0 mt-0.5 text-sm text-gray-500">{meta}</p>}</div>
  </>;
  return (
    <section id={id} className={`flex min-w-0 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-xs ${className} ${open ? "" : "self-start"}`}>
      <header className={`flex items-center gap-3 bg-white px-5 py-4 ${open ? "border-b border-gray-100" : ""}`}>
        {fold
          ? <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
              className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 border-0 bg-transparent p-0 text-left shadow-none hover:bg-transparent">
              {head}<span className="flex items-center gap-1 text-sm font-semibold text-accent">{open ? "Hide" : "Show"}
                <span className={`inline-flex transition-transform motion-reduce:transition-none ${open ? "rotate-90" : "-rotate-90"}`}><Icon name="chevron" size={14} /></span></span>
            </button>
          : head}
        {actions && <div className="ml-auto flex items-center gap-2">{actions}</div>}
      </header>
      {open && <div className={`min-w-0 flex-1 ${bodyClass}`}>{children}</div>}
    </section>
  );
}
