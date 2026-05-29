"use client";

import { useState } from "react";
import type { ConsistencyGateReport, NarrativeStateOverview } from "@webnovel/shared";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { api } from "@/lib/api";

type Props = {
  bookId: string;
  chapterId: string;
  content: string;
};

type ContinuityCheckResult = {
  report_id: string;
  snapshot_id: string;
  status: string;
  issues: unknown[];
  summary: string;
};

function issueMessage(issue: unknown) {
  if (!issue || typeof issue !== "object") return String(issue || "");
  const row = issue as { message?: string; category?: string; suggestion?: string };
  return row.message || row.category || row.suggestion || "发现连续性风险";
}

export function ContinuityPanel({ bookId, chapterId, content }: Props) {
  const action = useActionFeedback();
  const [overview, setOverview] = useState<NarrativeStateOverview | null>(null);
  const [report, setReport] = useState<ConsistencyGateReport | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const busy = action.status?.phase === "loading" || Boolean(active);
  const issues = Array.isArray(report?.report_data?.issues) ? report.report_data.issues : [];

  const loadOverview = async () => {
    setActive("overview");
    await action.run(
      "正在读取章节连续性上下文...",
      async () => {
        const data = await api.get<NarrativeStateOverview>(`/books/${bookId}/narrative-state?chapter_id=${chapterId}`);
        setOverview(data);
        if (data.latest_consistency_report) setReport(data.latest_consistency_report);
        return "章节连续性上下文已更新";
      }
    );
    setActive(null);
  };

  const runCheck = async () => {
    setActive("check");
    await action.run(
      "正在执行一致性检查...",
      async () => {
        const data = await api.post<ContinuityCheckResult>(`/authoring/chapters/${chapterId}/continuity`);
        setReport({
          id: data.report_id,
          book_id: bookId,
          chapter_id: chapterId,
          chapter_order: 0,
          report_data: { issues: data.issues, summary: data.summary },
          status: data.status,
          source: "authoring",
          created_at: "",
        });
        return data.summary;
      }
    );
    setActive(null);
  };

  const rebuildContext = async () => {
    setActive("rebuild");
    await action.run(
      "正在自动重算上下文...",
      async () => {
        await api.post(`/books/${bookId}/narrative-state/rebuild`);
        await loadOverview();
        return "上下文已重算";
      }
    );
    setActive(null);
  };

  return (
    <div className="continuity-panel">
      <ActionStatusBar status={action.status} onDismiss={action.clear} />
      <div className="diagnosis-hero-card">
        <div>
          <p className="panel-kicker">一致性检查</p>
          <h3 className="panel-title">检查前后文、人物、伏笔和时间线是否断裂</h3>
          <p className="panel-subtitle">内部会重用叙事状态、章节计划和生成后校验，但这里只展示创作者需要处理的冲突。</p>
        </div>
        <div className="continuity-actions">
          <BusyButton className="btn btn-primary" disabled={!content.trim() || busy} busy={active === "check"} busyLabel="检查中..." onClick={runCheck}>
            开始检查
          </BusyButton>
          <BusyButton className="btn btn-ghost" disabled={busy} busy={active === "overview"} busyLabel="读取中..." onClick={loadOverview}>
            读取上下文
          </BusyButton>
        </div>
      </div>

      {report ? (
        <section className={`continuity-status is-${report.status}`}>
          <strong>{report.status === "blocking" ? "这一章和前文存在冲突" : "当前连续性可继续推进"}</strong>
          <p>{report.status === "blocking" ? "建议先处理下列冲突，或让系统自动重算上下文后再生成。" : "人物、伏笔和章节计划没有发现阻断项。"}</p>
        </section>
      ) : null}

      {issues.length ? (
        <section className="diagnosis-section">
          <h4>冲突点</h4>
          <ul className="diagnosis-issue-list">
            {issues.map((issue, idx) => (
              <li key={idx} className="diagnosis-issue is-error">
                <span>需确认</span>
                <strong>{issueMessage(issue)}</strong>
              </li>
            ))}
          </ul>
          <BusyButton className="btn btn-ghost" disabled={busy} busy={active === "rebuild"} busyLabel="重算中..." onClick={rebuildContext}>
            自动重算上下文
          </BusyButton>
        </section>
      ) : null}

      {overview ? (
        <section className="diagnosis-section">
          <h4>章节连续性卡</h4>
          <div className="continuity-grid">
            <div>
              <span>人物状态</span>
              <strong>{overview.character_machines.length}</strong>
            </div>
            <div>
              <span>关系状态</span>
              <strong>{overview.relationship_states.length}</strong>
            </div>
            <div>
              <span>剧情弧</span>
              <strong>{overview.arc_states.length}</strong>
            </div>
            <div>
              <span>最近事件</span>
              <strong>{overview.recent_events.length}</strong>
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
}
