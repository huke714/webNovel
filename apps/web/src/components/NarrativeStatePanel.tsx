"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type {
  BeatPlan,
  Chapter,
  ConsistencyGateReport,
  NarrativeRebuildResult,
  NarrativeStateOverview,
  ScenePlan,
} from "@webnovel/shared";
import { api } from "@/lib/api";
import { BusyButton } from "@/components/ActionStatus";

type Props = {
  bookId: string;
  activeChapter: Chapter | null;
  disabled?: boolean;
  activeBtn: string | null;
  runBtn: (
    key: string,
    loadingMessage: string,
    fn: () => Promise<string | void>,
    successMessage?: string
  ) => Promise<boolean | string | void>;
};

type ViewKey = "runtime" | "characters" | "timeline" | "arcs" | "plans" | "foreshadow" | "gate" | "mutation" | "events";

const VIEW_LABEL: Record<ViewKey, string> = {
  runtime: "运行时",
  characters: "人物/关系",
  timeline: "时间线",
  arcs: "剧情弧",
  plans: "Scene/Beat",
  foreshadow: "伏笔图谱",
  gate: "Gate",
  mutation: "Mutation",
  events: "事件日志",
};

function JsonBlock({ value, maxHeight = 420 }: { value: unknown; maxHeight?: number }) {
  return (
    <pre
      style={{
        fontSize: "0.76rem",
        lineHeight: 1.6,
        whiteSpace: "pre-wrap",
        background: "var(--bg)",
        padding: "0.75rem",
        borderRadius: 8,
        maxHeight,
        overflow: "auto",
      }}
    >
      {JSON.stringify(value ?? {}, null, 2)}
    </pre>
  );
}

function MetricCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card" style={{ padding: "0.8rem" }}>
      <div style={{ color: "var(--muted)", fontSize: "0.78rem" }}>{label}</div>
      <strong style={{ fontSize: "1.15rem" }}>{value}</strong>
    </div>
  );
}

