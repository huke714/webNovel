"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { formatAiTestResult, testAiProvider } from "@/lib/aiTest";
import { AiKeyConfig } from "@/components/AiKeyConfig";
import { AiRolesConfig } from "@/components/AiRolesConfig";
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
  const [testProviderId, setTestProviderId] = useState("deepseek");
  const [draftKeys, setDraftKeys] = useState<Record<string, string>>({});
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [testOk, setTestOk] = useState<boolean | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [outlineChapterCount, setOutlineChapterCount] = useState(30);
  const action = useActionFeedback();

  const loadStatus = useCallback(() => {
    api
      .get<AiStatus>("/ai/status")
      .then((data) => {
        setStatus(data);
        setTestProviderId((prev) => {
          const configured = data.providers.filter((p) => p.configured);
          if (configured.some((p) => p.id === prev)) return prev;
          return configured[0]?.id ?? data.providers[0]?.id ?? "deepseek";
        });
      })
      .catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const runProviderTest = async (providerId: string, apiKey?: string) => {
    const meta = status?.providers.find((p) => p.id === providerId);
    const draft = apiKey?.trim();
    if (!draft && !meta?.configured) {
      setTestOk(false);
      setTestResult(`${meta?.name ?? providerId} 未配置 Key，请先填写或保存`);
      return;
    }
    setTestingProvider(providerId);
    setTestResult(null);
    setTestOk(null);
    try {
      const r = await testAiProvider(providerId, draft ? { apiKey: draft } : undefined);
      setTestOk(r.ok);
      setTestResult(formatAiTestResult(r, meta?.name));
    } catch (e) {
      setTestOk(false);
      setTestResult(e instanceof Error ? e.message : "测试失败");
    } finally {
      setTestingProvider(null);
    }
  };

  const run = async (
    key: string,
    loadingMessage: string,
    fn: () => Promise<void>,
    successMessage?: string
  ) => {
    if (!status?.ready) {
      action.setStatus({ phase: "error", message: "请先在左侧配置并保存 API Key" });
      return;
    }
    setBusy(key);
    const ok = await action.run(loadingMessage, fn, successMessage);
    setBusy(null);
    if (ok) onAfterAction?.();
  };

  const providers = status?.providers ?? [];
  const draftKeyForTest = (draftKeys[`${testProviderId}_api_key`] || "").trim();
  const selectedProvider = providers.find((p) => p.id === testProviderId);
  const canTestSelected =
    Boolean(selectedProvider?.configured) || draftKeyForTest.length > 0;

  return (
    <div className="ai-hub">
      <ActionStatusBar status={action.status} onDismiss={action.clear} />

      <header className="card ai-hub-hero">
        <div className="ai-hub-hero-main">
          <span className={`ai-status-dot${status?.ready ? " is-on" : ""}`} aria-hidden />
          <div>
            <h2 className="ai-hub-title">模型接入</h2>
            <p className="ai-hub-subtitle">{status?.message || "正在检测接入状态…"}</p>
          </div>
        </div>
        <div className="ai-hub-hero-test">
          <label className="ai-test-label">
            <span>测试模型</span>
            <div className="ui-select-wrap ai-test-select-wrap">
              <select
                className="ui-select"
                value={testProviderId}
                onChange={(e) => setTestProviderId(e.target.value)}
                disabled={!!testingProvider}
              >
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.default_model}){p.configured ? "" : " — 未配置"}
                  </option>
                ))}
              </select>
            </div>
          </label>
          <BusyButton
            type="button"
            className="btn btn-primary"
            onClick={() => runProviderTest(testProviderId, draftKeyForTest || undefined)}
            disabled={!!testingProvider || !canTestSelected}
            busy={testingProvider === testProviderId}
            busyLabel="测试中…"
          >
            测试连接
          </BusyButton>
          <button type="button" className="btn btn-ghost" onClick={loadStatus} disabled={!!testingProvider}>
            刷新状态
          </button>
        </div>
        <p className="ai-test-hint">
          连接测试仅在此处进行；新填写的 Key 可先保存或直接测试（未保存时使用下方输入框内容）。
        </p>
        {testResult ? (
          <p className={`ai-test-result${testOk === false ? " is-error" : testOk ? " is-ok" : ""}`}>
            {testResult}
          </p>
        ) : null}
      </header>

      <div className="ai-hub-body">
        <div className="ai-hub-setup">
          <AiKeyConfig embedded onSaved={loadStatus} onDraftKeysChange={setDraftKeys} />
          <AiRolesConfig embedded onSaved={loadStatus} />
        </div>

        <aside className="card ai-hub-sidebar" aria-label="模型接入状态">
          <h3 className="ai-sidebar-title">接入状态</h3>
          <div className="ai-status-grid">
            {providers.map((p) => (
              <div key={p.id} className={`ai-status-card${p.configured ? " is-on" : ""}`}>
                <span className="ai-status-card-dot" aria-hidden />
                <div className="ai-status-card-body">
                  <span className="ai-status-card-name">{p.name}</span>
                  <span className="ai-status-card-model">{p.default_model}</span>
                </div>
                <span className="ai-status-card-label">{p.configured ? "已接入" : "未配置"}</span>
              </div>
            ))}
          </div>
          {!status?.ready ? (
            <p className="ai-panel-hint" style={{ marginTop: "0.75rem" }}>
              请先在左侧填写至少一个模型的 API Key 并保存。
            </p>
          ) : null}
        </aside>
      </div>

      {bookId ? (
        <section className="card ai-book-actions">
          <h3 className="ai-panel-title" style={{ marginBottom: "0.75rem" }}>
            本书 AI 创作
          </h3>
          <label className="ai-outline-field">
            目标章节数
            <input
              type="number"
              min={5}
              max={300}
              value={outlineChapterCount}
              onChange={(e) => setOutlineChapterCount(Number(e.target.value))}
              disabled={!!busy}
            />
            <span>（5–300；分阶段规划请到大纲页）</span>
          </label>
          <div className="ai-actions-grid">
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
              onClick={() => {
                const count = outlineChapterCount;
                if (!Number.isFinite(count) || count < 5 || count > 300) {
                  action.setStatus({ phase: "error", message: "章节数须在 5–300 之间" });
                  return;
                }
                void run(
                  "outline",
                  `正在 AI 生成 ${count} 章大纲…`,
                  async () => {
                    if (
                      !confirm(
                        `将清空现有章节与正文，并 AI 生成 ${count} 章分卷大纲。确定继续？`
                      )
                    ) {
                      throw new Error("已取消");
                    }
                    const res = await api.post<{ chapter_count: number; target_chapter_count?: number }>(
                      `/books/${bookId}/outline/regenerate`,
                      { replace: true, chapter_count: count }
                    );
                    if (res.target_chapter_count && res.chapter_count === res.target_chapter_count) {
                      return `大纲已生成 ${res.chapter_count} 章（与设定一致），请到「大纲」页查看`;
                    }
                    return `大纲已生成 ${res.chapter_count} 章（目标 ${count} 章），请到「大纲」页查看`;
                  }
                );
              }}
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
              desc="编辑器内操作"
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
      ) : null}

      <details className="card ai-features-panel">
        <summary>支持的 AI 能力（{status?.features.length ?? 0} 项）</summary>
        <ul className="ai-features-grid">
          {status?.features.map((f) => (
            <li key={f.id}>{f.name}</li>
          ))}
        </ul>
      </details>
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
      className={busyBtnClass("btn btn-ghost ai-action-tile", loading)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      onClick={onClick}
    >
      <span className="btn-busy-label" style={{ display: "flex", flexDirection: "column", alignItems: "flex-start" }}>
        <strong>{loading ? "处理中…" : label}</strong>
        <span className="ai-action-desc">{desc}</span>
      </span>
    </button>
  );
}
