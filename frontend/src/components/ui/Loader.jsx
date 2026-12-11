/** Page loader (2026-12-11, user: "show loader for every page"): a spinner, what is loading, and grey placeholder rows. */
export default function Loader({ text = "Loading…" }) {
  return (
    <div role="status" aria-live="polite" className="rounded-xl border border-gray-200 bg-white p-5">
      <div className="flex items-center gap-3 text-sm font-medium text-gray-600">
        <span aria-hidden="true" className="size-5 rounded-full border-2 border-indigo-100 border-t-indigo-600 motion-safe:animate-spin" />{text}
      </div>
      <div aria-hidden="true" className="mt-4 grid gap-2.5 motion-safe:animate-pulse">
        <div className="h-3 w-2/3 rounded bg-gray-100" /><div className="h-3 w-full rounded bg-gray-100" /><div className="h-3 w-5/6 rounded bg-gray-100" />
      </div>
    </div>
  );
}
