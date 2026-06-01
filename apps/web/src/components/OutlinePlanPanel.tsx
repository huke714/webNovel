"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { BusyButton } from "@/components/ActionStatus";
import { useConfirm } from "@/components/ConfirmProvider";
import type {
  OutlineGenerateOut,
  OutlinePlanOut as OutlinePlan,
  OutlinePlanStepGenerateOut,
  OutlinePlanStepOut as OutlinePlanStep,
} from "@webnovel/shared";

export type { OutlinePlan, OutlinePlanStep };

export type OutlineGenerateMode = "full" | "staged";

const MODE_STORAGE_PREFIX = "outline-gen-mode:";

type Props = {
  bookId: string;
  plan: OutlinePlan | null;
  onPlanChange: (plan: OutlinePlan | null) => void;
  chapterCount: number;
  userFeedback: string;
  chapterSlotCount: number;
  writtenChapterCount?: number;
  disabled?: boolean;
  activeBtn: string | null;
  runBtn: (
    key: string,
    loadingMessage: string,
    fn: () => Promise<string | void>,
    successMessage?: string
  ) => Promise<boolean | void>;
  onAfterAction: () => void | Promise<void>;
};

function stepStatusLabel(status: string): string {
  if (status === "done") return "已生成";
  return "待生成";
}

