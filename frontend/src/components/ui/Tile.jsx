import Icon from "./Icon.jsx";

/** A number tile (2026-12-10 theme): a coloured line on top, an icon tile, the label, the big value and one short line under it.
 *  tone = the legacy "up" / "down" class for a gain or loss colour. */
export default function Tile({ label, value, sub, icon, color = "#6366f1", tone = "", subTone = "", big = false, className = "" }) {
  return (
    <div className={`flex min-w-0 gap-3 rounded-xl border border-t-[3px] border-gray-200 bg-white p-4 ${className}`} style={{ borderTopColor: color }}>
      {icon && <span className="grid size-10 shrink-0 place-items-center rounded-lg" style={{ color, background: `color-mix(in srgb, ${color} 12%, #fff)` }}><Icon name={icon} size={19} /></span>}
      <div className="min-w-0">
        <div className="text-sm font-semibold text-gray-700">{label}</div>
        <b className={`block font-extrabold tracking-tight whitespace-nowrap tabular-nums ${big ? "text-3xl" : "text-2xl"} ${tone}`}>{value}</b>
        {sub && <small className={`block truncate text-xs text-gray-500 ${subTone}`}>{sub}</small>}
      </div>
    </div>
  );
}
