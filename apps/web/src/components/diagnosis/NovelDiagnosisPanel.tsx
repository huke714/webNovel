"use client";

import { useState } from "react";
import type { DiagnosisReportOut, PeerReviewReport, QualityReport } from "@webnovel/shared";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { api } from "@/lib/api";

type Props = {
  chapterId: string;
  content: string;
  onApplySuggestion?: (text: string) => void;
  onSelectIssue?: (message: string) => void;
};

type UnifiedDiagnosis = Pick<DiagnosisReportOut, "summary" | "score" | "issues" | "metrics">;

function severityLabel(severity: string) {
  if (severity === "error") return "必须修复";
  if (severity === "warning") return "建议优化";
  return "参考";
}

export function NovelDiagnosisPanel({ chapterId, content, onApplySuggestion, onSelectIssue }: Props) {
  const action = useActionFeedback();
  const [diagnosis, setDiagnosis] = useState<DiagnosisReportOut | null>(null);
  const [peerReview, setPeerReview] = useState<PeerReviewReport | null>(null);
  const [quality, setQuality] = useState<QualityReport | null>(null);
  const [active, setActive] = useState<string | null>(null);

  const hasContent = Boolean(content.trim());
  const busy = action.status?.phase === "loading" || Boolean(active);

  const runDiagnosis = async () => {
    setActive("diagnosis");
    await action.run(
      "正在进行 AI小说诊断...",
      async () => {
        const [diag, review, q] = await Promise.all([
          api.post<UnifiedDiagnosis>(`/authoring/chapters/${chapterId}/diagnosis`),
          api.post<PeerReviewReport>(`/chapters/${chapterId}/peer-review`, content.trim() ? { content } : {}),
          api.get<QualityReport>(`/chapters/${chapterId}/quality-report`).catch(() => null),
        ]);
        setDiagnosis({
          ...diag,
          chapter_id: chapterId,
          passed: diag.issues.length === 0,
          has_blocking: diag.issues.some((issue) => issue.severity === "error"),
          version: "authoring",
          auto_fixed: false,
          repair_attempts: 0,
          content: null,
        });
        setPeerReview(review);
        setQuality(q);
        return diag.summary || "AI小说诊断已完成";
      }
    );
    setActive(null);
  };

  const fixBlocking = async () => {
    setActive("fix");
    await action.run(
      "正在根据诊断建议修复严重问题...",
      async () => {
        const report = await api.post<DiagnosisReportOut>(`/chapters/${chapterId}/diagnosis/fix`, {
          severity_filter: "error",
          auto_apply: true,
        });
        setDiagnosis(report);
        if (report.content) onApplySuggestion?.(report.content);
        return report.summary || "严重问题已处理";
      }
    );
    setActive(null);
  };

  const suggestions = [
    ...(diagnosis?.issues || []).map((issue) => issue.suggestion || issue.message).filter(Boolean),
    ...(peerReview?.merged_suggestions || []),
    ...(quality?.suggestions || []),
  ].filter((item, idx, arr) => item && arr.indexOf(item) === idx);

  const blockingCount = (diagnosis?.issues || []).filter((issue) => issue.severity === "error").length;

  return (
    <div className="novel-diagnosis-panel">
      <ActionStatusBar status={action.status} onDismiss={action.clear} />
      <div className="diagnosis-hero-card">
        <div>
          <p className="panel-kicker">AI小说诊断</p>
          <h3 className="panel-title">把评审、质量和节奏合成一份改稿建议</h3>
          <p className="panel-subtitle">系统会综合正文质量、人物与伏笔连续性、节奏爽点和长期风险，不再展示模型评审细节。</p>
        </div>
        <BusyButton className="btn btn-primary" disabled={!hasContent || busy} busy={active === "diagnosis"} busyLabel="诊断中..." onClick={runDiagnosis}>
          开始诊断
        </BusyButton>
      </div>

      {!hasContent ? <p className="panel-subtitle">请先写入正文，再运行 AI小说诊断。</p> : null}

      {diagnosis ? (
        <section className="diagnosis-summary-card">
          <div className="diagnosis-score">{Math.round(diagnosis.score)}</div>
          <div>
            <strong>{diagnosis.passed ? "整体可继续写" : "建议先处理关键问题"}</strong>
            <p>{diagnosis.summary}</p>
            <small>
              {blockingCount} 个必须修复 · {(diagnosis.issues || []).length - blockingCount} 个建议优化
            </small>
          </div>
        </section>
      ) : null}

      {diagnosis?.issues.length ? (
        <section className="diagnosis-section">
          <h4>正文问题</h4>
          <ul className="diagnosis-issue-list">
            {diagnosis.issues.map((issue) => (
              <li key={issue.id} className={`diagnosis-issue is-${issue.severity}`}>
                <button
                  type="button"
                  className="diagnosis-issue__body"
                  onClick={() => onSelectIssue?.(issue.message)}
                  title="在正文中定位相关问题"
                >
                  <span>{severityLabel(issue.severity)}</span>
                  <strong>{issue.message}</strong>
                  {issue.suggestion ? <p>{issue.suggestion}</p> : null}
                </button>
              </li>
            ))}
          </ul>
          <BusyButton className="btn btn-ghost" disabled={busy || blockingCount === 0} busy={active === "fix"} busyLabel="修复中..." onClick={fixBlocking}>
            修复全部严重项
          </BusyButton>
        </section>
      ) : null}

      {suggestions.length ? (
        <section className="diagnosis-section">
          <h4>可采纳建议</h4>
          <ul className="diagnosis-suggestion-list">
            {suggestions.slice(0, 12).map((suggestion) => (
              <li key={suggestion}>{suggestion}</li>
            ))}
          </ul>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => onApplySuggestion?.(`按 AI小说诊断修改本章：\n${suggestions.slice(0, 8).join("\n")}`)}
          >
            填入 AI副驾驶
          </button>
        </section>
      ) : null}
    </div>
  );
}
