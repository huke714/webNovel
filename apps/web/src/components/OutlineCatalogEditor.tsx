"use client";

import { useMemo, useState } from "react";
import type { Chapter } from "@webnovel/shared";
import { api } from "@/lib/api";
import { BusyButton } from "@/components/ActionStatus";
import { chapterLabel } from "@/components/ChapterNavigator";

type OutlineSnap = {
  core_events?: string[];
  shuangdian_type?: string;
  emotion_curve?: string[];
  target_words?: number;
  conflict?: string;
  gain?: string;
  hook?: string;
  forbidden?: string[];
  rule_tags?: string[];
};

type Draft = {
  title: string;
  coreEventsText: string;
  shuangdian: string;
  emotionText: string;
  targetWords: string;
  conflict: string;
  gain: string;
  hook: string;
  forbiddenText: string;
  ruleTagsText: string;
};

function draftFromChapter(ch: Chapter): Draft {
  const s = (ch.outline_snapshot || {}) as OutlineSnap;
  return {
    title: ch.title || "",
    coreEventsText: (s.core_events || []).join("\n"),
    shuangdian: s.shuangdian_type || "",
    emotionText: (s.emotion_curve || []).join("、"),
    targetWords: String(s.target_words ?? 3000),
    conflict: s.conflict || "",
    gain: s.gain || "",
    hook: s.hook || "",
    forbiddenText: (s.forbidden || []).join("\n"),
    ruleTagsText: (s.rule_tags || []).join("、"),
  };
}

function snapFromDraft(d: Draft): OutlineSnap {
  return {
    core_events: d.coreEventsText
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean),
    shuangdian_type: d.shuangdian.trim(),
    emotion_curve: d.emotionText
      .split(/[、,，]/)
      .map((x) => x.trim())
      .filter(Boolean),
    target_words: Math.max(500, Math.min(20000, Number(d.targetWords) || 3000)),
    conflict: d.conflict.trim(),
    gain: d.gain.trim(),
    hook: d.hook.trim(),
    forbidden: d.forbiddenText
      .split(/[\n,，]/)
      .map((x) => x.trim())
      .filter(Boolean),
    rule_tags: d.ruleTagsText
      .split(/[、,，\n]/)
      .map((x) => x.trim())
      .filter(Boolean),
  };
}

type Props = {
  bookId: string;
  chapters: Chapter[];
  onRefresh: () => void | Promise<void>;
  onOpenChapter?: (ch: Chapter) => void;
  disabled?: boolean;
};

