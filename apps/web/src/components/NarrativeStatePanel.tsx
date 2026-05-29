"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type {
  BeatPlan,
  Chapter,
  ConsistencyGateReport,
  GenerationRunAudit,
  NarrativeRebuildResult,
  NarrativeStateEvent,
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

type ViewKey = "runtime" | "characters" | "timeline" | "arcs" | "plans" | "foreshadow" | "gate" | "mutation" | "events" | "audit";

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
  audit: "生成审计",
};

type MutationChange = { path: string; before: unknown; after: unknown };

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

function formatCell(value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "object") {
    const s = JSON.stringify(value);
    return s.length > 120 ? `${s.slice(0, 117)}…` : s;
  }
  return String(value);
}

function MutationDiffSidebar({
  mutationPreview,
  mutationLog,
  mutationMeta,
}: {
  mutationPreview: Record<string, unknown> | null;
  mutationLog: NarrativeStateOverview["latest_mutation_log"];
  mutationMeta: Record<string, unknown>;
}) {
  const source = mutationPreview || mutationLog?.mutation_data || mutationMeta;
  const diff = (mutationPreview?.diff || mutationLog?.diff || mutationMeta.diff) as
    | { changed?: number; changes?: MutationChange[] }
    | undefined;
  const changes = Array.isArray(diff?.changes) ? diff.changes : [];
  const status = mutationLog?.status || (mutationPreview ? "preview" : "generation_meta");

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 280px) 1fr", gap: "0.75rem" }}>
      <aside
        className="card ui-scroll"
        style={{
          padding: "0.65rem",
          maxHeight: 420,
          overflow: "auto",
          background: "var(--bg)",
        }}
      >
        <strong style={{ fontSize: "0.85rem" }}>字段级 Diff</strong>
        <p style={{ fontSize: "0.76rem", color: "var(--muted)", margin: "0.35rem 0 0.5rem" }}>
          变更 {Number(diff?.changed ?? changes.length)} 项 · {status}
        </p>
        {changes.length === 0 ? (
          <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>暂无字段差异。请先「预览 Mutation」。</p>
        ) : (
          <ul style={{ listStyle: "none", margin: 0, padding: 0, fontSize: "0.76rem" }}>
            {changes.map((row, i) => (
              <li
                key={`${row.path}-${i}`}
                style={{ padding: "0.45rem 0", borderBottom: "1px solid var(--border)" }}
              >
                <code style={{ color: "var(--accent)" }}>{row.path}</code>
                <div style={{ color: "var(--danger)", marginTop: "0.2rem" }}>− {formatCell(row.before)}</div>
                <div style={{ color: "var(--success)", marginTop: "0.15rem" }}>+ {formatCell(row.after)}</div>
              </li>
            ))}
          </ul>
        )}
      </aside>
      <div style={{ display: "grid", gap: "0.5rem" }}>
        <JsonBlock value={{ preview: mutationPreview, latest_log: mutationLog, generation_meta_mutation: source }} />
      </div>
    </div>
  );
}

