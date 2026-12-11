import Loader from "./components/ui/Loader.jsx";
import { Suspense, lazy, useEffect, useState } from "react";
import { installTilt } from "./lib/tilt.js";
import Nav, { NAV } from "./components/layout/Sidebar.jsx";
import TopBar from "./components/layout/TopBar.jsx";
import StatusBar from "./components/layout/StatusBar.jsx";
import CommandPalette from "./components/layout/CommandPalette.jsx";
// loaded when first opened: the Desk page opens without the chart library and the backtest pages (2026-11-18)
const ResultsPage = lazy(() => import("./pages/ResultsPage.jsx"));
const NewBacktestPage = lazy(() => import("./pages/NewBacktestPage.jsx"));
const PaperPage = lazy(() => import("./pages/PaperPage.jsx"));
const BinanceDemoPage = lazy(() => import("./pages/BinanceDemoPage.jsx"));
import TodayPage from "./pages/TodayPage.jsx";
import { useHashRoute } from "./hooks/useHashRoute.js";

/** App frame (2026-12-10, the user's reference theme): a navy top bar (brand, price tape, search, market lights + IST clock), a white
 *  bar of page tabs, a breadcrumb over each page, a status bar; Ctrl+K search over everything. On a phone the tabs sit at the bottom. */
export default function App() {
  const [page = "today", id] = useHashRoute();
  const [searching, setSearching] = useState(false);
  useEffect(() => installTilt(), []);                            // cards marked data-tilt lean toward the pointer
  const here = NAV.find(([key]) => key === page)?.[1] ?? "Research";
  return (
    <div className="flex min-h-screen flex-col bg-(--bg)">
      <TopBar onSearch={() => setSearching(true)} />
      <Nav page={page} />
      <main className="mx-auto w-full max-w-[1680px] min-w-0 flex-1 px-8 pt-5 pb-8 max-md:px-3 max-md:pb-24">
        <nav aria-label="Breadcrumb" className="mb-1.5 flex items-center gap-1.5 text-sm text-gray-500"><a href="#/today" className="text-gray-500 no-underline hover:text-gray-900">HFT Lab</a><span aria-hidden="true">›</span><span aria-current="page" className="font-medium text-gray-800">{here}</span></nav>
        <Suspense fallback={<Loader text="Opening the page…" />}>
          {/* each page rises in on arrival, its first blocks a beat apart */}
          <div className="motion-safe:[&>*]:animate-rise [&>*:nth-child(2)]:[animation-delay:.04s] [&>*:nth-child(3)]:[animation-delay:.08s] [&>*:nth-child(4)]:[animation-delay:.12s]" key={`${page}/${id ?? ""}`}>
          {page === "today" ? <TodayPage /> : page === "new" ? <NewBacktestPage /> : page === "paper" ? <PaperPage accountId={id} /> : page === "binance" ? <BinanceDemoPage /> :
            <ResultsPage runId={id ? decodeURIComponent(id) : undefined} />}
          </div>
        </Suspense>
      </main>
      <StatusBar />
      <CommandPalette open={searching} setOpen={setSearching} />
    </div>
  );
}
