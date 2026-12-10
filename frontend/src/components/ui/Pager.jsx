/** Previous / next buttons for a usePaged() list. Hidden when everything fits on one page. `className` sets the space above it. */
const BTN = "min-h-8 px-3 py-1 disabled:cursor-default disabled:opacity-40";
export default function Pager({ paged, className = "pt-3" }) {
  const { page, pages, setPage, from, to, total } = paged;
  if (pages <= 1) return null;
  return (
    <div className={`flex items-center justify-end gap-2 pb-0.5 text-sm text-muted ${className}`}>
      <button type="button" className={BTN} onClick={() => setPage(0)} disabled={page === 0} aria-label="First page">«</button>
      <button type="button" className={BTN} onClick={() => setPage(page - 1)} disabled={page === 0}>‹ Previous</button>
      <span>{from}–{to} of {total}</span>
      <button type="button" className={BTN} onClick={() => setPage(page + 1)} disabled={page >= pages - 1}>Next ›</button>
      <button type="button" className={BTN} onClick={() => setPage(pages - 1)} disabled={page >= pages - 1} aria-label="Last page">»</button>
    </div>
  );
}
