"use client";

import type { PeerReviewReport } from "@webnovel/shared";
import { BusyButton } from "@/components/ActionStatus";
import { CompactScrollPanel, isCompactList } from "@/components/CompactScroll";

const DIM_LABEL: Record<string, string> = {
  plot_continuity: "剧情连贯",
  character: "人物合理",
  setting: "设定校验",
  foreshadowing: "伏笔悬念",
  pacing: "节奏爽点",
  stage_goal: "阶段目标",
  long_term: "长期风险",
  overall: "综合",
  plot_pacing: "节奏",
  dialogue: "对话",
  hook: "钩子",
  genre_fit: "类型契合",
  structure: "结构",
  shuangdian_plan: "爽点规划",
  coherence: "连贯",
};

type Props = {
  report: PeerReviewReport | null;
  busy?: boolean;
  onRun: () => void;
  disabled?: boolean;
  runLabel?: string;
  creatorInterpretation?: string;
  onCreatorInterpretationChange?: (value: string) => void;
  synthesizeBusy?: boolean;
  onSynthesize?: () => void;
  onFillRegenerate?: () => void;
  synthesizeMeta?: string;
};

export function PeerReviewPanel({
  report,
  busy,
  onRun,
  disabled,
  runLabel = "连续性联合评审",
  creatorInterpretation = "",
  onCreatorInterpretationChange,
  synthesizeBusy = false,
  onSynthesize,
  onFillRegenerate,
  synthesizeMeta,
}: Props) {
  const hasOkReview = Boolean(report?.reviews.some((r) => r.ok));
  const interpretationTrimmed = creatorInterpretation.trim();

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
          结合前文摘要、阶段目标、人物状态与伏笔，由除主创作外的各模型并行做连续性合理性评审（耗时取决于评审模型数量）
        </p>
      ) : (
        <>
          <p style={{ fontSize: "1.25rem", color: "var(--accent)", marginBottom: "0.25rem" }}>
            综合 {report.consensus_score.toFixed(1)}
            <span style={{ fontSize: "0.75rem", color: "var(--muted)", marginLeft: "0.5rem" }}>
              / 100 · 主创作：{report.creator_provider}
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
            aria-label="各评审模型连续性结果"
          >
            {report.reviews.map((r) => (
              <div key={`${r.provider}-${r.model}`} className="peer-review-item">
                <p style={{ fontSize: "0.85rem", fontWeight: 600 }}>
                  {r.label || r.provider}
                  {r.ok ? (
                    <span style={{ color: "var(--accent)", marginLeft: "0.5rem" }}>
                      {r.overall_score.toFixed(1)}
                    </span>
                  ) : (
                    <span style={{ color: "var(--danger)", marginLeft: "0.5rem", fontSize: "0.75rem" }}>
                      失败
                    </span>
                  )}
                </p>
                {r.rewrite_recommendation ? (
                  <p style={{ fontSize: "0.7rem", color: "var(--warn)", marginTop: "0.2rem" }}>
                    改稿：{r.rewrite_recommendation}
                  </p>
                ) : null}
                {r.summary ? (
                  <p style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.25rem" }}>{r.summary}</p>
                ) : null}
                {r.error ? (
                  <p style={{ fontSize: "0.7rem", color: "var(--danger)" }}>{r.error}</p>
                ) : null}
                {r.dimensions.length > 0 && (
                  <ul style={{ fontSize: "0.75rem", listStyle: "none", marginTop: "0.35rem" }}>
                    {r.dimensions.map((d) => (
                      <li key={d.dimension} title={d.details || undefined}>
                        <span style={{ color: d.passed ? "var(--success)" : "var(--warn)" }}>
                          {DIM_LABEL[d.dimension] || d.dimension}
                        </span>
                        : {d.score} / 100
                      </li>
                    ))}
                  </ul>
                )}
                {r.suggestions.length > 0 && (
                  <ul
                    style={{ fontSize: "0.75rem", paddingLeft: "1rem", marginTop: "0.35rem", color: "var(--muted)" }}
                  >
                    {r.suggestions.slice(0, 6).map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </CompactScrollPanel>

          <div className="peer-review-creator-block">
            <p className="peer-review-creator-title">主创理解</p>
            <p className="peer-review-creator-hint">
              由主创作模型消化各评审意见后生成，可手动修改，再填入「修订本章」意见
            </p>
            <BusyButton
              type="button"
              className="btn btn-ghost"
              style={{ width: "100%", marginBottom: "0.5rem" }}
              disabled={disabled || !hasOkReview}
              busy={synthesizeBusy}
              busyLabel="理解中…"
              onClick={onSynthesize}
            >
              生成主创理解
            </BusyButton>
            <textarea
              className="peer-review-creator-input"
              rows={6}
              placeholder={
                hasOkReview
                  ? "点击「生成主创理解」，或在此直接撰写改稿思路…"
                  : "需至少一家评审成功后再生成"
              }
              value={creatorInterpretation}
              onChange={(e) => onCreatorInterpretationChange?.(e.target.value)}
              disabled={disabled}
            />
            {synthesizeMeta ? (
              <p className="peer-review-creator-meta">{synthesizeMeta}</p>
            ) : null}
            <BusyButton
              type="button"
              className="btn btn-primary"
              style={{ width: "100%", marginTop: "0.5rem" }}
              disabled={disabled || !interpretationTrimmed}
              onClick={onFillRegenerate}
            >
              填入重生成意见
            </BusyButton>
          </div>
        </>
      )}
    </div>
  );
}
