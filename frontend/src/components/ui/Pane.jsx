import Icon from "./Icon.jsx";

/** A card (2026-12-10 theme): an optional icon tile, the title with a short note under it, actions on the right. */
export default function Pane({ title, meta, actions, icon, className = "", bodyClass = "px-5 py-4", children, id }) {
  return (
    <section id={id} className={`flex min-w-0 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-xs ${className}`}>
      <header className="flex items-center gap-3 border-b border-gray-100 bg-white px-5 py-4">
        {icon && <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-indigo-50 text-indigo-600"><Icon name={icon} size={18} /></span>}
        <div className="min-w-0 flex-1"><h2 className="m-0 text-base font-bold text-gray-900">{title}</h2>{meta && <p className="m-0 mt-0.5 text-sm text-gray-500">{meta}</p>}</div>
        {actions && <div className="ml-auto flex items-center gap-2">{actions}</div>}
      </header>
      <div className={`min-w-0 flex-1 ${bodyClass}`}>{children}</div>
    </section>
  );
}
