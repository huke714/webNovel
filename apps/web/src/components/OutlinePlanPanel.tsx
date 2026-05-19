"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { BusyButton } from "@/components/ActionStatus";

export type OutlinePlanStep = {
  index: number;
  start: number;
  end: number;
  theme: string;
  chapter_count: number;
  status: string;
  generated_at?: string | null;
};

export type OutlinePlan = {
  target_chapter_count: number;
  extra_feedback: string;
  steps: OutlinePlanStep[];
  max_generated_order: number;
  foreshadowings_count?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
};

type Props = {
  bookId: string;
  plan: OutlinePlan | null;
  onPlanChange: (plan: OutlinePlan | null) => void;
  chapterCount: number;
  userFeedback: string;
  disabled?: boolean;
  activeBtn: string | null;
  runBtn: (
    key: string,
    loadingMessage: string,
    fn: () => Promise<string | void>,
    successMessage?: string
  ) => Promise<boolean | void>;
  onAfterAction: () => void | Promise<void>;
  hasArcLines: boolean;
};

export function OutlinePlanPanel({
  bookId,
  plan,
  onPlanChange,
  chapterCount,
  userFeedback,
  disabled,
  activeBtn,
  runBtn,
  onAfterAction,
  hasArcLines,
}: Props) {
  const [preservePriorChapters, setPreservePriorChapters] = useState(true);

  const buildPlan = () =>
    runBtn(
      "outline-plan-build",
      "正在解析分阶段规划…",
      async () => {
        const feedback = userFeedback.trim();
        if (!feedback) throw new Error("请先填写分阶段规划");
        const built = await api.post<OutlinePlan>(`/books/${bookId}/outline/plan/build`, {
          chapter_count: chapterCount,
          user_feedback: feedback,
        });
        onPlanChange(built);
        return `已创建 ${built.steps.length} 个阶段的生成计划`;
      }
    );

  const generateStep = (stepIndex: number, step: OutlinePlanStep) => {
    const regen = step.status === "done";
    const priorEnd = step.start - 1;
    const hasPrior = priorEnd > 0;
    const laterSteps = plan?.steps.filter((s) => s.start > step.end) ?? [];
    const hasLater = laterSteps.some((s) => s.status === "done");

    let msg: string;
    if (preservePriorChapters) {
      msg = regen
        ? `将重新生成阶段 ${stepIndex}（第 ${step.start}–${step.end} 章）。`
        : `将生成阶段 ${stepIndex}：第 ${step.start}–${step.end} 章（${step.theme}）。`;
      if (hasPrior) {
        msg += `\n\n将保留前序第 1–${priorEnd} 章大纲与正文。`;
      }
      if (hasLater) {
        msg += `\n已生成的后续阶段（第 ${step.end + 1} 章起）也将保留。`;
      }
      msg += "\n\n仅替换本阶段范围内的章节目录。继续？";
    } else {
      msg = regen
        ? `将重新生成阶段 ${stepIndex}（第 ${step.start}–${step.end} 章），并删除第 ${step.start} 章至全书末尾的全部大纲。`
        : `将生成阶段 ${stepIndex}：第 ${step.start}–${step.end} 章。`;
      if (stepIndex === 1) {
        msg += "\n阶段 1 未勾选保留时将清空全书现有大纲。";
      } else if (hasPrior) {
        msg += `\n前序第 1–${priorEnd} 章仍会保留。`;
      }
      msg += "\n\n继续？";
    }
    if (!confirm(msg)) return;
    void runBtn(
      `outline-plan-step-${stepIndex}`,
      `正在 AI 生成第 ${step.start}–${step.end} 章大纲（约 ${step.chapter_count} 章，请勿关闭页面）…`,
      async () => {
        const res = await api.post<{
          message: string;
          all_steps_done: boolean;
          foreshadowings_count: number;
          plan: OutlinePlan | null;
        }>(`/books/${bookId}/outline/plan/steps/${stepIndex}/generate`, {
          preserve_prior_chapters: preservePriorChapters,
        });
        if (res.plan) onPlanChange(res.plan);
        await onAfterAction();
        let text = res.message;
        if (res.all_steps_done) {
          text += "；全书阶段已完成";
          if (res.foreshadowings_count > 0) {
            text += `，已规划 ${res.foreshadowings_count} 条伏笔`;
          }
        }
        return text;
      }
    );
  };

  if (!hasArcLines && !plan) {
    return (
      <p style={{ fontSize: "0.75rem", color: "var(--muted)", margin: "0 0 0.75rem" }}>
        填写多行「起始~末章：主题」后，可解析为分阶段计划，按阶段单独生成以避免一次性请求超时。
      </p>
    );
  }

  return (
    <div
      className="outline-plan-panel"
      style={{
        marginBottom: "1rem",
        padding: "0.75rem",
        borderRadius: 8,
        border: "1px solid rgba(201, 162, 39, 0.35)",
        background: "rgba(201, 162, 39, 0.06)",
      }}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          gap: "0.5rem",
          marginBottom: plan ? "0.75rem" : 0,
        }}
      >
        <span style={{ fontSize: "0.85rem", fontWeight: 600, color: "var(--accent)" }}>
          分阶段生成计划
        </span>
        <BusyButton
          type="button"
          className="btn btn-primary"
          style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
          busy={activeBtn === "outline-plan-build"}
          busyLabel="解析中…"
          disabled={disabled || !userFeedback.trim()}
          onClick={() => void buildPlan()}
        >
          {plan ? "重新解析计划" : "解析生成计划"}
        </BusyButton>
        {plan ? (
          <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
            全书 {plan.target_chapter_count} 章 · 已生成至第 {plan.max_generated_order} 章
          </span>
        ) : null}
      </div>

      {plan ? (
        <>
          <label
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: "0.45rem",
              marginBottom: "0.75rem",
              fontSize: "0.78rem",
              color: "var(--muted)",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={preservePriorChapters}
              onChange={(e) => setPreservePriorChapters(e.target.checked)}
              disabled={disabled}
              style={{ marginTop: "0.15rem" }}
            />
            <span>
              <strong style={{ color: "var(--text)" }}>保留本阶段前序章节</strong>
              （仅替换当前阶段第 N–M 章目录；保留更早章节，且默认保留后续已生成阶段）
            </span>
          </label>
          <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          {plan.steps.map((step) => {
            const done = step.status === "done";
            const busy = activeBtn === `outline-plan-step-${step.index}`;
            const canRun =
              step.index === 1 ||
              plan.max_generated_order >= step.start - 1 ||
              plan.steps.slice(0, step.index - 1).every((s) => s.status === "done");
            return (
              <li
                key={step.index}
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  gap: "0.5rem",
                  padding: "0.5rem 0.6rem",
                  borderRadius: 6,
                  border: `1px solid ${done ? "rgba(80, 180, 120, 0.35)" : "var(--border)"}`,
                  background: done ? "rgba(80, 180, 120, 0.06)" : "rgba(0,0,0,0.15)",
                }}
              >
                <span
                  style={{
                    fontWeight: 700,
                    fontSize: "0.85rem",
                    minWidth: "1.5rem",
                    color: done ? "var(--success)" : "var(--accent)",
                  }}
                >
                  {step.index}
                </span>
                <span style={{ flex: "1 1 12rem", fontSize: "0.82rem" }}>
                  <strong>
                    第 {step.start}–{step.end} 章
                  </strong>
                  <span style={{ color: "var(--muted)", marginLeft: "0.35rem" }}>({step.chapter_count} 章)</span>
                  <span style={{ display: "block", fontSize: "0.78rem", color: "var(--muted)", marginTop: "0.15rem" }}>
                    梗概：{step.theme}
                  </span>
                  <span style={{ display: "block", fontSize: "0.72rem", color: "var(--muted)", marginTop: "0.1rem" }}>
                    生成时启用局部隔离：仅按本阶段梗概展开，不提前写入后续阶段剧情
                  </span>
                </span>
                <span
                  style={{
                    fontSize: "0.7rem",
                    color: done ? "var(--success)" : "var(--muted)",
                  }}
                >
                  {done ? "已完成" : "待生成"}
                </span>
                <BusyButton
                  type="button"
                  className={done ? "btn btn-ghost" : "btn btn-primary"}
                  style={{ fontSize: "0.75rem", padding: "0.25rem 0.55rem" }}
                  busy={busy}
                  busyLabel="生成中…"
                  disabled={disabled || !canRun}
                  title={
                    canRun
                      ? undefined
                      : `请先完成阶段 ${step.index - 1}`
                  }
                  onClick={() => generateStep(step.index, step)}
                >
                  {done ? "重新生成本阶段" : "生成本阶段"}
                </BusyButton>
              </li>
            );
          })}
          </ol>
        </>
      ) : (
        <p style={{ fontSize: "0.75rem", color: "var(--muted)", margin: 0 }}>
          已检测到分阶段规划格式。点击「解析生成计划」后，再逐阶段点击「生成本阶段」，无需一次性生成全书。
        </p>
      )}
    </div>
  );
}
