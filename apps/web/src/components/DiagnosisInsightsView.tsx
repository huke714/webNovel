"use client";

import type { DiagnosisInsight } from "@webnovel/shared";

type SeriesPoint = { index?: number; bucket?: number; value?: number; intensity?: number };

function MiniBars({
  series,
  valueKey,
}: {
  series: SeriesPoint[];
  valueKey: "value" | "intensity";
}) {
  const max = Math.max(...series.map((p) => Number(p[valueKey] ?? 0)), 0.01);
  return (
    <div className="diagnosis-mini-bars">
      {series.map((p, i) => {
        const v = Number(p[valueKey] ?? 0);
        const h = Math.round((v / max) * 100);
        return (
          <div
            key={i}
            className="diagnosis-mini-bar"
            style={{ height: `${Math.max(8, h)}%` }}
            title={`${Math.round(v * 100)}%`}
          />
        );
      })}
    </div>
  );
}

export function DiagnosisInsightsView({ insights }: { insights: DiagnosisInsight[] }) {
  if (!insights.length) return null;
  return (
    <div className="chapter-diagnosis-insights">
      <h4 className="chapter-diagnosis-insights-title">诊断洞察</h4>
      {insights.map((insight) => {
        const series = (insight.data?.series as SeriesPoint[]) || [];
        const valueKey = insight.plugin_id === "payoff_heatmap" ? "intensity" : "value";
        return (
          <div key={insight.plugin_id} className="chapter-diagnosis-insight-card">
            <div className="chapter-diagnosis-insight-head">
              <span className="chapter-diagnosis-insight-name">{insight.title}</span>
            </div>
            <p className="chapter-diagnosis-insight-summary">{insight.summary}</p>
            {series.length > 0 ? <MiniBars series={series} valueKey={valueKey as "value" | "intensity"} /> : null}
          </div>
        );
      })}
    </div>
  );
}
