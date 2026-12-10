export default function Panel({ title, children, className = "" }) {
  return (
    <section className={`panel rounded-2xl border border-gray-200 bg-white p-5 shadow-xs ${className}`}>
      {title && <h2 className="mt-0 mb-4 text-base font-bold text-gray-900">{title}</h2>}
      {children}
    </section>
  );
}
