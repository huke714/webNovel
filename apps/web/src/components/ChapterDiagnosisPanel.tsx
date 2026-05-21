"use client";

import type { Chapter, DiagnosisInsight, DiagnosisIssue, DiagnosisMetrics } from "@webnovel/shared";
import { BusyButton } from "@/components/ActionStatus";
import { DiagnosisInsightsView } from "@/components/DiagnosisInsightsView";

const DIMENSION_LABEL: Record<string, string> = {
  world: "世界观",
  character: "人物",
  timeline: "时间线",
  continuity: "上下文",
  plot: "推进",
  conflict: "冲突",
  payoff: "爽点",
  hook: "钩子",
  pacing: "节奏",
  style: "文风",
  commercial: "商业化",
  custom: "自定义",
};

const CATEGORY_LABEL: Record<string, string> = {
  name_confusion: "姓名混乱",
  relation_confusion: "关系混乱",
  scene_repeat: "场景重复",
  timeline: "时间线",
  logic: "逻辑",
  world: "世界观",
  character: "人物",
  empty_content: "空正文",
  missing_progress: "缺少推进",
  missing_conflict: "缺少冲突",
  weak_hook: "钩子偏弱",
  low_shuangdian_density: "爽点偏低",
  low_dialogue_ratio: "对话偏低",
  environment_overflow: "环境描写过多",
  inner_monologue_overflow: "心理描写过多",
  emotional_flatline: "情绪空转",
  forbidden_hit: "命中禁用项",
  missing_twist: "缺少反转",
  missing_stage_climax: "缺少高潮",
  missing_cycle_shuangdian: "周期爽点不足",
};

const SEVERITY_LABEL: Record<string, string> = {
  error: "必须修复",
  warning: "建议优化",
  info: "参考",
};

type Phase =
  | "idle"
  | "loading_context"
  | "running_deterministic"
  | "running_llm"
  | "aggregating"
  | "completed"
  | "failed";

type Props = {
  chapter: Chapter;
  issues: DiagnosisIssue[];
  metrics: DiagnosisMetrics | null;
  score: number | null;
  summary: string;
  phase: Phase;
  slowBrake: boolean;
  onSlowBrakeChange: (v: boolean) => void;
  busy: boolean;
  runBusy: boolean;
  fixBusy: boolean;
  saveBusy: boolean;
  hasContent: boolean;
  disabled: boolean;
  onRun: () => void;
  onFixErrors: () => void;
  onFillRegenerate: () => void;
  onFixIssue?: (issueId: string) => void;
  fixPreviewIssueId?: string | null;
  insights?: DiagnosisInsight[];
  rulePackLabel?: string;
  contentStale?: boolean;
};

function severityColor(severity: string): string {
  if (severity === "error") return "var(--danger)";
  if (severity === "warning") return "var(--warn)";
  return "var(--muted)";
}

function countBySeverity(issues: DiagnosisIssue[]) {
  return {
    error: issues.filter((i) => i.severity === "error").length,
    warning: issues.filter((i) => i.severity === "warning").length,
    info: issues.filter((i) => i.severity === "info").length,
  };
}

