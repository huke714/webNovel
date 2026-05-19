"use client";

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
  milestones?: string[];
  closing_hook?: string;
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
  chapterSlotCount: number;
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

export function OutlinePlanPanel({
  bookId,
  plan,
  onPlanChange,
  chapterCount,
  userFeedback,
  chapterSlotCount,
  disabled,
  activeBtn,
  runBtn,
  onAfterAction,
}: Props) {
  const countValid = Number.isFinite(chapterCount) && chapterCount >= 5 && chapterCount <= 300;
  const target = plan?.target_chapter_count ?? chapterCount;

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
        return `已拆分 ${built.steps.length} 个阶段，可到「写作」页逐章创作`;
      }
    );
  };

  const ensureSlots = () => {
    if (!countValid && !plan) {
      throw new Error("请先填写目标章节数或拆分阶段计划");
    }
    const n = plan?.target_chapter_count ?? chapterCount;
    const msg =
      chapterSlotCount > 0
        ? `将补齐至共 ${n} 章占位（已有 ${chapterSlotCount} 章）。占位章无 AI 目录，标题可在下方编辑。继续？`
        : `将创建 ${n} 章占位（仅序号，无 AI 目录）。继续？`;
    if (!confirm(msg)) return;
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
        <span style={{ fontSize: "0.85rem", fontWeight: 600, color: "var(--accent)" }}>阶段规划</span>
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
        <BusyButton
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: "0.8rem", padding: "0.35rem 0.65rem" }}
          busy={activeBtn === "outline-ensure-slots"}
          busyLabel="创建中…"
          disabled={disabled || (!countValid && !plan)}
          onClick={() => ensureSlots()}
        >
          {chapterSlotCount >= target ? "章节已满" : "创建章节占位"}
        </BusyButton>
        {plan ? (
          <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
            全书 {plan.target_chapter_count} 章 · {plan.steps.length} 个阶段
          </span>
        ) : null}
      </div>

      {plan ? (
        <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          {plan.steps.map((step) => (
            <li
              key={step.index}
              style={{
                padding: "0.5rem 0.6rem",
                borderRadius: 6,
                border: "1px solid var(--border)",
                background: "rgba(0,0,0,0.12)",
              }}
            >
              <span style={{ fontWeight: 700, fontSize: "0.85rem", color: "var(--accent)", marginRight: "0.35rem" }}>
                阶段 {step.index}
              </span>
              <strong style={{ fontSize: "0.82rem" }}>
                第 {step.start}–{step.end} 章
              </strong>
              <span style={{ color: "var(--muted)", marginLeft: "0.35rem", fontSize: "0.78rem" }}>
                ({step.chapter_count} 章)
              </span>
              <span style={{ display: "block", fontSize: "0.78rem", color: "var(--muted)", marginTop: "0.15rem" }}>
                {step.theme}
              </span>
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
          ))}
        </ol>
      ) : (
        <p style={{ fontSize: "0.75rem", color: "var(--muted)", margin: 0 }}>
          填写章节数后拆分阶段（仅规划节奏与情节点，不生成 AI 目录）。再点「创建章节占位」，到「写作」页逐章写正文、后定标题。
        </p>
      )}
    </div>
  );
}