export function OutlineCatalogEditor({ bookId, chapters, onRefresh, onOpenChapter, disabled }: Props) {
  const sorted = useMemo(
    () => [...chapters].sort((a, b) => a.order_index - b.order_index),
    [chapters]
  );
  const generated = sorted.filter((c) => (c.content || "").trim()).length;
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [listBusy, setListBusy] = useState<string | null>(null);

  const startEdit = (ch: Chapter) => {
    setEditingId(ch.id);
    setDraft(draftFromChapter(ch));
  };

  const cancelEdit = () => {
    setEditingId(null);
    setDraft(null);
  };

  const saveChapter = async (ch: Chapter) => {
    if (!draft) return;
    setBusyId(ch.id);
    try {
      await api.patch(`/chapters/${ch.id}`, {
        title: draft.title.trim() || `第${ch.order_index}章`,
        outline_snapshot: snapFromDraft(draft),
      });
      setEditingId(null);
      setDraft(null);
      await onRefresh();
    } finally {
      setBusyId(null);
    }
  };

  const moveChapter = async (ch: Chapter, delta: -1 | 1) => {
    const list = [...sorted];
    const i = list.findIndex((c) => c.id === ch.id);
    const j = i + delta;
    if (i < 0 || j < 0 || j >= list.length) return;
    [list[i], list[j]] = [list[j], list[i]];
    setListBusy(`move-${ch.id}`);
    try {
      await api.patch(`/books/${bookId}/outline/reorder`, {
        chapters: list.map((c, idx) => ({ chapter_id: c.id, order_index: idx + 1 })),
      });
      await onRefresh();
    } finally {
      setListBusy(null);
    }
  };

  const addChapter = async (insertAfter: number | null) => {
    setListBusy("add");
    try {
      await api.post(`/books/${bookId}/outline/chapters`, {
        title: `第${(insertAfter ?? sorted.length) + 1}章`,
        insert_after: insertAfter,
      });
      await onRefresh();
    } finally {
      setListBusy(null);
    }
  };

  const deleteChapter = async (ch: Chapter) => {
    const hasBody = Boolean((ch.content || "").trim());
    const msg = hasBody
      ? `删除「${chapterLabel(ch)}」将同时移除正文与相关记录，确定？`
      : `确定删除「${chapterLabel(ch)}」？`;
    if (!confirm(msg)) return;
    setListBusy(`del-${ch.id}`);
    try {
      await api.delete(`/books/${bookId}/outline/chapters/${ch.id}`);
      if (editingId === ch.id) cancelEdit();
      await onRefresh();
    } finally {
      setListBusy(null);
    }
  };

  if (!sorted.length) {
    return (
      <div className="outline-catalog">
        <p style={{ color: "var(--muted)", fontSize: "0.9rem" }}>暂无章节</p>
        <BusyButton
          type="button"
          className="btn btn-primary"
          style={{ marginTop: "0.5rem" }}
          disabled={disabled || !!listBusy}
          busy={listBusy === "add"}
          busyLabel="添加中…"
          onClick={() => addChapter(null)}
        >
          添加第一章
        </BusyButton>
      </div>
    );
  }

  return (
    <div className="outline-catalog">
      <div className="outline-catalog-head">
        <p className="outline-catalog-summary">
          共 {sorted.length} 章 · 已写正文 {generated} 章 · 可编辑标题、情节点与章节推进卡
        </p>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: "0.78rem" }}
          disabled={disabled || !!listBusy || !!editingId}
          busy={listBusy === "add"}
          busyLabel="添加中…"
          onClick={() => addChapter(sorted[sorted.length - 1]?.order_index ?? null)}
        >
          末尾添加一章
        </BusyButton>
      </div>

      <div className="ui-scroll-panel chapter-list-scroll ui-scroll chapter-outline-list outline-catalog-list">
        {sorted.map((ch, idx) => {
          const isEditing = editingId === ch.id;
          const snap = (ch.outline_snapshot || {}) as OutlineSnap;
          const rowBusy = busyId === ch.id || listBusy === `move-${ch.id}` || listBusy === `del-${ch.id}`;
          return (
            <div key={ch.id} className={`outline-catalog-item${isEditing ? " is-editing" : ""}`}>
              {!isEditing ? (
                <div className="outline-catalog-row">
                  <span className="chapter-outline-row-idx">{ch.order_index}</span>
                  <div className="chapter-outline-row-main">
                    <span className="chapter-outline-row-title">{chapterLabel(ch)}</span>
                    <span className="chapter-outline-row-meta">
                      {[snap.shuangdian_type, snap.conflict, snap.hook, (snap.core_events || []).slice(0, 2).join("；")]
                        .filter(Boolean)
                        .join(" · ") || "（未填大纲）"}
                    </span>
                  </div>
                  {(ch.content || "").trim() ? (
                    <span className="chapter-nav-badge">正文</span>
                  ) : (
                    <span className="chapter-outline-row-meta">仅大纲</span>
                  )}
                  <div className="outline-catalog-actions">
                    <button
                      type="button"
                      className="btn btn-ghost outline-catalog-btn"
                      disabled={disabled || rowBusy || idx === 0}
                      title="上移"
                      onClick={() => moveChapter(ch, -1)}
                    >
                      ↑
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost outline-catalog-btn"
                      disabled={disabled || rowBusy || idx === sorted.length - 1}
                      title="下移"
                      onClick={() => moveChapter(ch, 1)}
                    >
                      ↓
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost outline-catalog-btn"
                      disabled={disabled || rowBusy}
                      onClick={() => startEdit(ch)}
                    >
                      编辑
                    </button>
                    {onOpenChapter ? (
                      <button
                        type="button"
                        className="btn btn-ghost outline-catalog-btn"
                        disabled={disabled || rowBusy}
                        onClick={() => onOpenChapter(ch)}
                      >
                        写作
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="btn btn-ghost outline-catalog-btn is-danger"
                      disabled={disabled || rowBusy}
                      onClick={() => deleteChapter(ch)}
                    >
                      删
                    </button>
                  </div>
                </div>
              ) : (
                <div className="outline-catalog-form">
                  <label className="outline-catalog-field">
                    <span>章节标题</span>
                    <input
                      type="text"
                      value={draft?.title ?? ""}
                      onChange={(e) => setDraft((d) => (d ? { ...d, title: e.target.value } : d))}
                      disabled={busyId === ch.id}
                    />
                  </label>
                  <label className="outline-catalog-field">
                    <span>核心情节点（每行一条）</span>
                    <textarea
                      rows={4}
                      value={draft?.coreEventsText ?? ""}
                      onChange={(e) =>
                        setDraft((d) => (d ? { ...d, coreEventsText: e.target.value } : d))
                      }
                      disabled={busyId === ch.id}
                    />
                  </label>
                  <div className="outline-catalog-field-row">
                    <label className="outline-catalog-field">
                      <span>爽点类型</span>
                      <input
                        type="text"
                        value={draft?.shuangdian ?? ""}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, shuangdian: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                    <label className="outline-catalog-field">
                      <span>情绪曲线（顿号分隔）</span>
                      <input
                        type="text"
                        value={draft?.emotionText ?? ""}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, emotionText: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                    <label className="outline-catalog-field outline-catalog-field-narrow">
                      <span>目标字数</span>
                      <input
                        type="number"
                        min={500}
                        max={20000}
                        value={draft?.targetWords ?? "3000"}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, targetWords: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                  </div>
                  <div className="outline-catalog-field-row">
                    <label className="outline-catalog-field">
                      <span>本章冲突</span>
                      <input
                        type="text"
                        value={draft?.conflict ?? ""}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, conflict: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                    <label className="outline-catalog-field">
                      <span>本章收益</span>
                      <input
                        type="text"
                        value={draft?.gain ?? ""}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, gain: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                    <label className="outline-catalog-field">
                      <span>结尾钩子</span>
                      <input
                        type="text"
                        value={draft?.hook ?? ""}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, hook: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                  </div>
                  <div className="outline-catalog-field-row">
                    <label className="outline-catalog-field">
                      <span>本章禁止项（每行一条）</span>
                      <textarea
                        rows={3}
                        value={draft?.forbiddenText ?? ""}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, forbiddenText: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                    <label className="outline-catalog-field">
                      <span>规则标签（顿号分隔，如 twist_due、stage_climax_due）</span>
                      <textarea
                        rows={3}
                        value={draft?.ruleTagsText ?? ""}
                        onChange={(e) =>
                          setDraft((d) => (d ? { ...d, ruleTagsText: e.target.value } : d))
                        }
                        disabled={busyId === ch.id}
                      />
                    </label>
                  </div>
                  <p style={{ margin: "0.25rem 0 0", fontSize: "0.72rem", color: "var(--muted)" }}>
                    章节推进卡会注入正文生成，并参与规则引擎 V2 的节奏检查与一键修订。
                  </p>
                  <div className="outline-catalog-form-actions">
                    <BusyButton
                      type="button"
                      className="btn btn-primary"
                      busy={busyId === ch.id}
                      busyLabel="保存中…"
                      onClick={() => saveChapter(ch)}
                    >
                      保存
                    </BusyButton>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      disabled={busyId === ch.id}
                      onClick={cancelEdit}
                    >
                      取消
                    </button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