export function ChapterDiagnosisPanel({
  chapter,
  issues,
  metrics,
  score,
  summary,
  phase,
  slowBrake,
  onSlowBrakeChange,
  busy,
  runBusy,
  fixBusy,
  saveBusy,
  hasContent,
  disabled,
  onRun,
  onFixErrors,
  onFillRegenerate,
  onFixIssue,
  fixPreviewIssueId,
  insights = [],
  rulePackLabel,
  contentStale,
}: Props) {
  const counts = countBySeverity(issues);
  const displayScore = score ?? metrics?.rule_score ?? null;
  const checkedAt = chapter.generation_meta?.diagnosis_snapshot?.checked_at;
  const autoFixed = chapter.generation_meta?.diagnosis_auto_fixed;

  const phaseSteps: { key: Phase; label: string }[] = [
    { key: "loading_context", label: "读取章节与记忆上下文" },
    { key: "running_deterministic", label: "结构规则扫描" },
    { key: "running_llm", label: "AI 语义分析" },
    { key: "aggregating", label: "汇总诊断报告" },
  ];

  const phaseOrder = phaseSteps.map((s) => s.key);
  const activeIdx = phaseOrder.indexOf(phase);

  return (
    <div className="chapter-diagnosis">
      <div className="chapter-diagnosis-header">
        <h3 className="panel-title">AI 章节诊断中心</h3>
        <p className="panel-subtitle">
          统一检查世界观、人物、时间线、章节卡推进、节奏与商业化规则。
        </p>
      </div>

      <div className="chapter-diagnosis-scorecard">
        <div className="chapter-diagnosis-score" aria-label="章节健康分">
          {displayScore != null ? Math.round(displayScore) : "—"}
        </div>
        <div className="chapter-diagnosis-score-meta">
          <div className="chapter-diagnosis-score-line">
            {counts.error > 0 && (
              <span className="chapter-diagnosis-badge chapter-diagnosis-badge--error">
                {counts.error} 必须修复
              </span>
            )}
            {counts.warning > 0 && (
              <span className="chapter-diagnosis-badge chapter-diagnosis-badge--warn">
                {counts.warning} 建议优化
              </span>
            )}
            {issues.length === 0 && phase === "idle" && (
              <span style={{ color: "var(--muted)", fontSize: "0.75rem" }}>尚未诊断</span>
            )}
            {issues.length === 0 && phase === "completed" && (
              <span style={{ color: "var(--success)", fontSize: "0.75rem" }}>诊断通过</span>
            )}
          </div>
          {summary ? (
            <p className="chapter-diagnosis-summary">{summary}</p>
          ) : null}
          {rulePackLabel ? (
            <p className="chapter-diagnosis-meta">规则包 · {rulePackLabel}</p>
          ) : null}
          {checkedAt ? (
            <p className="chapter-diagnosis-meta">
              上次诊断 · {new Date(checkedAt).toLocaleString()}
            </p>
          ) : null}
          {contentStale ? (
            <p className="chapter-diagnosis-stale">正文已变更，建议重新诊断</p>
          ) : null}
        </div>
      </div>

      <label className="chapter-diagnosis-brake">
        <input
          type="checkbox"
          checked={slowBrake}
          onChange={(e) => onSlowBrakeChange(e.target.checked)}
          disabled={disabled || busy}
        />
        减速模式（放宽推进类规则）
      </label>

      <div className="chapter-diagnosis-actions">
        <BusyButton
          type="button"
          className="btn btn-primary"
          style={{ width: "100%" }}
          onClick={onRun}
          disabled={disabled || !hasContent}
          busy={runBusy || saveBusy}
          busyLabel={saveBusy ? "保存诊断中…" : "诊断中…"}
        >
          开始诊断
        </BusyButton>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          style={{ width: "100%" }}
          onClick={onFixErrors}
          disabled={disabled || !hasContent || counts.error === 0}
          busy={fixBusy}
          busyLabel="修复中…"
        >
          修复全部严重项
        </BusyButton>
        <button
          type="button"
          className="btn btn-ghost"
          style={{ width: "100%", fontSize: "0.75rem" }}
          disabled={disabled || issues.length === 0}
          onClick={onFillRegenerate}
        >
          将建议填入重生成意见
        </button>
      </div>

      {phase !== "idle" && phase !== "completed" && phase !== "failed" ? (
        <ul className="chapter-diagnosis-progress">
          {phaseSteps.map((step, idx) => {
            const done = activeIdx > idx;
            const current = phase === step.key;
            return (
              <li
                key={step.key}
                className={
                  done
                    ? "chapter-diagnosis-progress-item chapter-diagnosis-progress-item--done"
                    : current
                      ? "chapter-diagnosis-progress-item chapter-diagnosis-progress-item--active"
                      : "chapter-diagnosis-progress-item"
                }
              >
                {done ? "✓" : current ? "◐" : "○"} {step.label}
              </li>
            );
          })}
        </ul>
      ) : null}

      {autoFixed ? (
        <p className="chapter-diagnosis-autofix">本章已执行过自动诊断修复</p>
      ) : null}

      <DiagnosisInsightsView insights={insights} />

      {metrics && issues.length > 0 ? (
        <div className="chapter-diagnosis-metrics">
          <span>对话 {Math.round((metrics.dialogue_ratio || 0) * 100)}%</span>
          <span>冲突信号 {metrics.conflict_hits || 0}</span>
          <span>爽点 {metrics.shuangdian_hits || 0}</span>
          <span>钩子 {metrics.hook_hits || 0}</span>
        </div>
      ) : null}

      {issues.length === 0 && phase === "completed" ? (
        <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>暂无问题记录</p>
      ) : null}

      {issues.length > 0 ? (
        <ul className="chapter-diagnosis-issues">
          {issues.map((issue) => (
            <li
              key={issue.id}
              className={`chapter-diagnosis-issue chapter-diagnosis-issue--${issue.severity}`}
            >
              <div className="chapter-diagnosis-issue-head">
                <span
                  className="chapter-diagnosis-issue-severity"
                  style={{ color: severityColor(issue.severity) }}
                >
                  [{SEVERITY_LABEL[issue.severity] || issue.severity}]
                </span>
                <span className="chapter-diagnosis-issue-dim">
                  {DIMENSION_LABEL[issue.dimension] || issue.dimension}
                </span>
                <span className="chapter-diagnosis-issue-cat">
                  {CATEGORY_LABEL[issue.category] || issue.category}
                </span>
              </div>
              <div className="chapter-diagnosis-issue-msg">{issue.message}</div>
              {issue.suggestion ? (
                <div className="chapter-diagnosis-issue-hint">建议：{issue.suggestion}</div>
              ) : null}
              {issue.span_hint ? (
                <div className="chapter-diagnosis-issue-hint">片段：{issue.span_hint}</div>
              ) : null}
              {onFixIssue && issue.fixable !== false ? (
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ marginTop: "0.35rem", fontSize: "0.68rem", padding: "0.2rem 0.5rem" }}
                  disabled={disabled || fixPreviewIssueId === issue.id}
                  onClick={() => onFixIssue(issue.id)}
                >
                  {fixPreviewIssueId === issue.id ? "生成预览中…" : "局部修复"}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
