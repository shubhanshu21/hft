/** A page's big title with a grey line under it; `lead` sits before the title (an account's colour dot), children = actions on the right. */
export default function PageHead({ title, sub, lead = null, children }) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div className="flex min-w-0 items-center gap-3">{lead}
        <div className="min-w-0"><h1 className="m-0 text-3xl font-bold tracking-tight text-balance text-gray-900 max-sm:text-2xl">{title}</h1>
          {sub && <p className="m-0 mt-1 text-base text-gray-600">{sub}</p>}</div></div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}
