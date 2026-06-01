"use client";

import { useMemo } from "react";
import type { Chapter } from "@webnovel/shared";
import { chapterHasContent } from "@/lib/chapterContent";
import { BusyButton } from "@/components/ActionStatus";

const STRIP_MAX = 10;
const COMPACT_STRIP_SIZE = 8;

export function chapterLabel(ch: Chapter) {
  const t = (ch.title || "").trim();
  if (t) return t;
  return `第${ch.order_index}章`;
}

type NavigatorProps = {
  chapters: Chapter[];
  activeId?: string;
  onSelect: (ch: Chapter) => void;
  /** 生成进行中时禁止切换到其它章 */
  lockOtherChapters?: boolean;
  onAddChapter?: () => void | Promise<void>;
  addChapterBusy?: boolean;
  addChapterDisabled?: boolean;
};

function ChapterNavAddButton({
  onAddChapter,
  busy,
  disabled,
  className = "",
}: {
  onAddChapter: () => void | Promise<void>;
  busy?: boolean;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <BusyButton
      type="button"
      className={`btn chapter-nav-add${className ? ` ${className}` : ""}`}
      aria-label="新增章节"
      title="在末尾新增一章"
      disabled={disabled}
      busy={busy}
      busyLabel="添加中…"
      onClick={() => void onAddChapter()}
    >
      <span className="chapter-nav-add-icon" aria-hidden>
        +
      </span>
      <span className="chapter-nav-add-label">新增章节</span>
    </BusyButton>
  );
}

/** 写作页：章节切换（多章时用下拉 + 可滚动列表，避免按钮平铺堆叠） */
export function ChapterNavigator({
  chapters,
  activeId = "",
  onSelect,
  lockOtherChapters,
  onAddChapter,
  addChapterBusy,
  addChapterDisabled,
}: NavigatorProps) {
  const sorted = useMemo(
    () => [...chapters].sort((a, b) => a.order_index - b.order_index),
    [chapters]
  );
  const activeIndex = sorted.findIndex((c) => c.id === activeId);
  const compact = sorted.length > STRIP_MAX;
  const stripChapters = useMemo(() => {
    if (!compact) return sorted;
    if (activeIndex < 0) return sorted.slice(0, COMPACT_STRIP_SIZE);
    const beforeCount = Math.floor((COMPACT_STRIP_SIZE - 1) / 2);
    const start = Math.min(
      Math.max(0, activeIndex - beforeCount),
      Math.max(0, sorted.length - COMPACT_STRIP_SIZE)
    );
    return sorted.slice(start, start + COMPACT_STRIP_SIZE);
  }, [activeIndex, compact, sorted]);
  const addDisabled = addChapterDisabled || addChapterBusy;

  const trySelect = (ch: Chapter) => {
    if (lockOtherChapters && ch.id !== activeId) return;
    onSelect(ch);
  };

  const go = (delta: number) => {
    if (!sorted.length || activeIndex < 0) return;
    const next = Math.max(0, Math.min(sorted.length - 1, activeIndex + delta));
    trySelect(sorted[next]);
  };

  const chapterStrip = (
    <div
      className={`chapter-nav-strip ui-scroll${compact ? " chapter-nav-strip--compact" : ""}`}
      role="tablist"
      aria-label={compact ? "当前章节附近章节" : "章节"}
    >
      {stripChapters.map((ch) => {
        const active = ch.id === activeId;
        const disabled = lockOtherChapters && !active;
        return (
          <button
            key={ch.id}
            type="button"
            role="tab"
            aria-selected={active}
            className={`btn chapter-nav-chip ${active ? "btn-primary" : "btn-ghost"}`}
            disabled={disabled}
            title={disabled ? "生成进行中，请稍后再切换" : chapterLabel(ch)}
            onClick={() => trySelect(ch)}
          >
            {ch.order_index}. {chapterLabel(ch)}
          </button>
        );
      })}
      {onAddChapter ? (
        <ChapterNavAddButton
          onAddChapter={onAddChapter}
          busy={addChapterBusy}
          disabled={addDisabled}
        />
      ) : null}
    </div>
  );

  if (!sorted.length) {
    if (!onAddChapter) return null;
    return (
      <div className="chapter-nav">
        <ChapterNavAddButton
          onAddChapter={onAddChapter}
          busy={addChapterBusy}
          disabled={addDisabled}
        />
      </div>
    );
  }

  return (
    <div className="chapter-nav">
      <div className="chapter-nav-toolbar">
        <button
          type="button"
          className="btn btn-ghost chapter-nav-arrow"
          aria-label="上一章"
          disabled={activeIndex <= 0 || (lockOtherChapters && activeIndex <= 0)}
          onClick={() => go(-1)}
        >
          ◀
        </button>
        <div className="ui-select-wrap chapter-nav-select-wrap">
          <select
            className="ui-select chapter-nav-select"
            value={activeId}
            onChange={(e) => {
              const ch = sorted.find((c) => c.id === e.target.value);
              if (ch) trySelect(ch);
            }}
          >
            {sorted.map((ch) => (
              <option key={ch.id} value={ch.id} disabled={lockOtherChapters && ch.id !== activeId}>
                {ch.order_index}. {chapterLabel(ch)}
                {chapterHasContent(ch) ? " · 已有正文" : ""}
              </option>
            ))}
          </select>
        </div>
        <span className="chapter-nav-meta" aria-live="polite">
          第 {activeIndex >= 0 ? activeIndex + 1 : "—"} / {sorted.length} 章
        </span>
        <button
          type="button"
          className="btn btn-ghost chapter-nav-arrow"
          aria-label="下一章"
          disabled={activeIndex >= sorted.length - 1 || activeIndex < 0}
          onClick={() => go(1)}
        >
          ▶
        </button>
      </div>

      {chapterStrip}
    </div>
  );
}

