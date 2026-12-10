// Shared Tailwind class strings (2026-12-10 theme), kept in one place so the same control looks the same on every page.
/** A segmented control: a grey track, the chosen button white with indigo text (account switch, quick dates). */
export const SEG = "inline-flex gap-1 rounded-xl bg-gray-100 p-1";
export const segBtn = (on) => `inline-flex min-h-0 items-center justify-center gap-2 rounded-lg border-0 px-4 py-1.5 text-sm font-semibold ${
  on ? "bg-white text-indigo-700 shadow-sm ring-1 ring-gray-200 hover:bg-white" : "bg-transparent text-gray-600 hover:bg-white/70 hover:text-gray-900"}`;
