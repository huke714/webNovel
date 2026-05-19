"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { BusyButton } from "@/components/ActionStatus";
import { CompactScrollPanel, isCompactList } from "@/components/CompactScroll";

type RolesConfig = {
  creator_provider: string;
  reviewer_providers: string[];
  peer_review_enabled: boolean;
  reviewers: { provider: string; model: string; label: string }[];
  providers: {
    id: string;
    name: string;
    configured: boolean;
    default_model: string;
    is_creator: boolean;
    is_reviewer: boolean;
  }[];
  ready_for_review: boolean;
};

type Props = {
  onSaved?: () => void;
  embedded?: boolean;
};

export function AiRolesConfig({ onSaved, embedded }: Props) {
  const [roles, setRoles] = useState<RolesConfig | null>(null);
  const [creator, setCreator] = useState("deepseek");
  const [reviewers, setReviewers] = useState<string[]>([]);
  const [enabled, setEnabled] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .get<RolesConfig>("/ai/roles")
      .then((r) => {
        setRoles(r);
        setCreator(r.creator_provider);
        setReviewers(r.reviewer_providers);
        setEnabled(r.peer_review_enabled);
      })
      .catch(() => setRoles(null));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const providers = roles?.providers ?? [];
  const configured = useMemo(() => providers.filter((p) => p.configured), [providers]);
  const compactReviewers = isCompactList(providers.length, 5);

  const toggleReviewer = (id: string) => {
    if (id === creator) return;
    setReviewers((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const updated = await api.put<RolesConfig>("/ai/roles", {
        creator_provider: creator,
        reviewer_providers: reviewers.filter((id) => id !== creator),
        peer_review_enabled: enabled,
      });
      setRoles(updated);
      setMessage(
        updated.ready_for_review
          ? `已保存：主创作 ${updated.creator_provider}，${updated.reviewers.length} 个评审`
          : "已保存；请至少配置一个评审模型"
      );
      onSaved?.();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const reviewerRows = providers.map((p) => (
    <label
      key={p.id}
      className="model-reviewer-row"
      style={{
        opacity: !p.configured || p.id === creator ? 0.5 : 1,
        cursor: p.configured && p.id !== creator ? "pointer" : "not-allowed",
      }}
    >
      <input
        type="checkbox"
        checked={reviewers.includes(p.id)}
        disabled={!p.configured || p.id === creator || saving}
        onChange={() => toggleReviewer(p.id)}
      />
      <span className="model-reviewer-name">{p.name}</span>
      <span className="model-reviewer-model">{p.configured ? p.default_model : "未配置 Key"}</span>
      {p.id === creator ? <span className="model-reviewer-tag">主创作</span> : null}
    </label>
  ));

  const inner = (
    <>
      <div className="ai-panel-head">
        {embedded ? <span className="ai-panel-step">2</span> : null}
        <h2 className="ai-panel-title">主创作与评审</h2>
      </div>
      <p className="ai-panel-desc">
        主 AI 负责生成与润色；其他模型作为独立评审，并行打分并给出修改意见。
      </p>

      <div className="ai-roles-layout">
        <div className="ai-roles-block">
          <p className="ai-roles-block-title">主创作</p>
          <div className="ui-select-wrap model-select-wrap">
            <select
              className="ui-select"
              value={creator}
              onChange={(e) => {
                const next = e.target.value;
                setCreator(next);
                setReviewers((prev) => prev.filter((id) => id !== next));
              }}
              disabled={saving || configured.length === 0}
            >
              {configured.length === 0 ? (
                <option value="">请先配置 API Key</option>
              ) : (
                configured.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} · {p.default_model}
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        <div className="ai-roles-block">
          <p className="ai-roles-block-title">评审（可多选）</p>
          <CompactScrollPanel
            compact={compactReviewers}
            className="model-reviewer-list"
            aria-label="评审模型"
          >
            {reviewerRows.length > 0 ? reviewerRows : (
              <p className="ai-panel-hint" style={{ margin: 0 }}>暂无模型，请先完成步骤 1</p>
            )}
          </CompactScrollPanel>
        </div>
      </div>

      <label className="model-enable-row" style={{ marginTop: "0.85rem", marginBottom: 0 }}>
        <input
          type="checkbox"
          checked={enabled}
          onChange={(e) => setEnabled(e.target.checked)}
          disabled={saving}
        />
        启用多 AI 评审
      </label>

      <div className="ai-roles-footer">
        {roles?.ready_for_review ? (
          <p className="model-status-ok" style={{ marginBottom: "0.5rem" }}>
            当前评审：{roles.reviewers.map((r) => r.label).join("、")}
          </p>
        ) : (
          <p className="model-status-warn" style={{ marginBottom: "0.5rem" }}>
            请至少选一个已配置的评审模型（不同于主创作）
          </p>
        )}
        <div className="ai-panel-foot" style={{ marginTop: 0, paddingTop: 0, borderTop: "none" }}>
          <BusyButton type="button" className="btn btn-primary" onClick={save} busy={saving} busyLabel="保存中…">
            保存角色配置
          </BusyButton>
          <button type="button" className="btn btn-ghost" onClick={load} disabled={saving}>
            刷新
          </button>
        </div>
        {message ? (
          <p className={`model-save-msg${message.includes("失败") ? " is-error" : ""}`} style={{ marginTop: "0.5rem" }}>
            {message}
          </p>
        ) : null}
      </div>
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
