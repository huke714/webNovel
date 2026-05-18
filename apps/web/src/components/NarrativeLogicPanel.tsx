"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";

type NarrativeLogic = {
  studied: boolean;
  studied_at?: string | null;
  logic: {
    genre_positioning?: string;
    core_logic?: {
      central_conflict?: string;
      premise_chain?: string[];
      escalation_ladder?: string[];
      payoff_rhythm?: string;
    };
    world_logic_principles?: string[];
    outline_logic_principles?: string[];
    craft_principles?: string[];
    emotional_core?: {
      reader_hook?: string;
      theme_undercurrent?: string;
      touchstone_moments?: string[];
    };
    pitfalls?: string[];
  };
};

type Props = {
  bookId: string;
  onStudied?: () => void;
};

export function NarrativeLogicPanel({ bookId, onStudied }: Props) {
  const [data, setData] = useState<NarrativeLogic | null>(null);
  const [loading, setLoading] = useState(true);
  const action = useActionFeedback();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await api.get<NarrativeLogic>(`/books/${bookId}/narrative-logic`);
      setData(r);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [bookId]);

  useEffect(() => {
    void load();
  }, [load]);

  const study = async (force: boolean) => {
    await action.run(
      force ? "正在重新学习参考作品并更新逻辑观…" : "正在根据梗概学习同类佳作、建立叙事逻辑观…",
      async () => {
        const r = await api.post<NarrativeLogic>(
          `/books/${bookId}/narrative-logic/study${force ? "?force=true" : ""}`
        );
        setData(r);
        onStudied?.();
        return "叙事逻辑观已建立，可继续生成世界观与大纲";
      }
    );
  };

  const logic = data?.logic;
  const core = logic?.core_logic;

  return (
    <>
      <ActionStatusBar status={action.status} onDismiss={action.clear} />
      <div className="card" style={{ marginBottom: "1rem" }}>
        <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem", color: "var(--accent)" }}>叙事逻辑观</h3>
        <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginBottom: "0.75rem" }}>
          生成世界观与大纲前，AI 会借鉴同类佳作的结构与情感逻辑，建立「深入人心、反堆砌、反套路」的叙事逻辑观，再展开设定与分章。
        </p>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.75rem" }}>
          <BusyButton
            className="btn btn-primary"
            busy={action.status?.phase === "loading"}
            busyLabel="学习中…"
            disabled={action.status?.phase === "loading"}
            onClick={() => study(false)}
          >
            {data?.studied ? "已建立 · 重新学习" : "学习参考 · 建立逻辑观"}
          </BusyButton>
          {data?.studied && (
            <BusyButton
              className="btn btn-ghost"
              busy={action.status?.phase === "loading"}
              busyLabel="学习中…"
              disabled={action.status?.phase === "loading"}
              onClick={() => study(true)}
            >
              强制刷新
            </BusyButton>
          )}
        </div>
        {loading && <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>加载中…</p>}
        {!loading && !data?.studied && (
          <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
            尚未建立。点击上方按钮，或直接生成世界观/大纲（将自动学习）。
          </p>
        )}
        {data?.studied && logic && (
          <div style={{ fontSize: "0.85rem", lineHeight: 1.7 }}>
            {logic.genre_positioning && (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>定位：</strong>
                {logic.genre_positioning}
              </p>
            )}
            {core?.central_conflict && (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>核心矛盾：</strong>
                {core.central_conflict}
              </p>
            )}
            {core?.premise_chain?.length ? (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>因果链：</strong>
                {core.premise_chain.join(" → ")}
              </p>
            ) : null}
            {core?.escalation_ladder?.length ? (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>矛盾升级：</strong>
                {core.escalation_ladder.join("；")}
              </p>
            ) : null}
            {core?.payoff_rhythm && (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>爽点节奏：</strong>
                {core.payoff_rhythm}
              </p>
            )}
            {logic.emotional_core?.reader_hook && (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>情感抓手：</strong>
                {logic.emotional_core.reader_hook}
              </p>
            )}
            {logic.emotional_core?.theme_undercurrent && (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>情感底色：</strong>
                {logic.emotional_core.theme_undercurrent}
              </p>
            )}
            {logic.craft_principles?.length ? (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>写作原则：</strong>
                {logic.craft_principles.join("；")}
              </p>
            ) : null}
            {logic.world_logic_principles?.length ? (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>世界逻辑：</strong>
                {logic.world_logic_principles.join("；")}
              </p>
            ) : null}
            {logic.outline_logic_principles?.length ? (
              <p style={{ marginBottom: "0.5rem" }}>
                <strong>大纲逻辑：</strong>
                {logic.outline_logic_principles.join("；")}
              </p>
            ) : null}
            {data.studied_at && (
              <p style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.5rem" }}>
                更新时间：{new Date(data.studied_at).toLocaleString()}
              </p>
            )}
          </div>
        )}
      </div>
    </>
  );
}
