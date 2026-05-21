"use client";

import { useMemo, useState } from "react";
import type { Chapter, Foreshadowing } from "@webnovel/shared";

export type ForeshadowDisplayStatus = "未回收" | "部分推进" | "已回收";

export type ClassifiedForeshadow = Foreshadowing & {
  displayStatus: ForeshadowDisplayStatus;
  plantOrder: number | null;
  resolveOrder: number | null;
  suggestRecoverOrder: number | null;
  inOutline: boolean;
};

export type ChapterForeshadowBuckets = {
  new: ClassifiedForeshadow[];
  referenced: ClassifiedForeshadow[];
  advancing: ClassifiedForeshadow[];
  resolved: ClassifiedForeshadow[];
  bookActive: ClassifiedForeshadow[];
};

const IMPORTANCE_LABEL: Record<string, string> = {
  high: "高",
  medium: "中",
  low: "低",
};

function chapterOrderById(chapters: Chapter[], chapterId: string | null): number | null {
  if (!chapterId) return null;
  const ch = chapters.find((c) => c.id === chapterId);
  return ch?.order_index ?? null;
}

function suggestRecoverOrder(plantOrder: number | null, importance: string): number | null {
  if (plantOrder == null || plantOrder < 1) return null;
  const gap =
    importance === "high" ? 6 : importance === "low" ? 14 : 10;
  return plantOrder + gap;
}

function classifyOne(
  f: Foreshadowing,
  chapter: Chapter,
  outlineIds: Set<string>,
  orderById: (id: string | null) => number | null
): ClassifiedForeshadow | null {
  const plantOrder = orderById(f.planted_chapter_id);
  const resolveOrder = orderById(f.resolved_chapter_id);
  const inOutline = outlineIds.has(f.id);
  const plantedHere = f.planted_chapter_id === chapter.id;
  const resolvedHere = f.resolved_chapter_id === chapter.id;

  let displayStatus: ForeshadowDisplayStatus = "未回收";
  if (f.status === "resolved" || resolvedHere) {
    displayStatus = "已回收";
  } else if (plantedHere || inOutline) {
    displayStatus = "部分推进";
  } else if (
    plantOrder != null &&
    chapter.order_index - plantOrder >= 3 &&
    f.status === "open"
  ) {
    displayStatus = "部分推进";
  }

  return {
    ...f,
    displayStatus,
    plantOrder,
    resolveOrder,
    suggestRecoverOrder: suggestRecoverOrder(plantOrder, f.importance),
    inOutline,
  };
}

export function classifyChapterForeshadowings(
  foreshadowings: Foreshadowing[],
  chapter: Chapter,
  chapters: Chapter[]
): ChapterForeshadowBuckets {
  const outlineIds = new Set(
    (chapter.outline_snapshot?.foreshadowing_ids || []).map(String)
  );
  const orderById = (id: string | null) => chapterOrderById(chapters, id);

  const newList: ClassifiedForeshadow[] = [];
  const referenced: ClassifiedForeshadow[] = [];
  const advancing: ClassifiedForeshadow[] = [];
  const resolved: ClassifiedForeshadow[] = [];
  const bookActive: ClassifiedForeshadow[] = [];

  for (const f of foreshadowings) {
    const row = classifyOne(f, chapter, outlineIds, orderById);
    if (!row) continue;

    const plantedHere = f.planted_chapter_id === chapter.id;
    const resolvedHere = f.resolved_chapter_id === chapter.id;
    const open = f.status === "open";

    if (plantedHere) {
      newList.push(row);
      continue;
    }
    if (resolvedHere) {
      resolved.push(row);
      continue;
    }
    if (open && outlineIds.has(f.id)) {
      referenced.push(row);
      continue;
    }
    if (open) {
      const plantOrder = row.plantOrder;
      if (plantOrder != null && plantOrder < chapter.order_index) {
        advancing.push(row);
      }
      bookActive.push(row);
    }
  }

  return { new: newList, referenced, advancing, resolved, bookActive };
}

export function countChapterForeshadowTouches(buckets: ChapterForeshadowBuckets): number {
  return (
    buckets.new.length +
    buckets.referenced.length +
    buckets.advancing.length +
    buckets.resolved.length
  );
}

type View = "chapter" | "bookActive";

type Props = {
  chapter: Chapter;
  chapters: Chapter[];
  foreshadowings: Foreshadowing[];
};

