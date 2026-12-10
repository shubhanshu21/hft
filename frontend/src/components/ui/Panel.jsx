import { CARD } from "../../lib/ui.js";

/** A white card with an optional bold title; `step` puts a numbered indigo circle before it (the Backtest form). */
export default function Panel({ title, step = null, children, className = "" }) {
  return (
    <section className={`panel ${CARD} ${className}`}>
      {title && <h2 className="mt-0 mb-4 flex items-center gap-2.5 text-base font-bold text-gray-900">{step && <span className="grid size-[26px] shrink-0 place-items-center rounded-full bg-accent text-sm font-semibold text-white">{step}</span>}{title}</h2>}
      {children}
    </section>
  );
}