function EventsTimeline({ events }: { events: NarrativeStateEvent[] }) {
  const eventTypes = useMemo(() => {
    const set = new Set(events.map((e) => e.event_type).filter(Boolean));
    return Array.from(set).sort();
  }, [events]);

  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const filtered = useMemo(() => {
    return [...events]
      .filter((e) => (typeFilter ? e.event_type === typeFilter : true))
      .filter((e) => (statusFilter ? e.status === statusFilter : true))
      .sort((a, b) => {
        if (a.chapter_order !== b.chapter_order) return a.chapter_order - b.chapter_order;
        return String(a.created_at).localeCompare(String(b.created_at));
      });
  }, [events, typeFilter, statusFilter]);

  return (
    <div style={{ display: "grid", gap: "0.75rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
        <label className="inline-field" style={{ margin: 0, fontSize: "0.8rem" }}>
          类型
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            style={{ marginLeft: "0.35rem" }}
          >
            <option value="">全部</option>
            {eventTypes.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label className="inline-field" style={{ margin: 0, fontSize: "0.8rem" }}>
          状态
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{ marginLeft: "0.35rem" }}
          >
            <option value="">全部</option>
            <option value="applied">applied</option>
            <option value="preview">preview</option>
            <option value="failed">failed</option>
          </select>
        </label>
        <span style={{ fontSize: "0.78rem", color: "var(--muted)", alignSelf: "center" }}>
          共 {filtered.length} 条
        </span>
      </div>
      <div className="ui-scroll" style={{ maxHeight: 420, overflow: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.8rem" }}>
          <thead>
            <tr style={{ textAlign: "left", color: "var(--muted)", borderBottom: "1px solid var(--border)" }}>
              <th style={{ padding: "0.4rem" }}>章序</th>
              <th style={{ padding: "0.4rem" }}>类型</th>
              <th style={{ padding: "0.4rem" }}>状态</th>
              <th style={{ padding: "0.4rem" }}>变更数</th>
              <th style={{ padding: "0.4rem" }}>时间</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((event) => {
              const diff = event.diff as { changed?: number } | undefined;
              return (
                <tr key={event.id} style={{ borderBottom: "1px solid var(--border)" }}>
                  <td style={{ padding: "0.45rem" }}>第 {event.chapter_order || "—"} 章</td>
                  <td style={{ padding: "0.45rem" }}>{event.event_type}</td>
                  <td style={{ padding: "0.45rem" }}>
                    <span style={{ color: event.active ? "var(--success)" : "var(--muted)" }}>{event.status}</span>
                  </td>
                  <td style={{ padding: "0.45rem" }}>{Number(diff?.changed ?? 0)}</td>
                  <td style={{ padding: "0.45rem", color: "var(--muted)", fontSize: "0.74rem" }}>
                    {event.created_at ? new Date(event.created_at).toLocaleString() : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {filtered.length === 0 ? (
          <p style={{ padding: "0.75rem", color: "var(--muted)" }}>无匹配事件。</p>
        ) : null}
      </div>
    </div>
  );
}

function GenerationRunAuditPanel({ activeChapter }: { activeChapter: Chapter | null }) {
  const [run, setRun] = useState<GenerationRunAudit | null>(null);
  const [runIdInput, setRunIdInput] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const metaRunId =
    typeof activeChapter?.generation_meta?.generation_run_id === "string"
      ? activeChapter.generation_meta.generation_run_id
      : "";

  const fetchRun = useCallback(
    async (runId?: string) => {
      if (!activeChapter) return;
      setLoading(true);
      setError("");
      try {
        const id = (runId || runIdInput || metaRunId).trim();
        const path = id
          ? `/chapters/${activeChapter.id}/generation-runs/${id}`
          : `/chapters/${activeChapter.id}/generation-runs/latest`;
        const data = await api.get<GenerationRunAudit>(path);
        setRun(data);
        setRunIdInput(data.id);
      } catch (e) {
        setRun(null);
        setError(e instanceof Error ? e.message : "加载生成审计失败");
      } finally {
        setLoading(false);
      }
    },
    [activeChapter, metaRunId, runIdInput]
  );

  useEffect(() => {
    if (!activeChapter) {
      setRun(null);
      setError("");
      return;
    }
    void (async () => {
      setLoading(true);
      setError("");
      try {
        const path = metaRunId
          ? `/chapters/${activeChapter.id}/generation-runs/${metaRunId}`
          : `/chapters/${activeChapter.id}/generation-runs/latest`;
        const data = await api.get<GenerationRunAudit>(path);
        setRun(data);
        setRunIdInput(data.id);
      } catch (e) {
        setRun(null);
        setError(e instanceof Error ? e.message : "加载生成审计失败");
      } finally {
        setLoading(false);
      }
    })();
  }, [activeChapter?.id, metaRunId]);

  if (!activeChapter) {
    return <p style={{ color: "var(--muted)" }}>请先在「写作」页选择章节。</p>;
  }

  return (
    <div style={{ display: "grid", gap: "0.75rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
        <input
          type="text"
          placeholder="Generation Run ID（留空则取最近一次）"
          value={runIdInput}
          onChange={(e) => setRunIdInput(e.target.value)}
          style={{ flex: "1 1 220px", minWidth: 180, fontSize: "0.82rem" }}
        />
        <BusyButton className="btn btn-ghost" busy={loading} onClick={() => void fetchRun()}>
          加载审计
        </BusyButton>
      </div>
      {error ? <p style={{ color: "var(--danger)", fontSize: "0.85rem" }}>{error}</p> : null}
      {run ? (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))", gap: "0.5rem" }}>
            <MetricCard label="状态" value={run.status} />
            <MetricCard label="记忆条数" value={run.retrieved_memory_ids.length} />
            <MetricCard label="注入伏笔" value={run.injected_foreshadowing.length} />
            <MetricCard label="模型" value={run.model_id || "—"} />
          </div>
          <JsonBlock
            value={{
              id: run.id,
              scene_plan_id: run.scene_plan_id,
              beat_plan_id: run.beat_plan_id,
              prompt_hash: run.prompt_hash,
              token_usage: run.token_usage,
              retrieved_memory_ids: run.retrieved_memory_ids,
              injected_foreshadowing: run.injected_foreshadowing,
              created_at: run.created_at,
            }}
            maxHeight={360}
          />
        </>
      ) : !loading && !error ? (
        <p style={{ color: "var(--muted)" }}>本章尚无生成运行记录。</p>
      ) : null}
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

  const gateBlocking = overview?.latest_consistency_report?.status === "blocking";

  const mutation = activeChapter?.generation_meta?.narrative_state_mutation || {};
  const mutationLog = overview?.latest_mutation_log;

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

  const gateRepair = () =>
    activeChapter
      ? runBtn("nse-gate-repair", "正在一键修复 Gate（Scene + Beat + 再验）…", async () => {
          await api.post<ScenePlan>(`/chapters/${activeChapter.id}/scene-plan/rebuild`);
          await api.post<BeatPlan>(`/chapters/${activeChapter.id}/beat-plan/rebuild`);
          const report = await api.post<ConsistencyGateReport>(
            `/chapters/${activeChapter.id}/consistency-gate/run`
          );
          await load();
          const issues = Array.isArray(report.report_data.issues) ? report.report_data.issues.length : 0;
          if (report.status === "blocking") {
            return `重规划完成，但 Gate 仍有 ${issues} 项问题，请查看 Gate 视图`;
          }
          return `Gate 已通过（${issues} 项提示），可以回到写作页重新生成`;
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
          setView("mutation");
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
          <BusyButton
            className="btn btn-ghost"
            busy={activeBtn === "nse-gate-repair"}
            disabled={disabled || !activeChapter}
            onClick={gateRepair}
            title="依次重规划 Scene、Beat 并重新运行 Gate"
          >
            Gate 一键修复
          </BusyButton>
          <BusyButton className="btn btn-ghost" busy={activeBtn === "nse-gate"} disabled={disabled || !activeChapter} onClick={runGate}>
            运行 Gate
          </BusyButton>
          <BusyButton
            className="btn btn-ghost"
            busy={activeBtn === "nse-mutation-preview"}
            disabled={disabled || !activeChapter || !(activeChapter.content || "").trim()}
            onClick={previewMutation}
          >
            预览 Mutation
          </BusyButton>
          <BusyButton
            className="btn btn-ghost"
            busy={activeBtn === "nse-mutation"}
            disabled={disabled || !activeChapter || !(activeChapter.content || "").trim()}
            onClick={applyMutation}
          >
            应用 Mutation
          </BusyButton>
        </div>
        {gateBlocking && activeChapter ? (
          <p style={{ marginTop: "0.65rem", fontSize: "0.82rem", color: "var(--warn)" }}>
            当前章 Gate 为阻断状态，可使用「Gate 一键修复」后回到写作页重新生成。
          </p>
        ) : null}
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
          <MutationDiffSidebar
            mutationPreview={mutationPreview}
            mutationLog={mutationLog}
            mutationMeta={mutation as Record<string, unknown>}
          />
        )}
        {view === "events" && <EventsTimeline events={overview.recent_events} />}
        {view === "audit" && <GenerationRunAuditPanel activeChapter={activeChapter} />}
      </section>
    </div>
  );
}