export function NarrativeStatePanel({ bookId, activeChapter, disabled, activeBtn, runBtn }: Props) {
  const [overview, setOverview] = useState<NarrativeStateOverview | null>(null);
  const [view, setView] = useState<ViewKey>("runtime");
  const [error, setError] = useState("");
  const [mutationPreview, setMutationPreview] = useState<Record<string, unknown> | null>(null);

  const load = useCallback(async () => {
    try {
      setError("");
      const qs = activeChapter ? `?chapter_id=${activeChapter.id}` : "";
      setOverview(await api.get<NarrativeStateOverview>(`/books/${bookId}/narrative-state${qs}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Narrative State 加载失败");
    }
  }, [activeChapter, bookId]);

  useEffect(() => {
    void load();
  }, [load]);

  const gateIssues = useMemo(() => {
    const issues = overview?.latest_consistency_report?.report_data?.issues;
    return Array.isArray(issues) ? issues : [];
  }, [overview]);

  const mutation = activeChapter?.generation_meta?.narrative_state_mutation || {};
  const mutationLog = overview?.latest_mutation_log;
  const mutationDiff = (mutationPreview?.diff || mutationLog?.diff || (mutation as Record<string, unknown>).diff) as
    | Record<string, unknown>
    | undefined;

  const rebuildRuntime = () =>
    runBtn(
      "nse-rebuild",
      "正在重建 Narrative State…",
      async () => {
        const result = await api.post<NarrativeRebuildResult>(`/books/${bookId}/narrative-state/rebuild`);
        await load();
        return `${result.message}：${result.character_machines} 个角色状态机，${result.relationship_states} 条关系状态`;
      }
    );

  const rebuildScene = () =>
    activeChapter
      ? runBtn("nse-scene", "正在重规划 Scene…", async () => {
          const plan = await api.post<ScenePlan>(`/chapters/${activeChapter.id}/scene-plan/rebuild`);
          await load();
          return `已生成 ${Array.isArray(plan.plan_data.scenes) ? plan.plan_data.scenes.length : 0} 个 Scene`;
        })
      : undefined;

  const rebuildBeat = () =>
    activeChapter
      ? runBtn("nse-beat", "正在重规划 Beat…", async () => {
          const plan = await api.post<BeatPlan>(`/chapters/${activeChapter.id}/beat-plan/rebuild`);
          await load();
          return `已生成 ${Array.isArray(plan.plan_data.beats) ? plan.plan_data.beats.length : 0} 个 Beat`;
        })
      : undefined;

  const runGate = () =>
    activeChapter
      ? runBtn("nse-gate", "正在执行生成前 Gate…", async () => {
          const report = await api.post<ConsistencyGateReport>(`/chapters/${activeChapter.id}/consistency-gate/run`);
          await load();
          const issues = Array.isArray(report.report_data.issues) ? report.report_data.issues.length : 0;
          return report.status === "blocking" ? `Gate 发现 ${issues} 个阻断/风险项` : `Gate 通过，发现 ${issues} 个提示项`;
        })
      : undefined;

  const applyMutation = () =>
    activeChapter
      ? runBtn("nse-mutation", "正在从当前章提取状态变更…", async () => {
          const res = await api.post<{ mutation: Record<string, unknown> }>(
            `/chapters/${activeChapter.id}/state-mutation/apply`
          );
          setMutationPreview(res.mutation);
          await load();
          return res.mutation.skipped ? String(res.mutation.skip_reason || "已跳过重复状态变更") : "状态变更已写回 Narrative State";
        })
      : undefined;

  const previewMutation = () =>
    activeChapter
      ? runBtn("nse-mutation-preview", "正在生成状态变更预览…", async () => {
          const res = await api.post<{ mutation: Record<string, unknown> }>(
            `/chapters/${activeChapter.id}/state-mutation/preview`
          );
          setMutationPreview(res.mutation);
          setView("mutation");
          return "状态变更预览已生成，确认后可应用 Mutation";
        })
      : undefined;

  if (error) {
    return (
      <section className="card">
        <h3 className="panel-title">Narrative State Engine</h3>
        <p style={{ color: "var(--danger)" }}>{error}</p>
        <BusyButton className="btn btn-primary" onClick={() => void load()}>
          重试
        </BusyButton>
      </section>
    );
  }

  if (!overview) {
    return <p style={{ color: "var(--muted)" }}>正在加载 Narrative State…</p>;
  }

  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <section className="card">
        <h3 className="panel-title">Narrative State Engine</h3>
        <p className="panel-subtitle">
          以 Story Runtime State 为核心，串联人物状态机、关系图、时间线、剧情弧、伏笔图谱、Scene/Beat 和生成前 Gate。
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginTop: "0.75rem" }}>
          <BusyButton className="btn btn-primary" busy={activeBtn === "nse-rebuild"} disabled={disabled} onClick={rebuildRuntime}>
            重建运行时
          </BusyButton>
          <BusyButton className="btn btn-ghost" busy={activeBtn === "nse-scene"} disabled={disabled || !activeChapter} onClick={rebuildScene}>
            重规划 Scene
          </BusyButton>
          <BusyButton className="btn btn-ghost" busy={activeBtn === "nse-beat"} disabled={disabled || !activeChapter} onClick={rebuildBeat}>
            重规划 Beat
          </BusyButton>
          <BusyButton className="btn btn-ghost" busy={activeBtn === "nse-gate"} disabled={disabled || !activeChapter} onClick={runGate}>
            运行 Gate
          </BusyButton>
          <BusyButton className="btn btn-ghost" busy={activeBtn === "nse-mutation-preview"} disabled={disabled || !activeChapter || !(activeChapter.content || "").trim()} onClick={previewMutation}>
            预览 Mutation
          </BusyButton>
          <BusyButton className="btn btn-ghost" busy={activeBtn === "nse-mutation"} disabled={disabled || !activeChapter || !(activeChapter.content || "").trim()} onClick={applyMutation}>
            应用 Mutation
          </BusyButton>
        </div>
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: "0.75rem" }}>
        <MetricCard label="角色状态机" value={overview.character_machines.length} />
        <MetricCard label="关系状态" value={overview.relationship_states.length} />
        <MetricCard label="剧情弧" value={overview.arc_states.length} />
        <MetricCard label="Gate 状态" value={overview.latest_consistency_report?.status || "未运行"} />
        <MetricCard label="状态事件" value={overview.recent_events.length} />
      </div>

      <section className="card">
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginBottom: "0.75rem" }}>
          {(Object.keys(VIEW_LABEL) as ViewKey[]).map((key) => (
            <button
              key={key}
              type="button"
              className={`btn btn-ghost${view === key ? " is-active" : ""}`}
              style={view === key ? { borderColor: "var(--accent)" } : undefined}
              onClick={() => setView(key)}
            >
              {VIEW_LABEL[key]}
            </button>
          ))}
        </div>

        {view === "runtime" && <JsonBlock value={overview.runtime.state_data} />}
        {view === "characters" && (
          <JsonBlock value={{ character_machines: overview.character_machines, relationship_states: overview.relationship_states }} />
        )}
        {view === "timeline" && <JsonBlock value={overview.latest_timeline?.timeline_data || {}} />}
        {view === "arcs" && <JsonBlock value={overview.arc_states.map((a) => a.arc_data)} />}
        {view === "plans" && (
          <JsonBlock value={{ scene_plan: overview.latest_scene_plan?.plan_data, beat_plan: overview.latest_beat_plan?.plan_data }} />
        )}
        {view === "foreshadow" && <JsonBlock value={overview.latest_foreshadow_graph?.graph_data || {}} />}
        {view === "gate" && (
          <div style={{ display: "grid", gap: "0.75rem" }}>
            {gateIssues.length ? (
              <ul style={{ paddingLeft: "1.1rem", fontSize: "0.85rem" }}>
                {gateIssues.map((issue, index) => (
                  <li key={index}>
                    <strong>{String((issue as Record<string, unknown>).severity || "info")}</strong> ·{" "}
                    {String((issue as Record<string, unknown>).message || "")}
                  </li>
                ))}
              </ul>
            ) : (
              <p style={{ color: "var(--muted)" }}>暂无 Gate 问题。</p>
            )}
            <JsonBlock value={overview.latest_consistency_report?.report_data || {}} maxHeight={300} />
          </div>
        )}
        {view === "mutation" && (
          <div style={{ display: "grid", gap: "0.75rem" }}>
            <div className="card" style={{ padding: "0.75rem" }}>
              <strong>Mutation Diff</strong>
              <p className="panel-subtitle" style={{ marginBottom: 0 }}>
                变更字段数：{Number(mutationDiff?.changed || 0)} · 状态：{mutationLog?.status || (mutationPreview ? "preview" : "generation_meta")}
              </p>
            </div>
            <JsonBlock value={{ preview: mutationPreview, latest_log: mutationLog, generation_meta_mutation: mutation }} />
          </div>
        )}
        {view === "events" && (
          <JsonBlock
            value={overview.recent_events.map((event) => ({
              type: event.event_type,
              chapter_order: event.chapter_order,
              status: event.status,
              active: event.active,
              diff: event.diff,
              created_at: event.created_at,
            }))}
          />
        )}
      </section>
    </div>
  );
}
