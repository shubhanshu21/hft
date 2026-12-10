// Shared Tailwind class strings (2026-12-10 theme), kept in one place so the same control looks the same on every page.
/** A segmented control: a grey track, the chosen button white with indigo text (account switch, quick dates). */
export const SEG = "inline-flex gap-1 rounded-xl bg-gray-100 p-1";
export const segBtn = (on, small = false) => `inline-flex min-h-0 items-center justify-center gap-2 rounded-lg border-0 font-semibold ${small ? "px-[11px] py-1 text-xs" : "px-4 py-1.5 text-sm"} ${
  on ? "bg-white text-indigo-700 shadow-sm ring-1 ring-gray-200 hover:bg-white" : "bg-transparent text-gray-600 hover:bg-white/70 hover:text-gray-900"}`;

/** Small text patterns used on many pages. */
export const NONE = "py-2 text-sm text-muted";                         // "nothing here yet"
export const NOTE = "text-sm leading-[1.55] text-muted";
export const NOTE_SM = "text-xs leading-[1.55] text-muted";                // a note inside a card (Pane)
export const ERROR = "text-sm text-loss";
export const CHIP = "rounded-full border border-line bg-panel-2 px-[11px] py-[5px] text-xs leading-[1.3]";
export const WARN_PILL = "m-0 inline-block rounded-full bg-loss-bg px-3 py-[5px] text-xs leading-[1.45] text-loss";

/** Data tables: small grey capital headings, a line under each row, figures that line up. `n` cells align right. */
export const TABLE_WRAP = "mt-2.5 overflow-x-auto";
export const TABLE = "w-full border-collapse text-sm tabular-nums "
  + "[&_th]:whitespace-nowrap [&_th]:border-b [&_th]:border-line-strong [&_th]:py-2 [&_th]:pr-3 [&_th]:pl-0 [&_th]:text-left [&_th]:text-xs [&_th]:font-bold [&_th]:uppercase [&_th]:tracking-[.05em] [&_th]:text-muted "
  + "[&_td]:whitespace-nowrap [&_td]:border-b [&_td]:border-line [&_td]:py-[9px] [&_td]:pr-3 [&_td]:pl-0 [&_td]:font-normal [&_td:first-child]:font-semibold [&_tbody_tr:last-child_td]:border-b-0 [&_.n]:text-right";
/** rows you can click (a pointer and a light grey hover) */
export const CLICK_ROWS = "[&_tbody_tr]:cursor-pointer [&_tbody_tr]:transition-colors [&_tbody_tr:hover]:bg-panel-2";
/** a heading that sorts its column: looks like the heading text, underlined on hover */
export const TH_BTN = "min-h-0 border-0 bg-transparent p-0 text-inherit shadow-none [font:inherit] [text-transform:inherit] [letter-spacing:inherit] hover:bg-transparent hover:underline";

/** Buttons: the base <button> look lives in the base styles; these turn it into the indigo main action, a red danger action or a text link. */
export const BTN_MAIN = "border-accent bg-accent font-semibold text-white hover:border-accent-hover hover:bg-accent-hover";
export const BTN_DANGER = "border-loss bg-loss font-semibold text-white hover:border-transparent hover:bg-[color-mix(in_srgb,var(--loss)_85%,#000)]";
export const LINK_BTN = "min-h-0 border-0 bg-transparent p-0 text-accent underline underline-offset-3 shadow-none hover:bg-transparent hover:text-accent-hover";
/** a small round filter button (chart symbols, quick picks); `on` = chosen */
export const chipBtn = (on) => `min-h-0 rounded-full px-[11px] py-[5px] text-xs leading-[1.3] ${on ? "border-accent bg-accent-bg text-fg hover:border-accent hover:bg-accent-bg" : ""}`;

/** Layout helpers: a wrapping row of controls, a checkbox with its label, a column of cards. */
export const ROW = "flex flex-wrap items-center gap-2.5";
export const CHECK = "flex items-center gap-[7px] text-sm leading-[1.55] text-muted";
export const STACK = "flex min-w-0 flex-col gap-[18px] max-sm:gap-3.5";
/** a white card with a padded body (same frame as <Panel>, for elements that are not a Panel) */
export const CARD = "rounded-2xl border border-gray-200 bg-white p-5 shadow-xs max-sm:p-3.5";