function ForeshadowCard({ item }: { item: ClassifiedForeshadow }) {
  const imp = IMPORTANCE_LABEL[item.importance] || item.importance;
  return (
    <li className="chapter-fs-card">
      <div className="chapter-fs-card-head">
        <span className={`chapter-fs-status is-${item.displayStatus === "已回收" ? "resolved" : item.displayStatus === "部分推进" ? "partial" : "open"}`}>
          {item.displayStatus}
        </span>
        <span className="chapter-fs-importance">重要度 {imp}</span>
      </div>
      <p className="chapter-fs-desc">{item.description}</p>
      <dl className="chapter-fs-meta">
        {item.plantOrder != null ? (
          <div>
            <dt>埋设</dt>
            <dd>第 {item.plantOrder} 章</dd>
          </div>
        ) : null}
        {item.resolveOrder != null ? (
          <div>
            <dt>回收</dt>
            <dd>第 {item.resolveOrder} 章</dd>
          </div>
        ) : null}
        {item.inOutline ? (
          <div>
            <dt>推进卡</dt>
            <dd>本章大纲已关联</dd>
          </div>
        ) : null}
        {item.suggestRecoverOrder != null && item.displayStatus !== "已回收" ? (
          <div>
            <dt>建议回收</dt>
            <dd>约第 {item.suggestRecoverOrder} 章前后</dd>
          </div>
        ) : null}
      </dl>
    </li>
  );
}

function ForeshadowSection({
  title,
  items,
  emptyHint,
}: {
  title: string;
  items: ClassifiedForeshadow[];
  emptyHint: string;
}) {
  return (
    <section className="chapter-fs-section">
      <h4 className="chapter-fs-section-title">
        {title}
        {items.length > 0 ? (
          <span className="chapter-fs-section-count">{items.length}</span>
        ) : null}
      </h4>
      {items.length === 0 ? (
        <p className="chapter-fs-empty">{emptyHint}</p>
      ) : (
        <ul className="chapter-fs-list">
          {items.map((item) => (
            <ForeshadowCard key={item.id} item={item} />
          ))}
        </ul>
      )}
    </section>
  );
}

/** 本章伏笔：按新增 / 引用 / 推进 / 已回收分组，并可查看全书活跃伏笔 */
export function ChapterForeshadowPanel({ chapter, chapters, foreshadowings }: Props) {
  const [view, setView] = useState<View>("chapter");
  const buckets = useMemo(
    () => classifyChapterForeshadowings(foreshadowings, chapter, chapters),
    [foreshadowings, chapter, chapters]
  );

  const chapterEmpty =
    buckets.new.length === 0 &&
    buckets.referenced.length === 0 &&
    buckets.advancing.length === 0 &&
    buckets.resolved.length === 0;

  return (
    <div className="chapter-fs-panel">
      <div className="chapter-fs-toolbar">
        <button
          type="button"
          className={`btn btn-sm${view === "chapter" ? " btn-primary" : " btn-ghost"}`}
          onClick={() => setView("chapter")}
        >
          本章伏笔
        </button>
        <button
          type="button"
          className={`btn btn-sm${view === "bookActive" ? " btn-primary" : " btn-ghost"}`}
          onClick={() => setView("bookActive")}
        >
          全章活跃伏笔
          {buckets.bookActive.length > 0 ? (
            <span className="chapter-fs-toolbar-count">{buckets.bookActive.length}</span>
          ) : null}
        </button>
      </div>

      {view === "bookActive" ? (
        <>
          <p className="chapter-fs-hint">
            全书仍未回收、正在推进的伏笔，便于检查遗忘设定与规划回收节奏。
          </p>
          {buckets.bookActive.length === 0 ? (
            <p className="chapter-fs-empty">暂无活跃伏笔</p>
          ) : (
            <ul className="chapter-fs-list">
              {buckets.bookActive.map((item) => (
                <ForeshadowCard key={item.id} item={item} />
              ))}
            </ul>
          )}
        </>
      ) : chapterEmpty ? (
        <p className="chapter-fs-empty">
          本章尚未埋设或回收伏笔；生成正文后 AI 会自动识别新伏笔与回收。可在推进卡中关联既有伏笔。
        </p>
      ) : (
        <>
          <ForeshadowSection
            title="新增伏笔"
            items={buckets.new}
            emptyHint="本章尚未埋设新伏笔"
          />
          <ForeshadowSection
            title="本章引用伏笔"
            items={buckets.referenced}
            emptyHint="推进卡未关联伏笔；可在章节大纲中勾选要呼应的伏笔"
          />
          <ForeshadowSection
            title="推进伏笔"
            items={buckets.advancing}
            emptyHint="暂无需在本章之外持续跟进的开放伏笔"
          />
          <ForeshadowSection
            title="已回收伏笔"
            items={buckets.resolved}
            emptyHint="本章尚未回收伏笔"
          />
        </>
      )}

      <p className="chapter-fs-footnote">
        保存或 AI 生成章节时会自动更新摘要与伏笔状态；长期未推进的伏笔可在「全章活跃伏笔」中集中查看。
      </p>
    </div>
  );
}
