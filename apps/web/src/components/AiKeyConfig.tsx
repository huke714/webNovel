"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ActionStatusBar, BusyButton, type ActionStatusState } from "@/components/ActionStatus";
import { CompactScrollPanel, isCompactList } from "@/components/CompactScroll";

type ProviderConfig = {
  id: string;
  name: string;
  configured: boolean;
  masked_key: string;
  default_model: string;
  base_url: string;
  saved_in_file: boolean;
};

type AiConfig = {
  ready: boolean;
  providers: ProviderConfig[];
  secrets_file: string;
  hint: string;
};

type AiTestOut = {
  ok: boolean;
  provider: string;
  model: string;
  reply: string;
  error: string;
};

const PROVIDER_LINKS: Record<string, string> = {
  deepseek: "https://platform.deepseek.com/",
  openai: "https://platform.openai.com/api-keys",
  qwen: "https://dashscope.aliyuncs.com/",
  xiaomi: "https://mimo-v2.com/settings/api-keys",
};

const PROVIDER_HINTS: Record<string, string> = {
  xiaomi:
    "须在 mimo-v2.com 控制台创建 API Key，只粘贴密钥字符串（勿粘贴英文提示文案）。默认模型 mimo-v2-flash。",
};

function apiKeyField(providerId: string) {
  return `${providerId}_api_key`;
}

type Props = {
  onSaved?: () => void;
  embedded?: boolean;
  /** 将输入框中的草稿 Key 同步给 AiHub，供顶部「测试连接」使用 */
  onDraftKeysChange?: (drafts: Record<string, string>) => void;
};

