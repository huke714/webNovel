"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ActionStatusBar, BusyButton, type ActionStatusState } from "@/components/ActionStatus";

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

type KeyInputs = {
  deepseek_api_key: string;
  openai_api_key: string;
  qwen_api_key: string;
};

const EMPTY_INPUTS: KeyInputs = {
  deepseek_api_key: "",
  openai_api_key: "",
  qwen_api_key: "",
};

export function AiKeyConfig({ onSaved }: { onSaved?: () => void }) {
  const [config, setConfig] = useState<AiConfig | null>(null);
  const [inputs, setInputs] = useState<KeyInputs>(EMPTY_INPUTS);
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .get<AiConfig>("/ai/config")
      .then((c) => {
        setConfig(c);
        setInputs(EMPTY_INPUTS);
        setTouched({});
      })
      .catch(() => setConfig(null));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const setField = (field: keyof KeyInputs, value: string) => {
    setInputs((prev) => ({ ...prev, [field]: value }));
    setTouched((prev) => ({ ...prev, [field]: true }));
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    const payload: Record<string, string> = {};
    (Object.keys(inputs) as (keyof KeyInputs)[]).forEach((field) => {
      if (touched[field] && inputs[field].trim()) {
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
      setInputs(EMPTY_INPUTS);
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
    const field =
      providerId === "deepseek"
        ? "deepseek_api_key"
        : providerId === "openai"
          ? "openai_api_key"
          : "qwen_api_key";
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

  return (
    <section className="card" style={{ marginBottom: "1rem" }}>
      <h2 style={{ fontSize: "1.1rem", marginBottom: "0.5rem" }}>配置 API Key</h2>
      <p style={{ color: "var(--muted)", fontSize: "0.85rem", marginBottom: "1rem" }}>
        {config?.hint || "加载中…"}
      </p>

      <ProviderKeyRow
        label="DeepSeek"
        configured={config?.providers.find((p) => p.id === "deepseek")?.configured}
        masked={config?.providers.find((p) => p.id === "deepseek")?.masked_key}
        placeholder="sk-..."
        value={inputs.deepseek_api_key}
        onChange={(v) => setField("deepseek_api_key", v)}
        onClear={() => clearProvider("deepseek")}
        linkHref="https://platform.deepseek.com/"
      />

      <ProviderKeyRow
        label="OpenAI"
        configured={config?.providers.find((p) => p.id === "openai")?.configured}
        masked={config?.providers.find((p) => p.id === "openai")?.masked_key}
        placeholder="sk-..."
        value={inputs.openai_api_key}
        onChange={(v) => setField("openai_api_key", v)}
        onClear={() => clearProvider("openai")}
        linkHref="https://platform.openai.com/api-keys"
      />

      <ProviderKeyRow
        label="通义千问"
        configured={config?.providers.find((p) => p.id === "qwen")?.configured}
        masked={config?.providers.find((p) => p.id === "qwen")?.masked_key}
        placeholder="sk-..."
        value={inputs.qwen_api_key}
        onChange={(v) => setField("qwen_api_key", v)}
        onClear={() => clearProvider("qwen")}
        linkHref="https://dashscope.console.aliyun.com/"
      />

      <p style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.75rem" }}>
        密钥仅保存在本机 <code className="ai-code">data/ai_secrets.json</code>，不会提交 Git。也可继续在{" "}
        <code className="ai-code">.env</code> 中配置。
      </p>

      <div style={{ display: "flex", gap: "0.5rem", marginTop: "1rem", flexWrap: "wrap" }}>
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
      />
    </section>
  );
}

function ProviderKeyRow({
  label,
  configured,
  masked,
  placeholder,
  value,
  onChange,
  onClear,
  linkHref,
}: {
  label: string;
  configured?: boolean;
  masked?: string;
  placeholder: string;
  value: string;
  onChange: (v: string) => void;
  onClear: () => void;
  linkHref: string;
}) {
  return (
    <div
      style={{
        marginBottom: "1rem",
        paddingBottom: "1rem",
        borderBottom: "1px solid var(--border)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.35rem" }}>
        <label style={{ fontWeight: 600, fontSize: "0.9rem" }}>
          {label}{" "}
          <span style={{ color: configured ? "var(--success)" : "var(--muted)", fontWeight: 400 }}>
            {configured ? `（已配置 ${masked}）` : "（未配置）"}
          </span>
        </label>
        <a href={linkHref} target="_blank" rel="noreferrer" style={{ fontSize: "0.75rem" }}>
          获取 Key
        </a>
      </div>
      <input
        type="password"
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        style={{ width: "100%", marginBottom: "0.35rem" }}
      />
      {configured && (
        <button
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: "0.75rem", padding: "0.25rem 0.5rem" }}
          onClick={onClear}
        >
          清除此 Key
        </button>
      )}
    </div>
  );
}