/** A saved backtest in a list (Research, Backtest): title with a grey line under it, the return on the right; `on` = the one shown. */
export const runItem = (on) => `flex items-center justify-between gap-2.5 rounded-[9px] border px-2 py-[9px] text-fg no-underline [&>b]:text-sm [&>b]:whitespace-nowrap ${
  on ? "border-[color-mix(in_srgb,var(--accent)_35%,transparent)] bg-accent-bg" : "border-transparent hover:bg-panel-2"}`;
export const RUN_TITLE = "min-w-0 text-sm font-semibold [&>small]:block [&>small]:truncate [&>small]:text-xs [&>small]:font-normal [&>small]:text-muted";

/** Account tables (Accounts, Desk): grey capital headings, clickable rows that tint on hover, `n` cells right-aligned, a grey
 *  second line in <small>. With CARDS each row becomes a small card on a phone, every cell labelled from its data-label. */
export const BLOTTER = "w-full border-collapse text-sm tabular-nums "
  + "[&_th]:border-b [&_th]:border-line [&_th]:pt-0 [&_th]:pr-2.5 [&_th]:pb-2 [&_th]:pl-0 [&_th]:text-left [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-[.05em] [&_th]:whitespace-nowrap [&_th]:text-muted [&_th]:uppercase "
  + "[&_td]:border-b [&_td]:border-line [&_td]:py-2.5 [&_td]:pr-2.5 [&_td]:pl-0 [&_td]:font-normal [&_td]:whitespace-nowrap [&_td:first-child]:font-semibold "
  + "[&_tbody_tr]:cursor-pointer [&_tbody_tr:hover_td]:bg-panel-2 [&_tbody_tr:last-child_td]:border-b-0 [&_.n]:text-right "
  + "[&_td_small]:mt-[3px] [&_td_small]:block [&_td_small]:max-w-[36ch] [&_td_small]:text-xs [&_td_small]:font-medium [&_td_small]:whitespace-normal [&_td_small]:text-muted";
export const CARDS = "max-sm:block max-sm:[&_tbody]:block max-sm:[&_thead]:hidden max-sm:[&_tbody_tr:hover_td]:bg-transparent "
  + "max-sm:[&_tr]:grid max-sm:[&_tr]:grid-cols-3 max-sm:[&_tr]:gap-x-3 max-sm:[&_tr]:gap-y-2 max-sm:[&_tr]:border-b max-sm:[&_tr]:border-line max-sm:[&_tr]:py-3 "
  + "max-sm:[&_td]:flex max-sm:[&_td]:flex-col max-sm:[&_td]:items-start max-sm:[&_td]:gap-px max-sm:[&_td]:border-0 max-sm:[&_td]:p-0 max-sm:[&_td]:text-left max-sm:[&_td]:whitespace-normal "
  + "max-sm:[&_td[data-label]]:before:text-xs max-sm:[&_td[data-label]]:before:font-semibold max-sm:[&_td[data-label]]:before:text-muted max-sm:[&_td[data-label]]:before:content-[attr(data-label)] "
  + "max-sm:[&_td.c-name]:flex-row max-sm:[&_td.c-name]:flex-wrap max-sm:[&_td.c-name]:items-center max-sm:[&_td.c-name]:gap-1.5 max-sm:[&_td.c-name_small]:max-w-none max-sm:[&_td.c-name_small]:basis-full";
/** a profit / loss figure on a green or red pill */
export const plPill = (v) => `inline-block rounded-[7px] px-2 py-[3px] font-bold ${v >= 0 ? "bg-gain-bg text-gain" : "bg-loss-bg text-loss"}`;
/** a status light: "good" is green (blinking softly unless `still`), "bad" is red, anything else grey */
export const led = (state, still = false) => `inline-block size-2 shrink-0 rounded-full ${state === "good" ? `${still ? "" : "animate-blink motion-reduce:animate-none"} bg-[#3ddc97] shadow-[0_0_0_3px_rgba(61,220,151,.18)]`
  : state === "bad" ? "bg-[#ff5c63] shadow-[0_0_0_3px_rgba(255,92,99,.2)]" : "bg-[#6c7891]"}`;
/** a row that flashes green once when it appears (fresh prices) */
export const FLASH_ROW = "[&>td]:animate-flash motion-reduce:[&>td]:animate-none";
