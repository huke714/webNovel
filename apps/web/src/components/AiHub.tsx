"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AiKeyConfig } from "@/components/AiKeyConfig";
import { ActionStatusBar, BusyButton, busyBtnClass, useActionFeedback } from "@/components/ActionStatus";

type AiStatus = {
  ready: boolean;
  message: string;
  providers: { id: string; name: string; configured: boolean; default_model: string }[];
  features: { id: string; name: string; endpoint: string }[];
};

type Props = {
  bookId?: string;
  onNavigateWrite?: () => void;
  onAfterAction?: () => void;
};

export function AiHub({ bookId, onNavigateWrite, onAfterAction }: Props) {
  const [status, setStatus] = useState<AiStatus | null>(null);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const action = useActionFeedback();

  const loadStatus = useCallback(() => {
    api.get<AiStatus>("/ai/status").then(setStatus).catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const testConnection = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const r = await api.post<{ ok: boolean; reply: string; error: string; provider: string; model: string }>(
        "/ai/test",
        { prompt: "用一句话回复：AI已连接" }
      );
      setTestResult(
        r.ok ? `连接成功（${r.provider} / ${r.model}）：${r.reply}` : `失败：${r.error}`
      );
    } catch (e) {
      setTestResult(e instanceof Error ? e.message : "测试失败");
    } finally {
      setTesting(false);
    }
  };

  const run = async (
    key: string,
    loadingMessage: string,
    fn: () => Promise<void>,
    successMessage?: string
  ) => {
    if (!status?.ready) {
      action.setStatus({ phase: "error", message: "请先在上方填写并保存 API Key" });
      return;
    }
    setBusy(key);
    const ok = await action.run(loadingMessage, fn, successMessage);
    setBusy(null);
    if (ok) onAfterAction?.();
  };

  return (
    <div className="ai-hub">
      <ActionStatusBar status={action.status} onDismiss={action.clear} />
      <AiKeyConfig onSaved={loadStatus} />

      <section className="card" style={{ marginBottom: "1rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.75rem" }}>
          <span
            style={{
              width: 10,
              height: 10,
              borderRadius: "50%",
              background: status?.ready ? "var(--success)" : "var(--danger)",
            }}
          />
          <h2 style={{ fontSize: "1.1rem", margin: 0 }}>AI 模型连接</h2>
        </div>
        <p style={{ color: "var(--muted)", fontSize: "0.9rem", marginBottom: "1rem" }}>
          {status?.message || "正在检测…"}
        </p>
        <ul style={{ listStyle: "none", marginBottom: "1rem", fontSize: "0.85rem" }}>
          {status?.providers.map((p) => (
            <li key={p.id} style={{ padding: "0.35rem 0", display: "flex", gap: "0.5rem" }}>
              <span style={{ color: p.configured ? "var(--success)" : "var(--muted)" }}>
                {p.configured ? "●" : "○"}
              </span>
              <span>{p.name}</span>
              <span style={{ color: "var(--muted)" }}>{p.default_model}</span>
            </li>
          ))}
        </ul>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button className="btn btn-primary" onClick={testConnection} disabled={testing || !status?.ready}>
            {testing ? "测试中…" : "测试连接"}
          </button>
          <button className="btn btn-ghost" onClick={loadStatus}>
            刷新状态
          </button>
        </div>
        {testResult && (
          <p style={{ marginTop: "0.75rem", fontSize: "0.85rem", color: "var(--accent)" }}>{testResult}</p>
        )}
      </section>


      {bookId && (
        <section className="card">
          <h3 style={{ fontSize: "0.95rem", marginBottom: "1rem" }}>本书 AI 创作</h3>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))",
              gap: "0.75rem",
            }}
          >
            <AiAction
              label="生成世界观"
              desc="梗概→设定"
              disabled={!!busy}
              loading={busy === "world"}
              onClick={() =>
                run(
                  "world",
                  "正在 AI 生成世界观…",
                  async () => {
                    await api.post(`/books/${bookId}/world/generate`);
                  },
                  "世界观已生成，请到「世界观」页查看"
                )
              }
            />
            <AiAction
              label="生成大纲"
              desc="分卷分章"
              disabled={!!busy}
              loading={busy === "outline"}
              onClick={() =>
                run(
                  "outline",
                  "正在重新生成全书大纲…",
                  async () => {
                    if (!confirm("将清空现有章节并重新 AI 生成大纲，确定继续？")) {
                      throw new Error("已取消");
                    }
                    await api.post(`/books/${bookId}/outline/regenerate`);
                  },
                  "大纲已重新生成，请到「大纲」页查看"
                )
              }
            />
            <AiAction
              label="提取文风"
              desc="上传片段"
              disabled={!!busy}
              loading={busy === "style"}
              onClick={() =>
                run(
                  "style",
                  "正在提取文风…",
                  async () => {
                    const sample = prompt("粘贴 1 段你喜欢的网文：");
                    if (!sample) throw new Error("已取消");
                    await api.post(`/books/${bookId}/style/bootstrap`, { fragments: [sample] });
                  },
                  "风格卡已保存"
                )
              }
            />
            <AiAction
              label="写作·生成章节"
              desc="编辑器内"
              disabled={!!busy}
              onClick={() => onNavigateWrite?.()}
            />
            <AiAction
              label="灵感·冲突"
              desc="剧情创意"
              disabled={!!busy}
              loading={busy === "conflict"}
              onClick={() =>
                run(
                  "conflict",
                  "正在生成剧情冲突创意…",
                  async () => {
                    const situation = prompt("描述当前局势：");
                    if (!situation) throw new Error("已取消");
                    const r = await api.post<Record<string, unknown>>("/tools/conflict-ideas", {
                      book_id: bookId,
                      situation,
                    });
                    action.setStatus({
                      phase: "success",
                      message: `灵感已生成：${JSON.stringify(r).slice(0, 200)}…`,
                    });
                  }
                )
              }
            />
          </div>
        </section>
      )}

      <section className="card" style={{ marginTop: "1rem" }}>
        <h3 style={{ fontSize: "0.95rem", marginBottom: "0.5rem" }}>支持的 AI 能力</h3>
        <ul style={{ fontSize: "0.8rem", color: "var(--muted)", listStyle: "none" }}>
          {status?.features.map((f) => (
            <li key={f.id} style={{ padding: "0.25rem 0" }}>
              {f.name}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function AiAction({
  label,
  desc,
  onClick,
  disabled,
  loading,
}: {
  label: string;
  desc: string;
  onClick: () => void;
  disabled?: boolean;
  loading?: boolean;
}) {
  return (
    <button
      type="button"
      className={busyBtnClass("btn btn-ghost", loading)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      onClick={onClick}
      style={{
        flexDirection: "column",
        alignItems: "flex-start",
        padding: "0.75rem",
        height: "auto",
        textAlign: "left",
        border: "1px solid var(--border)",
      }}
    >
      <span className="btn-busy-label" style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", width: "100%" }}>
        <strong style={{ color: "var(--accent)", fontSize: "0.9rem" }}>{loading ? "处理中…" : label}</strong>
        <span style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.25rem" }}>{desc}</span>
      </span>
    </button>
  );
}