export function AiKeyConfig({ onSaved, embedded, onDraftKeysChange }: Props) {
  const [config, setConfig] = useState<AiConfig | null>(null);
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [saving, setSaving] = useState(false);
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .get<AiConfig>("/ai/config")
      .then((c) => {
        setConfig(c);
        setInputs({});
        setTouched({});
      })
      .catch(() => setConfig(null));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    onDraftKeysChange?.(inputs);
  }, [inputs, onDraftKeysChange]);

  const providers = config?.providers ?? [];
  const compact = isCompactList(providers.length, 4);

  const setField = (field: string, value: string) => {
    setInputs((prev) => ({ ...prev, [field]: value }));
    setTouched((prev) => ({ ...prev, [field]: true }));
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    const payload: Record<string, string> = {};
    Object.entries(touched).forEach(([field, isTouched]) => {
      if (isTouched && (inputs[field] || "").trim()) {
        payload[field] = inputs[field].trim();
      }
    });
    if (Object.keys(payload).length === 0) {
      setMessage("请填写至少一项 API Key 后再保存");
      setSaving(false);
      return;
    }
    try {
      const updated = await api.put<AiConfig>("/ai/config", payload);
      setConfig(updated);
      setInputs({});
      setTouched({});
      setMessage("已保存并生效，无需重启 API");
      onSaved?.();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const clearProvider = async (providerId: string) => {
    const field = apiKeyField(providerId);
    setSaving(true);
    try {
      const updated = await api.put<AiConfig>("/ai/config", { [field]: "" });
      setConfig(updated);
      setMessage(`已清除 ${providerId} 的 API Key`);
      onSaved?.();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "清除失败");
    } finally {
      setSaving(false);
    }
  };

  const testProvider = async (provider: ProviderConfig, draftKey: string) => {
    setTestingProvider(provider.id);
    setMessage(null);
    try {
      const result = await api.post<AiTestOut>("/ai/test", {
        provider: provider.id,
        api_key: draftKey.trim() || undefined,
      });
      if (result.ok) {
        setMessage(`${provider.name} 连通成功：${result.model}${result.reply ? `，${result.reply}` : ""}`);
      } else {
        setMessage(`${provider.name} 连通失败：${result.error || "未知错误"}`);
      }
    } catch (e) {
      setMessage(e instanceof Error ? `${provider.name} 连通失败：${e.message}` : `${provider.name} 连通失败`);
    } finally {
      setTestingProvider(null);
    }
  };

  const inner = (
    <>
      <div className="ai-panel-head">
        {embedded ? <span className="ai-panel-step">1</span> : null}
        <h2 className="ai-panel-title">配置 API Key</h2>
      </div>
      <p className="ai-panel-desc">{config?.hint || "加载中…"}</p>

      <CompactScrollPanel compact={compact} className="ai-key-provider-list" aria-label="模型 API Key 列表">
        <div className="ai-provider-grid">
          {providers.map((p) => {
            const field = apiKeyField(p.id);
            const link = PROVIDER_LINKS[p.id];
            const draftKey = inputs[field] || "";
            const canTest = p.configured || Boolean(draftKey.trim());
            return (
              <article
                key={p.id}
                className={`ai-provider-card${p.configured ? " is-configured" : ""}`}
              >
                <div className="ai-provider-card-head">
                  <div>
                    <span className="ai-provider-card-name">{p.name}</span>
                    <span className="ai-provider-card-model">{p.default_model}</span>
                  </div>
                  <span className="ai-provider-card-badge">{p.configured ? "已配置" : "未配置"}</span>
                </div>
                {link ? (
                  <a className="ai-provider-card-link" href={link} target="_blank" rel="noreferrer">
                    获取 API Key →
                  </a>
                ) : null}
                <input
                  type="password"
                  autoComplete="off"
                  placeholder={p.id === "xiaomi" ? "MiMo API Key" : "粘贴 API Key"}
                  value={inputs[field] || ""}
                  onChange={(e) => setField(field, e.target.value)}
                />
                {p.configured && !inputs[field] ? (
                  <p className="ai-provider-card-hint">当前：{p.masked_key || "已配置"}</p>
                ) : null}
                {PROVIDER_HINTS[p.id] ? (
                  <p className="ai-provider-card-hint">{PROVIDER_HINTS[p.id]}</p>
                ) : null}
                <div className="ai-provider-card-actions">
                  <BusyButton
                    type="button"
                    className="btn btn-ghost"
                    style={{ fontSize: "0.72rem", padding: "0.2rem 0.45rem" }}
                    disabled={saving || Boolean(testingProvider) || !canTest}
                    busy={testingProvider === p.id}
                    busyLabel="测试中…"
                    onClick={() => testProvider(p, draftKey)}
                  >
                    测试连接
                  </BusyButton>
                  {p.configured ? (
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ fontSize: "0.72rem", padding: "0.2rem 0.45rem" }}
                      onClick={() => clearProvider(p.id)}
                      disabled={saving || Boolean(testingProvider)}
                    >
                      清除 Key
                    </button>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      </CompactScrollPanel>

      <p className="ai-panel-hint">
        密钥保存在本机 <code className="ai-code">data/ai_secrets.json</code>，不提交 Git；也可在{" "}
        <code className="ai-code">.env</code> 中配置。
      </p>

      <div className="ai-panel-foot">
        <BusyButton type="button" className="btn btn-primary" onClick={save} busy={saving} busyLabel="保存中…">
          保存 API Key
        </BusyButton>
        <button type="button" className="btn btn-ghost" onClick={load} disabled={saving}>
          刷新
        </button>
      </div>

      <ActionStatusBar
        status={
          (saving
            ? { phase: "loading", message: "正在保存 API Key…" }
            : message
              ? {
                  phase: (message.includes("失败") || message.includes("请填写") ? "error" : "success") as
                    | "error"
                    | "success",
                  message,
                }
              : null) as ActionStatusState
        }
        onDismiss={() => setMessage(null)}
      />
    </>
  );

  if (embedded) {
    return <div className="ai-panel">{inner}</div>;
  }
  return (
    <section className="card" style={{ marginBottom: "1rem" }}>
      {inner}
    </section>
  );
}