export function OutlinePlanPanel({
  bookId,
  plan,
  onPlanChange,
  chapterCount,
  userFeedback,
  chapterSlotCount,
  writtenChapterCount = 0,
  disabled,
  activeBtn,
  runBtn,
  onAfterAction,
}: Props) {
  const confirm = useConfirm();
  const countValid = Number.isFinite(chapterCount) && chapterCount >= 5 && chapterCount <= 300;
  const target = plan?.target_chapter_count ?? chapterCount;

  const [mode, setMode] = useState<OutlineGenerateMode>("staged");

  useEffect(() => {
    try {
      const stored = localStorage.getItem(`${MODE_STORAGE_PREFIX}${bookId}`);
      if (stored === "full" || stored === "staged") setMode(stored);
    } catch {
      /* ignore */
    }
  }, [bookId]);

  const selectMode = useCallback(
    (next: OutlineGenerateMode) => {
      setMode(next);
      try {
        localStorage.setItem(`${MODE_STORAGE_PREFIX}${bookId}`, next);
      } catch {
        /* ignore */
      }
    },
    [bookId]
  );

  const confirmReplaceOutline = async (): Promise<boolean> => {
    if (chapterSlotCount <= 1 && writtenChapterCount === 0) return true;
    const parts: string[] = [];
    if (chapterSlotCount > 0) parts.push(`当前共有 ${chapterSlotCount} 章目录`);
    if (writtenChapterCount > 0) parts.push(`其中 ${writtenChapterCount} 章已有正文`);
    return confirm({
      title: "重建全书大纲",
      message: `${parts.join("，")}。\n\n生成将清空现有分卷与章节后重建大纲（已写正文会丢失）。确定继续？`,
      confirmText: "继续重建",
      tone: "danger",
    });
  };

  const generateFullOutline = async () => {
    if (!countValid) {
      throw new Error("请先在上方填写目标章节数（5–300）");
    }
    if (!(await confirmReplaceOutline())) return;
    return runBtn(
      "outline-generate-full",
      `正在一次性 AI 生成全书 ${chapterCount} 章大纲（可能需数分钟）…`,
      async () => {
        const res = await api.post<OutlineGenerateOut>(`/books/${bookId}/outline/generate`, {
          replace: true,
          chapter_count: chapterCount,
          user_feedback: userFeedback.trim(),
        });
        await onAfterAction();
        return res.message || `已生成 ${res.chapter_count} 章大纲`;
      }
    );
  };

  const buildPlan = () => {
    if (!countValid) {
      throw new Error("请先在上方填写目标章节数（5–300）");
    }
    return runBtn(
      "outline-plan-build",
      `正在根据世界观拆分 ${chapterCount} 章的阶段计划…`,
      async () => {
        const built = await api.post<OutlinePlan>(`/books/${bookId}/outline/plan/build`, {
          chapter_count: chapterCount,
          user_feedback: userFeedback.trim(),
        });
        onPlanChange(built);
        return `已拆分 ${built.steps.length} 个阶段，请逐阶段或一键生成各章大纲`;
      }
    );
  };

  const generatePlanStep = async (stepIndex: number, regenerate = false) => {
    if (!plan) {
      throw new Error("请先「AI 拆分阶段计划」");
    }
    const step = plan.steps.find((s) => s.index === stepIndex);
    if (!step) return;
    if (
      regenerate &&
      !(await confirm({
        title: "重新生成阶段大纲",
        message: `将重新生成阶段 ${stepIndex}（第 ${step.start}–${step.end} 章），本阶段现有大纲会被替换。继续？`,
        confirmText: "重新生成",
        tone: "danger",
      }))
    ) {
      return;
    }
    const key = `outline-plan-step-${stepIndex}`;
    return runBtn(
      key,
      `正在生成阶段 ${stepIndex}（第 ${step.start}–${step.end} 章）大纲…`,
      async () => {
        const res = await api.post<OutlinePlanStepGenerateOut>(
          `/books/${bookId}/outline/plan/steps/${stepIndex}/generate`,
          { preserve_prior_chapters: true }
        );
        if (res.plan) onPlanChange(res.plan);
        await onAfterAction();
        let msg = res.message;
        if (res.all_steps_done && (res.foreshadowings_count ?? 0) > 0) {
          msg += `；全书伏笔 ${res.foreshadowings_count} 条已更新`;
        }
        return msg;
      }
    );
  };

  const generateAllPlanSteps = async () => {
    if (!plan?.steps.length) {
      throw new Error("请先「AI 拆分阶段计划」");
    }
    const pending = plan.steps.filter((s) => s.status !== "done");
    if (!pending.length) {
      throw new Error("各阶段大纲均已生成");
    }
    if (chapterSlotCount > 0 || writtenChapterCount > 0) {
      const onlyLater = pending.every((s) => s.start > 1);
      if (!onlyLater && !(await confirmReplaceOutline())) return;
    }
    void runBtn(
      "outline-plan-all",
      `正在按顺序生成 ${pending.length} 个阶段的大纲…`,
      async () => {
        let lastMsg = "";
        for (const step of pending) {
          const res = await api.post<OutlinePlanStepGenerateOut>(
            `/books/${bookId}/outline/plan/steps/${step.index}/generate`,
            { preserve_prior_chapters: true }
          );
          if (res.plan) onPlanChange(res.plan);
          lastMsg = res.message;
        }
        await onAfterAction();
        return lastMsg || "全部阶段大纲已生成";
      }
    );
  };

  const ensureSlots = async () => {
    if (!countValid && !plan) {
      throw new Error("请先填写目标章节数或拆分阶段计划");
    }
    const n = plan?.target_chapter_count ?? chapterCount;
    const msg =
      chapterSlotCount > 0
        ? `将补齐至共 ${n} 章占位（已有 ${chapterSlotCount} 章）。占位章无 AI 目录，标题可在下方编辑。继续？`
        : `将创建 ${n} 章占位（仅序号，无 AI 目录）。继续？`;
    if (
      !(await confirm({
        title: "创建章节占位",
        message: msg,
        confirmText: "继续创建",
      }))
    ) return;
    void runBtn(
      "outline-ensure-slots",
      `正在创建第 1–${n} 章占位…`,
      async () => {
        const res = await api.post<{ chapter_count: number; created: number }>(
          `/books/${bookId}/outline/chapters/ensure-slots`,
          { chapter_count: n }
        );
        await onAfterAction();
        if (res.created > 0) {
          return `已补齐至 ${res.chapter_count} 章（新增 ${res.created} 章）`;
        }
        return `已有 ${res.chapter_count} 章，无需新增`;
      }
    );
  };

  const pendingStepCount = plan?.steps.filter((s) => s.status !== "done").length ?? 0;
  const allStepsDone = plan ? pendingStepCount === 0 && plan.steps.length > 0 : false;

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
      <fieldset
        className="outline-mode-fieldset"
        style={{ border: "none", margin: "0 0 0.75rem", padding: 0 }}
        disabled={disabled}
      >
        <legend style={{ fontSize: "0.85rem", fontWeight: 600, color: "var(--accent)", marginBottom: "0.4rem" }}>
          大纲生成模式
        </legend>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
          <label
            className={`outline-mode-option${mode === "full" ? " is-active" : ""}`}
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: "0.35rem",
              padding: "0.45rem 0.6rem",
              borderRadius: 6,
              border: `1px solid ${mode === "full" ? "var(--accent)" : "var(--border)"}`,
              background: mode === "full" ? "rgba(201, 162, 39, 0.12)" : "transparent",
              cursor: disabled ? "not-allowed" : "pointer",
              flex: "1 1 200px",
              maxWidth: 360,
            }}
          >
            <input
              type="radio"
              name={`outline-mode-${bookId}`}
              checked={mode === "full"}
              onChange={() => selectMode("full")}
              disabled={disabled}
              style={{ marginTop: "0.2rem" }}
            />
            <span>
              <strong style={{ fontSize: "0.82rem" }}>全书一次性</strong>
              <span style={{ display: "block", fontSize: "0.72rem", color: "var(--muted)", marginTop: "0.1rem" }}>
                单次调用 AI 生成全书目录与推进卡，适合短篇或快速起盘（约 5–80 章更稳）
              </span>
            </span>
          </label>
          <label
            className={`outline-mode-option${mode === "staged" ? " is-active" : ""}`}
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: "0.35rem",
              padding: "0.45rem 0.6rem",
              borderRadius: 6,
              border: `1px solid ${mode === "staged" ? "var(--accent)" : "var(--border)"}`,
              background: mode === "staged" ? "rgba(201, 162, 39, 0.12)" : "transparent",
              cursor: disabled ? "not-allowed" : "pointer",
              flex: "1 1 200px",
              maxWidth: 360,
            }}
          >
            <input
              type="radio"
              name={`outline-mode-${bookId}`}
              checked={mode === "staged"}
              onChange={() => selectMode("staged")}
              disabled={disabled}
              style={{ marginTop: "0.2rem" }}
            />
            <span>
              <strong style={{ fontSize: "0.82rem" }}>分阶段生成</strong>
              <span style={{ display: "block", fontSize: "0.72rem", color: "var(--muted)", marginTop: "0.1rem" }}>
                先拆分阶段再逐段生成，降低超时风险，适合长篇（可上百章）
              </span>
            </span>
          </label>
        </div>
      </fieldset>

      {mode === "full" ? (
        <>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0.5rem" }}>
            <BusyButton
              type="button"
              className="btn btn-primary"
              style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
              busy={activeBtn === "outline-generate-full"}
              busyLabel="生成中…"
              disabled={disabled || !countValid}
              onClick={() => void generateFullOutline()}
            >
              AI 生成全书大纲
            </BusyButton>
            <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
              将生成 {countValid ? chapterCount : "—"} 章目录、推进卡与伏笔规划
            </span>
          </div>
          <p style={{ fontSize: "0.75rem", color: "var(--muted)", margin: "0.5rem 0 0" }}>
            生成前会清空现有章节结构。若需保留已写正文，请改用「分阶段生成」并从指定阶段起生成。
          </p>
        </>
      ) : (
        <>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: "0.5rem",
              marginBottom: plan ? "0.75rem" : 0,
            }}
          >
            <BusyButton
              type="button"
              className="btn btn-primary"
              style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
              busy={activeBtn === "outline-plan-build"}
              busyLabel="拆分中…"
              disabled={disabled || !countValid}
              onClick={() => void buildPlan()}
            >
              {plan ? "重新拆分阶段" : "AI 拆分阶段计划"}
            </BusyButton>
            {plan && pendingStepCount > 0 ? (
              <BusyButton
                type="button"
                className="btn btn-primary"
                style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
                busy={activeBtn === "outline-plan-all"}
                busyLabel="生成中…"
                disabled={disabled}
                onClick={() => void generateAllPlanSteps()}
              >
                生成全部阶段（{pendingStepCount}）
              </BusyButton>
            ) : null}
            <BusyButton
              type="button"
              className="btn btn-ghost"
              style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
              busy={activeBtn === "outline-ensure-slots"}
              busyLabel="创建中…"
              disabled={disabled || (!countValid && !plan)}
              onClick={() => void ensureSlots()}
            >
              {chapterSlotCount >= target ? "章节已满" : "仅创建占位（无 AI）"}
            </BusyButton>
            {plan ? (
              <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                全书 {plan.target_chapter_count} 章 · {plan.steps.length} 阶段
                {allStepsDone ? " · 大纲已完成" : pendingStepCount > 0 ? ` · 待生成 ${pendingStepCount} 阶段` : ""}
                {plan.foreshadowings_count != null && plan.foreshadowings_count > 0
                  ? ` · 伏笔 ${plan.foreshadowings_count} 条`
                  : ""}
              </span>
            ) : null}
          </div>

          {plan ? (
            <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: "0.5rem" }}>
              {plan.steps.map((step) => {
                const stepBusy = activeBtn === `outline-plan-step-${step.index}`;
                const isDone = step.status === "done";
                const prevDone =
                  step.index === 1 ||
                  plan.steps.filter((s) => s.index < step.index).every((s) => s.status === "done");
                const canGenerate = prevDone;
                return (
                  <li
                    key={step.index}
                    style={{
                      padding: "0.5rem 0.6rem",
                      borderRadius: 6,
                      border: "1px solid var(--border)",
                      background: "rgba(0,0,0,0.12)",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        alignItems: "center",
                        gap: "0.35rem 0.5rem",
                        marginBottom: "0.15rem",
                      }}
                    >
                      <span style={{ fontWeight: 700, fontSize: "0.85rem", color: "var(--accent)" }}>
                        阶段 {step.index}
                      </span>
                      <strong style={{ fontSize: "0.82rem" }}>
                        第 {step.start}–{step.end} 章
                      </strong>
                      <span style={{ color: "var(--muted)", fontSize: "0.78rem" }}>({step.chapter_count} 章)</span>
                      <span
                        style={{
                          fontSize: "0.72rem",
                          padding: "0.1rem 0.35rem",
                          borderRadius: 4,
                          background: isDone ? "rgba(46, 160, 67, 0.2)" : "rgba(201, 162, 39, 0.15)",
                          color: isDone ? "var(--success)" : "var(--warn)",
                        }}
                      >
                        {stepStatusLabel(step.status)}
                      </span>
                      <BusyButton
                        type="button"
                        className="btn btn-ghost"
                        style={{ fontSize: "0.75rem", padding: "0.2rem 0.45rem", marginLeft: "auto" }}
                        busy={stepBusy}
                        busyLabel="生成中…"
                        disabled={disabled || !canGenerate}
                        title={!canGenerate ? "请先完成上一阶段" : undefined}
                        onClick={() => void generatePlanStep(step.index, isDone)}
                      >
                        {isDone ? "重新生成" : "生成本阶段"}
                      </BusyButton>
                    </div>
                    <span style={{ display: "block", fontSize: "0.78rem", color: "var(--muted)" }}>{step.theme}</span>
                    {step.milestones && step.milestones.length > 0 ? (
                      <span style={{ display: "block", fontSize: "0.72rem", color: "var(--muted)", marginTop: "0.2rem" }}>
                        情节点：{step.milestones.join(" → ")}
                      </span>
                    ) : null}
                    {step.closing_hook ? (
                      <span style={{ display: "block", fontSize: "0.72rem", color: "var(--muted)", marginTop: "0.1rem" }}>
                        阶段收束：{step.closing_hook}
                      </span>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          ) : (
            <p style={{ fontSize: "0.75rem", color: "var(--muted)", margin: 0 }}>
              填写章节数后先拆分阶段，再逐阶段或一键生成各章大纲与推进卡；也可仅创建占位后手填卡片。
            </p>
          )}
        </>
      )}
    </div>
  );
}
