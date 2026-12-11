import { inr } from "../../lib/format.js";
import { ACCOUNT_COLOR, ACCOUNT_SHORT, barScale } from "../../lib/overview.js";

/** Desk hero chart (2026-12-11, replaces the 3D towers -- user: "make it colorful normal bar chart"): one bar per account, as tall as its
 *  value, a dashed tick at its start money, value and change on top; click opens the account. */
export default function AccountBars({ accounts }) {
  const { h, top } = barScale(accounts);
  return (
    <div className="flex h-full min-h-[300px] items-end justify-center gap-[clamp(24px,8vw,96px)] px-6 pt-6 pb-5 max-[900px]:min-h-[240px]" role="list" aria-label="Value of each account">
      {accounts.map((a) => {
        const c = ACCOUNT_COLOR[a.id] ?? "#6366f1", pct = a.start ? (a.value / a.start - 1) * 100 : 0;
        return (
          <a key={a.id} href={`#/paper/${a.id}`} role="listitem" className="group flex w-[clamp(64px,12vw,120px)] flex-col items-center gap-2 text-fg no-underline">
            <span className="text-center text-sm leading-tight"><b className="block text-base tabular-nums">{inr(a.value)}</b>
              <span className={`font-semibold ${pct >= 0 ? "text-gain" : "text-loss"}`}>{pct >= 0 ? "+" : ""}{pct.toFixed(1)}%</span></span>
            <span className="relative block w-full" style={{ height: `${h(Math.max(a.value, a.start ?? 0)) * top}px` }}>
              <span className="absolute inset-x-0 bottom-0 rounded-t-xl shadow-sm transition-[filter] duration-150 group-hover:brightness-110"
                style={{ height: `${h(a.value) * top}px`, background: `linear-gradient(180deg, color-mix(in srgb, ${c} 70%, #fff), ${c})` }} />
              {a.start > 0 && <span className="absolute -inset-x-2 [border-top:2px_dashed_var(--fg-2)]" style={{ bottom: `${h(a.start) * top}px` }} title={`start money ${inr(a.start)}`} />}
            </span>
            <span className="flex items-center gap-1.5 text-sm font-semibold"><i className="size-2.5 rounded-full" style={{ background: c }} />{ACCOUNT_SHORT[a.id] ?? a.label}</span>
          </a>);
      })}
    </div>
  );
}
