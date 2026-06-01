"use client";

import { useCallback, useEffect, useState } from "react";
import type {
  Chapter,
  Character,
  CharacterGraphCorrectionCreate,
  CharacterGraphSnapshot,
  CharacterGraphSnapshotSummary,
} from "@webnovel/shared";
import { api } from "@/lib/api";
import { chapterHasContent } from "@/lib/chapterContent";
import { BusyButton } from "@/components/ActionStatus";
import { CharacterGraphSvg } from "@/components/CharacterGraphSvg";

type Props = {
  bookId: string;
  chapters: Chapter[];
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

export function CharacterGraphPanel({
  bookId,
  chapters,
  activeChapter,
  disabled,
  activeBtn,
  runBtn,
}: Props) {
  const [snapshot, setSnapshot] = useState<CharacterGraphSnapshot | null>(null);
  const [history, setHistory] = useState<CharacterGraphSnapshotSummary[]>([]);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [tabView, setTabView] = useState<"graph" | "mermaid" | "json">("graph");
  const [sourceName, setSourceName] = useState("");
  const [targetName, setTargetName] = useState("");
  const [relation, setRelation] = useState("恋人");
  const [strength, setStrength] = useState(7);
  const [correctionReason, setCorrectionReason] = useState("");

  const load = useCallback(async () => {
    const [snap, hist, chars] = await Promise.all([
      api.get<CharacterGraphSnapshot>(`/books/${bookId}/character-graph`),
      api.get<CharacterGraphSnapshotSummary[]>(`/books/${bookId}/character-graph/history`),
      api.get<Character[]>(`/books/${bookId}/characters`).catch(() => [] as Character[]),
    ]);
    setSnapshot(snap);
    setHistory(hist);
    setCharacters(chars);
    if (chars.length >= 2 && !sourceName) {
      setSourceName(chars[0].name);
      setTargetName(chars[1].name);
    }
  }, [bookId]);

  useEffect(() => {
    void load();
  }, [load]);

  const updateFromChapter = () => {
    if (!activeChapter) return;
    return runBtn(
      "graph-update",
      "正在分析本章人物关系…",
      async () => {
        const snap = await api.post<CharacterGraphSnapshot>(
          `/chapters/${activeChapter.id}/character-graph/update`
        );
        setSnapshot(snap);
        const hist = await api.get<CharacterGraphSnapshotSummary[]>(
          `/books/${bookId}/character-graph/history`
        );
        setHistory(hist);
        return `第${snap.chapter_order}章关系图已更新（${snap.graph.nodes.length} 人，${snap.graph.edges.length} 条关系）`;
      }
    );
  };

  const submitCorrection = () => {
    if (!sourceName.trim() || !targetName.trim() || !relation.trim()) return;
    const body: CharacterGraphCorrectionCreate = {
      source_name: sourceName.trim(),
      target_name: targetName.trim(),
      relation: relation.trim(),
      strength,
      bidirectional: true,
      reason: correctionReason.trim() || "用户修正",
      chapter_order: activeChapter?.order_index ?? snapshot?.chapter_order,
    };
    return runBtn(
      "graph-correct",
      "正在应用关系修正…",
      async () => {
        const snap = await api.post<CharacterGraphSnapshot>(
          `/books/${bookId}/character-graph/corrections`,
          body
        );
        setSnapshot(snap);
        return `已修正：${body.source_name} ↔ ${body.target_name}（${body.relation}）`;
      }
    );
  };

  const copyMermaid = async () => {
    const code = snapshot?.graph.mermaid || "";
    if (!code) return;
    await navigator.clipboard.writeText(code);
  };

  const graph = snapshot?.graph;
  const writtenChapters = chapters.filter((c) => chapterHasContent(c));

  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <section className="card">
        <h3 className="panel-title">人物关系图谱</h3>
        <p className="panel-subtitle">
          基于章节正文持续维护人物、关系、阵营与关系历史。用户修正优先级最高。
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginTop: "0.75rem" }}>
          <BusyButton
            className="btn btn-primary"
            busy={activeBtn === "graph-update"}
            busyLabel="分析中…"
            disabled={disabled || !activeChapter || !(activeChapter.content || "").trim()}
            onClick={updateFromChapter}
          >
            更新当前章图谱
          </BusyButton>
          <BusyButton
            className="btn btn-ghost"
            busy={activeBtn === "graph-reload"}
            busyLabel="刷新中…"
            disabled={disabled}
            onClick={() =>
              runBtn("graph-reload", "刷新关系图…", async () => {
                await load();
              })
            }
          >
            刷新
          </BusyButton>
        </div>
        {activeChapter && !(activeChapter.content || "").trim() && (
          <p style={{ fontSize: "0.8rem", color: "var(--warn)", marginTop: "0.5rem" }}>
            当前章尚无正文，请先在「写作」中生成或撰写后再更新图谱。
          </p>
        )}
        {snapshot && (
          <p style={{ fontSize: "0.8rem", color: "var(--muted)", marginTop: "0.5rem" }}>
            快照 #{snapshot.chapter_order} · 来源 {snapshot.source} · {snapshot.graph.nodes.length} 节点 ·{" "}
            {snapshot.graph.edges.length} 关系
          </p>
        )}
      </section>

      {graph && (
        <section className="card">
          <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.75rem" }}>
            {(["graph", "mermaid", "json"] as const).map((t) => (
              <button
                key={t}
                type="button"
                className={`btn btn-ghost${tabView === t ? " is-active" : ""}`}
                style={tabView === t ? { borderColor: "var(--accent)" } : undefined}
                onClick={() => setTabView(t)}
              >
                {t === "graph" ? "关系图" : t === "mermaid" ? "Mermaid" : "JSON"}
              </button>
            ))}
          </div>
          {tabView === "graph" && <CharacterGraphSvg graph={graph} />}
          {tabView === "mermaid" && (
            <div>
              <BusyButton className="btn btn-ghost" style={{ marginBottom: "0.5rem" }} onClick={copyMermaid}>
                复制 Mermaid
              </BusyButton>
              <pre
                style={{
                  fontSize: "0.8rem",
                  whiteSpace: "pre-wrap",
                  background: "var(--bg)",
                  padding: "0.75rem",
                  borderRadius: 6,
                  maxHeight: 320,
                  overflow: "auto",
                }}
              >
                {graph.mermaid || "（暂无）"}
              </pre>
            </div>
          )}
          {tabView === "json" && (
            <pre
              style={{
                fontSize: "0.75rem",
                whiteSpace: "pre-wrap",
                background: "var(--bg)",
                padding: "0.75rem",
                borderRadius: 6,
                maxHeight: 400,
                overflow: "auto",
              }}
            >
              {JSON.stringify(
                { nodes: graph.nodes, edges: graph.edges, relationHistories: graph.relationHistories },
                null,
                2
              )}
            </pre>
          )}
        </section>
      )}

      {graph && (graph.newCharacters?.length || graph.updatedRelations?.length || graph.conflicts?.length) ? (
        <section className="card">
          <h4 style={{ fontSize: "0.95rem", marginBottom: "0.5rem" }}>本章变化</h4>
          {graph.newCharacters && graph.newCharacters.length > 0 && (
            <p style={{ fontSize: "0.82rem" }}>
              新角色：{graph.newCharacters.join("、")}
            </p>
          )}
          {graph.updatedRelations && graph.updatedRelations.length > 0 && (
            <ul style={{ fontSize: "0.82rem", marginTop: "0.35rem", paddingLeft: "1.2rem" }}>
              {graph.updatedRelations.slice(0, 8).map((u, i) => (
                <li key={i}>
                  {String(u.source || "")} — {String(u.target || "")}：{String(u.relation || u.currentRelation || "")}
                </li>
              ))}
            </ul>
          )}
          {graph.conflicts && graph.conflicts.length > 0 && (
            <p style={{ fontSize: "0.82rem", color: "var(--warn)", marginTop: "0.35rem" }}>
              待确认：{graph.conflicts.length} 项
            </p>
          )}
        </section>
      ) : null}

      <section className="card">
        <h4 style={{ fontSize: "0.95rem", marginBottom: "0.75rem" }}>手动修正关系</h4>
        <div style={{ display: "grid", gap: "0.5rem", maxWidth: 520 }}>
          <label className="field-label">
            人物 A
            <select value={sourceName} onChange={(e) => setSourceName(e.target.value)} disabled={disabled}>
              <option value="">选择或输入</option>
              {characters.map((c) => (
                <option key={c.id} value={c.name}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <input
            placeholder="或直接输入姓名"
            value={sourceName}
            onChange={(e) => setSourceName(e.target.value)}
            disabled={disabled}
          />
          <label className="field-label">
            人物 B
            <select value={targetName} onChange={(e) => setTargetName(e.target.value)} disabled={disabled}>
              <option value="">选择或输入</option>
              {characters.map((c) => (
                <option key={c.id} value={c.name}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <input
            placeholder="或直接输入姓名"
            value={targetName}
            onChange={(e) => setTargetName(e.target.value)}
            disabled={disabled}
          />
          <label className="field-label">
            关系
            <input value={relation} onChange={(e) => setRelation(e.target.value)} disabled={disabled} />
          </label>
          <label className="field-label">
            强度 (1-10)
            <input
              type="number"
              min={1}
              max={10}
              value={strength}
              onChange={(e) => setStrength(Number(e.target.value))}
              disabled={disabled}
            />
          </label>
          <label className="field-label">
            备注
            <input
              value={correctionReason}
              onChange={(e) => setCorrectionReason(e.target.value)}
              placeholder="例：两人已决裂，不再是恋人"
              disabled={disabled}
            />
          </label>
          <BusyButton
            className="btn btn-primary"
            busy={activeBtn === "graph-correct"}
            busyLabel="保存中…"
            disabled={disabled}
            onClick={submitCorrection}
          >
            保存修正并更新图谱
          </BusyButton>
        </div>
      </section>

      {graph?.mainLoveLine && graph.mainLoveLine.length > 0 && (
        <section className="card">
          <h4 style={{ fontSize: "0.9rem" }}>主感情线</h4>
          <p style={{ fontSize: "0.82rem", color: "var(--muted)" }}>{graph.mainLoveLine.join(" → ")}</p>
        </section>
      )}

      {history.length > 1 && (
        <section className="card">
          <h4 style={{ fontSize: "0.9rem", marginBottom: "0.5rem" }}>历史快照</h4>
          <ul style={{ listStyle: "none", fontSize: "0.8rem", color: "var(--muted)" }}>
            {history.slice(0, 10).map((h) => (
              <li key={h.id} style={{ padding: "0.25rem 0" }}>
                第{h.chapter_order}章 · {h.source} · {h.node_count}人 / {h.edge_count}关系 ·{" "}
                {new Date(h.created_at).toLocaleString()}
              </li>
            ))}
          </ul>
        </section>
      )}

      {writtenChapters.length === 0 && (
        <p style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
          尚无已写章节；可先「同步人物表」生成初始节点，写作后再按章更新关系图。
        </p>
      )}
    </div>
  );
}
