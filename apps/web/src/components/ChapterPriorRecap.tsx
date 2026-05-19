"use client";

import { useMemo } from "react";
import type { Chapter } from "@webnovel/shared";

const RECAP_MAX = 5;
const SNIPPET_LEN = 220;

function recapText(ch: Chapter): string {
  const summary = (ch.summary || "").trim();
  if (summary) return summary;
  const body = (ch.content || "").replace(/\s+/g, " ").trim();
  if (!body) return "";
  if (body.length <= SNIPPET_LEN) return body;
  return `${body.slice(0, SNIPPET_LEN)}…`;
}

export type PriorRecapItem = {
  order_index: number;
  title: string;
  text: string;
  hasSummary: boolean;
};

export function buildPriorRecap(chapters: Chapter[], current: Chapter): PriorRecapItem[] {
  return [...chapters]
    .filter((c) => c.order_index < current.order_index)
    .sort((a, b) => a.order_index - b.order_index)
    .slice(-RECAP_MAX)
    .map((ch) => {
      const text = recapText(ch);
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
};

/** 写作侧栏：前几章摘要，便于对照本章大纲续写 */
export function ChapterPriorRecap({ chapters, current, className = "" }: Props) {
  const items = useMemo(() => buildPriorRecap(chapters, current), [chapters, current]);
  const isFirst = current.order_index <= 1;

  return (
    <section className={`chapter-recap ${className}`.trim()}>
      <h3 className="chapter-recap-title">前情回顾</h3>
      {isFirst && items.length === 0 ? (
        <p className="chapter-recap-empty">本书开篇，暂无前章摘要。</p>
      ) : items.length === 0 ? (
        <p className="chapter-recap-empty">
          前 {current.order_index - 1} 章尚无摘要或正文，生成或保存章节后会自动出现在此处。
        </p>
      ) : (
        <ul className="chapter-recap-list ui-scroll">
          {items.map((item) => (
            <li key={item.order_index} className="chapter-recap-item">
              <div className="chapter-recap-item-head">
                <span className="chapter-recap-idx">{item.order_index}</span>
                <span className="chapter-recap-ch-title">{item.title}</span>
              </div>
              <p className="chapter-recap-text">{item.text}</p>
              {!item.hasSummary && (
                <span className="chapter-recap-tag">正文摘录</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {items.length > 0 && current.order_index > RECAP_MAX + 1 ? (
        <p className="chapter-recap-hint">仅显示最近 {RECAP_MAX} 章</p>
      ) : null}
    </section>
  );
}
