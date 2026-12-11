import { useEffect, useRef } from "react";
import { createChart } from "lightweight-charts";
import { baseOptions } from "./chartOptions.js";
import { useTheme } from "../../hooks/useTheme.js";
import { growthLine } from "../../lib/runs.js";

/** Two saved runs on one chart (2026-12-11): each as % change from its own start money, so different start money still compares. */
export default function CompareChart({ a, b, labels }) {
  const colors = useTheme();
  const box = useRef(null);
  useEffect(() => {
    const chart = createChart(box.current, baseOptions(colors, 240));
    const fmt = { type: "custom", formatter: (v) => `${v >= 0 ? "+" : ""}${Math.round(v).toLocaleString("en-IN")}%` };
    [[a, colors.accent ?? "#4f46e5", 0], [b, "#d97706", 2]].forEach(([r, color, style], i) => {
      const s = chart.addLineSeries({ color, lineWidth: 2, lineStyle: style, priceLineVisible: false, title: labels[i], priceFormat: fmt });
      s.setData(growthLine(r));
    });
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [a, b, colors, labels]);
  return <div ref={box} className="w-full min-w-0 overflow-hidden rounded-lg" />;
}
