"use client";

import { useMemo } from "react";
import type { Chapter } from "@webnovel/shared";

/** 默认展示上一章摘要时的字数区间 */
export const PRIOR_CHAPTER_SUMMARY_MIN = 100;
export const PRIOR_CHAPTER_SUMMARY_MAX = 300;

const RECAP_MAX = 5;
const SNIPPET_LEN = PRIOR_CHAPTER_SUMMARY_MAX;
const SNIPPET_LEN_EXPANDED = PRIOR_CHAPTER_SUMMARY_MAX;

function recapText(ch: Chapter, expanded: boolean): string {
  const limit = expanded ? SNIPPET_LEN_EXPANDED : SNIPPET_LEN;
  const summary = (ch.summary || "").trim();
  if (summary) {
    if (summary.length <= limit) return summary;
    return `${summary.slice(0, limit)}…`;
  }
  const body = (ch.content || "").replace(/\s+/g, " ").trim();
  if (!body) return "";
  if (body.length <= limit) return body;
  return `${body.slice(0, limit)}…`;
}

export type PriorRecapItem = {
  order_index: number;
  title: string;
  text: string;
  hasSummary: boolean;
};

export function buildPriorChapterSummary(
  chapters: Chapter[],
  current: Chapter,
  expanded = false
): PriorRecapItem | null {
  const prior = [...chapters]
    .filter((c) => c.order_index < current.order_index)
    .sort((a, b) => a.order_index - b.order_index)
    .pop();
  if (!prior) return null;
  const text = recapText(prior, expanded);
  if (!text) return null;
  return {
    order_index: prior.order_index,
    title: (prior.title || "").trim() || `第${prior.order_index}章`,
    text,
    hasSummary: Boolean((prior.summary || "").trim()),
  };
}

export function buildPriorRecap(
  chapters: Chapter[],
  current: Chapter,
  expanded = false
): PriorRecapItem[] {
  return [...chapters]
    .filter((c) => c.order_index < current.order_index)
    .sort((a, b) => a.order_index - b.order_index)
    .slice(-RECAP_MAX)
    .map((ch) => {
      const text = recapText(ch, expanded);
      return {
        order_index: ch.order_index,
        title: (ch.title || "").trim() || `第${ch.order_index}章`,
        text,
        hasSummary: Boolean((ch.summary || "").trim()),
      };
    })
    .filter((item) => item.text);
}

type Props = {
  chapters: Chapter[];
  current: Chapter;
  className?: string;
  /** 弹窗/宽面板：摘要上限 300 字 */
  expanded?: boolean;
};

/** 上一章核心剧情摘要，便于续写对照 */
export function ChapterPriorRecap({ chapters, current, className = "", expanded = false }: Props) {
  const item = useMemo(
    () => buildPriorChapterSummary(chapters, current, expanded),
    [chapters, current, expanded]
  );
  const isFirst = current.order_index <= 1;

  return (
    <section
      className={`chapter-recap${expanded ? " chapter-recap--expanded" : ""} ${className}`.trim()}
    >
      <header className="chapter-recap-header">
        <h3 className="chapter-recap-title">前章摘要</h3>
        {item ? (
          <span className="chapter-recap-meta">
            第 {item.order_index} 章
            <span
              className={`chapter-recap-badge${item.hasSummary ? " is-summary" : ""}`}
              style={{ marginLeft: "0.35rem" }}
            >
              {item.hasSummary ? "AI 摘要" : "正文摘录"}
            </span>
          </span>
        ) : null}
      </header>

      {isFirst && !item ? (
        <p className="chapter-recap-empty">
          <span className="chapter-recap-empty-icon" aria-hidden>
            —
          </span>
          本书开篇，暂无前章摘要。
        </p>
      ) : !item ? (
        <p className="chapter-recap-empty">
          上一章尚无摘要或正文；保存或生成章节后会自动提炼关键剧情、人物状态与冲突进展。
        </p>
      ) : (
        <article className="chapter-recap-single">
          <h4 className="chapter-recap-single-title" title={item.title}>
            {item.title}
          </h4>
          <p className="chapter-recap-text chapter-recap-single-text">{item.text}</p>
          <p className="chapter-recap-footnote">
            摘要约 {PRIOR_CHAPTER_SUMMARY_MIN}–{PRIOR_CHAPTER_SUMMARY_MAX} 字，优先使用章节保存时生成的 AI 摘要。
          </p>
        </article>
      )}
    </section>
  );
}
