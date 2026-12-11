import Icon from "../ui/Icon.jsx";

export const NAV = [["today", "Desk", "grid"], ["paper", "Accounts", "wallet"], ["binance", "Binance demo", "coins"], ["results", "Research", "chart"], ["new", "Backtest", "play"]];

/** Page tabs under the navy top bar (2026-12-10: replaced the left rail). On a phone the same tabs become a bottom tab bar. */
export default function Nav({ page }) {
  return (
    <div className="sticky top-16 z-20 border-b border-gray-200 bg-white px-6 py-2 max-md:fixed max-md:inset-x-0 max-md:top-auto max-md:bottom-0 max-md:border-t max-md:border-b-0 max-md:px-2 max-md:pt-1.5 max-md:pb-[calc(6px+env(safe-area-inset-bottom))]">
      <nav aria-label="Pages" className="inline-flex gap-1 rounded-xl bg-gray-100 p-1 max-md:flex max-md:w-full max-md:bg-transparent max-md:p-0">
        {NAV.map(([key, label, icon]) => (
          <a key={key} href={`#/${key}`} aria-current={page === key ? "page" : undefined}
            className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold no-underline transition-colors max-md:flex-1 max-md:flex-col max-md:gap-1 max-md:px-1 max-md:py-1.5 max-md:text-xs
              ${page === key ? "bg-white text-indigo-700 shadow-sm ring-1 ring-gray-200 max-md:bg-indigo-50 max-md:shadow-none max-md:ring-0" : "text-gray-600 hover:bg-white/70 hover:text-gray-900"}`}>
            <Icon name={icon} size={17} />{label}</a>
        ))}
      </nav>
    </div>
  );
}
