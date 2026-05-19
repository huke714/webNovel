"use client";

import type { PeerReviewReport } from "@webnovel/shared";
import { BusyButton } from "@/components/ActionStatus";
import { CompactScrollPanel, isCompactList } from "@/components/CompactScroll";

const DIM_LABEL: Record<string, string> = {
  plot_pacing: "节奏",
  character: "人物",
  dialogue: "对话",
  hook: "钩子",
  genre_fit: "类型契合",
  structure: "结构",
  pacing: "节奏",
  shuangdian_plan: "爽点规划",
  foreshadowing: "伏笔",
  coherence: "连贯",
};

type Props = {
  report: PeerReviewReport | null;
  busy?: boolean;
  onRun: () => void;
  disabled?: boolean;
  runLabel?: string;
};

export function PeerReviewPanel({
  report,
  busy,
  onRun,
  disabled,
  runLabel = "多 AI 评审",
}: Props) {
  return (
    <div>
      <BusyButton
        type="button"
        className="btn btn-primary"
        style={{ width: "100%", marginBottom: "0.75rem" }}
        onClick={onRun}
        disabled={disabled}
        busy={busy}
        busyLabel="评审中…"
      >
        {runLabel}
      </BusyButton>

      {!report ? (
        <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
          由除主创作外的各模型独立打分并给出修改意见（并行调用，耗时取决于评审数量）
        </p>
      ) : (
        <>
          <p style={{ fontSize: "1.25rem", color: "var(--accent)", marginBottom: "0.25rem" }}>
            综合 {report.consensus_score.toFixed(1)}
            <span style={{ fontSize: "0.75rem", color: "var(--muted)", marginLeft: "0.5rem" }}>
              主创作：{report.creator_provider}
            </span>
          </p>
          {report.merged_suggestions.length > 0 && (
            <div style={{ marginBottom: "1rem" }}>
              <p style={{ fontSize: "0.75rem", fontWeight: 600, marginBottom: "0.35rem" }}>汇总修改意见</p>
              <ul style={{ fontSize: "0.8rem", paddingLeft: "1rem", color: "var(--muted)" }}>
                {report.merged_suggestions.map((s, i) => (
                  <li key={i} style={{ marginBottom: "0.25rem" }}>
                    {s}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <CompactScrollPanel
            compact={isCompactList(report.reviews.length, 2)}
            className="peer-review-reviews"
            aria-label="各评审模型结果"
          >
          {report.reviews.map((r) => (
            <div key={`${r.provider}-${r.model}`} className="peer-review-item">
              <p style={{ fontSize: "0.85rem", fontWeight: 600 }}>
                {r.label || r.provider}
                {r.ok ? (
                  <span style={{ color: "var(--accent)", marginLeft: "0.5rem" }}>{r.overall_score.toFixed(1)}</span>
                ) : (
                  <span style={{ color: "var(--danger)", marginLeft: "0.5rem", fontSize: "0.75rem" }}>
                    失败
                  </span>
                )}
              </p>
              {r.summary ? (
                <p style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.25rem" }}>{r.summary}</p>
              ) : null}
              {r.error ? (
                <p style={{ fontSize: "0.7rem", color: "var(--danger)" }}>{r.error}</p>
              ) : null}
              {r.dimensions.length > 0 && (
                <ul style={{ fontSize: "0.75rem", listStyle: "none", marginTop: "0.35rem" }}>
                  {r.dimensions.map((d) => (
                    <li key={d.dimension}>
                      <span style={{ color: d.passed ? "var(--success)" : "var(--warn)" }}>
                        {DIM_LABEL[d.dimension] || d.dimension}
                      </span>
                      : {d.score}
                    </li>
                  ))}
                </ul>
              )}
              {r.suggestions.length > 0 && (
                <ul style={{ fontSize: "0.75rem", paddingLeft: "1rem", marginTop: "0.35rem", color: "var(--muted)" }}>
                  {r.suggestions.slice(0, 5).map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
          </CompactScrollPanel>
        </>
      )}
    </div>
  );
}
