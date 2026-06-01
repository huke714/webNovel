"use client";

import { useMemo, useState } from "react";
import type { Chapter } from "@webnovel/shared";
import { api } from "@/lib/api";
import { BusyButton } from "@/components/ActionStatus";
import { chapterLabel } from "@/components/ChapterNavigator";
import { chapterHasContent } from "@/lib/chapterContent";
import { useConfirm } from "@/components/ConfirmProvider";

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
  const confirm = useConfirm();
  const sorted = useMemo(
    () => [...chapters].sort((a, b) => a.order_index - b.order_index),
    [chapters]
  );
  const generated = sorted.filter((c) => chapterHasContent(c)).length;
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [listBusy, setListBusy] = useState<string | null>(null);
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set());

  const startEdit = (ch: Chapter) => {
    setEditingId(ch.id);
    setDraft(draftFromChapter(ch));
  };

  const cancelEdit = () => {
    setEditingId(null);
    setDraft(null);
  };

  const cancelRename = () => {
    setRenamingId(null);
    setRenameDraft("");
  };

  const startRename = (ch: Chapter) => {
    if (disabled || selectMode) return;
    cancelEdit();
    setRenamingId(ch.id);
    setRenameDraft(ch.title || "");
  };

  const saveRename = async (ch: Chapter) => {
    if (renamingId !== ch.id) return;
    const title = renameDraft.trim() || `第${ch.order_index}章`;
    const current = (ch.title || "").trim();
    cancelRename();
    if (title === current) return;
    setBusyId(ch.id);
    try {
      await api.patch(`/chapters/${ch.id}`, { title });
      await onRefresh();
    } finally {
      setBusyId(null);
    }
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
    if (
      !(await confirm({
        title: "删除章节",
        message: msg,
        confirmText: "删除章节",
        tone: "danger",
      }))
    ) return;
    setListBusy(`del-${ch.id}`);
    try {
      await api.delete(`/books/${bookId}/outline/chapters/${ch.id}`);
      if (editingId === ch.id) cancelEdit();
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(ch.id);
        return next;
      });
      await onRefresh();
    } finally {
      setListBusy(null);
    }
  };

  const toggleSelected = (chapterId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(chapterId)) next.delete(chapterId);
      else next.add(chapterId);
      return next;
    });
  };

  const selectAll = () => setSelectedIds(new Set(sorted.map((c) => c.id)));

  const invertSelection = () => {
    const next = new Set<string>();
    for (const c of sorted) {
      if (!selectedIds.has(c.id)) next.add(c.id);
    }
    setSelectedIds(next);
  };

  const clearSelection = () => setSelectedIds(new Set());

  const exitSelectMode = () => {
    setSelectMode(false);
    clearSelection();
  };

  const deleteSelectedChapters = async () => {
    const ids = [...selectedIds];
    if (!ids.length) return;
    const picked = sorted.filter((c) => selectedIds.has(c.id));
    const withBody = picked.filter((c) => chapterHasContent(c)).length;
    const msg =
      withBody > 0
        ? `将删除 ${picked.length} 章（其中 ${withBody} 章含正文），并移除相关记录，确定？`
        : `确定删除选中的 ${picked.length} 章？`;
    if (
      !(await confirm({
        title: "批量删除章节",
        message: msg,
        confirmText: "删除选中",
        tone: "danger",
      }))
    ) return;
    setListBusy("batch-del");
    try {
      await api.post(`/books/${bookId}/outline/chapters/batch-delete`, {
        chapter_ids: ids,
      });
      if (editingId && selectedIds.has(editingId)) cancelEdit();
      exitSelectMode();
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
          共 {sorted.length} 章 · 已写正文 {generated} 章 · 双击标题可快速改名，或点编辑修改推进卡
        </p>
        <div className="outline-catalog-head-actions">
          {selectMode ? (
            <div className="outline-catalog-toolbar-group">
              <span className="outline-catalog-select-meta">
                已选 {selectedIds.size} / {sorted.length}
              </span>
              <div className="outline-catalog-btn-group" role="group" aria-label="选择操作">
                <button
                  type="button"
                  className="outline-catalog-tool-btn"
                  disabled={disabled || !!listBusy || !!editingId || !!renamingId}
                  onClick={selectAll}
                >
                  全选
                </button>
                <button
                  type="button"
                  className="outline-catalog-tool-btn"
                  disabled={disabled || !!listBusy || !!editingId || !!renamingId}
                  onClick={invertSelection}
                >
                  反选
                </button>
                <button
                  type="button"
                  className="outline-catalog-tool-btn"
                  disabled={disabled || !!listBusy || !!editingId || !!renamingId || selectedIds.size === 0}
                  onClick={clearSelection}
                >
                  清空
                </button>
              </div>
              <BusyButton
                type="button"
                className="outline-catalog-tool-btn is-danger"
                disabled={disabled || !!listBusy || !!editingId || !!renamingId || selectedIds.size === 0}
                busy={listBusy === "batch-del"}
                busyLabel="删除中…"
                onClick={deleteSelectedChapters}
              >
                删除选中
              </BusyButton>
              <button
                type="button"
                className="outline-catalog-tool-btn"
                disabled={disabled || !!listBusy}
                onClick={exitSelectMode}
              >
                取消
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="outline-catalog-tool-btn"
              disabled={disabled || !!listBusy || !!editingId || !!renamingId}
              onClick={() => setSelectMode(true)}
            >
              批量选择
            </button>
          )}
          <BusyButton
            type="button"
            className="btn btn-primary outline-catalog-add-btn"
            disabled={disabled || !!listBusy || !!editingId || !!renamingId || selectMode}
            busy={listBusy === "add"}
            busyLabel="添加中…"
            onClick={() => addChapter(sorted[sorted.length - 1]?.order_index ?? null)}
          >
            末尾添加一章
          </BusyButton>
        </div>
      </div>

      <div className="ui-scroll-panel chapter-list-scroll ui-scroll chapter-outline-list outline-catalog-list">
        {sorted.map((ch, idx) => {
          const isEditing = editingId === ch.id;
          const snap = (ch.outline_snapshot || {}) as OutlineSnap;
          const rowBusy =
            busyId === ch.id ||
            listBusy === `move-${ch.id}` ||
            listBusy === `del-${ch.id}` ||
            listBusy === "batch-del";
          const isSelected = selectedIds.has(ch.id);
          return (
            <div
              key={ch.id}
              className={`outline-catalog-item${isEditing ? " is-editing" : ""}${isSelected ? " is-selected" : ""}`}
            >
              {!isEditing ? (
                <div className="outline-catalog-row">
                  {selectMode ? (
                    <label className="outline-catalog-check" title="选择本章">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        disabled={disabled || rowBusy}
                        onChange={() => toggleSelected(ch.id)}
                      />
                    </label>
                  ) : null}
                  <span className="chapter-outline-row-idx">{ch.order_index}</span>
                  <div className="chapter-outline-row-main">
                    {renamingId === ch.id ? (
                      <input
                        type="text"
                        className="outline-catalog-title-input"
                        value={renameDraft}
                        autoFocus
                        disabled={disabled || rowBusy}
                        placeholder={`第${ch.order_index}章`}
                        aria-label="章节标题"
                        onChange={(e) => setRenameDraft(e.target.value)}
                        onBlur={() => void saveRename(ch)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            e.currentTarget.blur();
                          } else if (e.key === "Escape") {
                            cancelRename();
                          }
                        }}
                      />
                    ) : (
                      <span
                        className="chapter-outline-row-title outline-catalog-title-editable"
                        title="双击修改标题"
                        onDoubleClick={() => startRename(ch)}
                      >
                        {chapterLabel(ch)}
                      </span>
                    )}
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
                    <div className="outline-catalog-btn-group outline-catalog-btn-group--icon" role="group" aria-label="调整顺序">
                      <button
                        type="button"
                        className="outline-catalog-row-btn"
                        disabled={disabled || rowBusy || idx === 0}
                        title="上移"
                        aria-label="上移"
                        onClick={() => moveChapter(ch, -1)}
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        className="outline-catalog-row-btn"
                        disabled={disabled || rowBusy || idx === sorted.length - 1}
                        title="下移"
                        aria-label="下移"
                        onClick={() => moveChapter(ch, 1)}
                      >
                        ↓
                      </button>
                    </div>
                    <button
                      type="button"
                      className="outline-catalog-row-btn"
                      disabled={disabled || rowBusy}
                      onClick={() => startEdit(ch)}
                    >
                      编辑
                    </button>
                    {onOpenChapter ? (
                      <button
                        type="button"
                        className="outline-catalog-row-btn outline-catalog-row-btn--primary"
                        disabled={disabled || rowBusy}
                        onClick={() => onOpenChapter(ch)}
                      >
                        写作
                      </button>
                    ) : null}
                    {!selectMode ? (
                      <button
                        type="button"
                        className="outline-catalog-row-btn is-danger"
                        disabled={disabled || rowBusy}
                        onClick={() => deleteChapter(ch)}
                      >
                        删除
                      </button>
                    ) : null}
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
                    章节推进卡会注入正文生成，并参与 AI 章节诊断的节奏与设定检查。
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