type OutlineListProps = {
  chapters: Chapter[];
  onOpenChapter?: (ch: Chapter) => void;
};

/** 大纲页：可滚动章节列表，避免整页被章节条目撑满 */
export function ChapterOutlineList({ chapters, onOpenChapter }: OutlineListProps) {
  const sorted = useMemo(
    () => [...chapters].sort((a, b) => a.order_index - b.order_index),
    [chapters]
  );
  const generated = sorted.filter((c) => chapterHasContent(c)).length;

  if (!sorted.length) {
    return <p style={{ color: "var(--muted)", fontSize: "0.9rem" }}>暂无章节</p>;
  }

  return (
    <div>
      <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginBottom: "0.5rem" }}>
        共 {sorted.length} 章 · 已写正文 {generated} 章
        {onOpenChapter ? " · 点击行可进入写作" : ""}
      </p>
      <div className="ui-scroll-panel chapter-list-scroll ui-scroll chapter-outline-list">
        {sorted.map((ch) => {
          const outline = ch.outline_snapshot as { shuangdian_type?: string };
          if (onOpenChapter) {
            return (
              <button
                key={ch.id}
                type="button"
                className="chapter-outline-row"
                onClick={() => onOpenChapter(ch)}
              >
                <span className="chapter-outline-row-idx">{ch.order_index}</span>
                <span className="chapter-outline-row-main">
                  <span className="chapter-outline-row-title">{chapterLabel(ch)}</span>
                  {outline.shuangdian_type ? (
                    <span className="chapter-outline-row-meta">{outline.shuangdian_type}</span>
                  ) : null}
                </span>
                {chapterHasContent(ch) ? (
                  <span className="chapter-nav-badge">正文</span>
                ) : (
                  <span className="chapter-outline-row-meta">仅大纲</span>
                )}
              </button>
            );
          }
          return (
            <div key={ch.id} className="chapter-outline-row">
              <span className="chapter-outline-row-idx">{ch.order_index}</span>
              <span className="chapter-outline-row-main">
                <span className="chapter-outline-row-title">{chapterLabel(ch)}</span>
                {outline.shuangdian_type ? (
                  <span className="chapter-outline-row-meta">{outline.shuangdian_type}</span>
                ) : null}
              </span>
              {chapterHasContent(ch) ? (
                <span className="chapter-nav-badge">正文</span>
              ) : (
                <span className="chapter-outline-row-meta">仅大纲</span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
