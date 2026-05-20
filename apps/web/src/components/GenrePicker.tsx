"use client";

import { useCallback, useState } from "react";
import { BOOK_GENRES, type GenreSuggestResult } from "@webnovel/shared";
import { api } from "@/lib/api";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { CompactScrollPanel, isCompactList } from "@/components/CompactScroll";

type Props = {
  genre: string;
  onGenreChange: (genre: string) => void;
  logline: string;
  title?: string;
  disabled?: boolean;
};

export function GenrePicker({ genre, onGenreChange, logline, title = "", disabled }: Props) {
  const suggestAction = useActionFeedback();
  const [candidates, setCandidates] = useState<GenreSuggestResult["candidates"]>([]);

  const suggest = useCallback(async () => {
    if (!logline.trim()) {
      suggestAction.setStatus({ phase: "error", message: "请先填写梗概，再推荐类型" });
      return;
    }
    await suggestAction.run(
      "正在根据梗概推荐故事类型…",
      async () => {
        const res = await api.post<GenreSuggestResult>("/books/suggest-genre", {
          logline: logline.trim(),
          title: title.trim(),
        });
        onGenreChange(res.recommended);
        setCandidates(res.candidates);
      },
      "类型推荐完成，可点击切换"
    );
  }, [logline, title, onGenreChange, suggestAction]);

  const busy = suggestAction.status?.phase === "loading" || disabled;

  return (
    <div className="picker-stack">
      <div className="picker-head">
        <label className="field-label">故事类型</label>
        <BusyButton
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={suggest}
          disabled={busy}
          busy={suggestAction.status?.phase === "loading"}
          busyLabel="推荐中…"
        >
          根据梗概推荐
        </BusyButton>
      </div>
      <ActionStatusBar status={suggestAction.status} onDismiss={suggestAction.clear} />
      <CompactScrollPanel
        compact={isCompactList(BOOK_GENRES.length, 8)}
        className="genre-picker-scroll"
        aria-label="故事类型"
      >
        <div className="genre-chip-wrap" role="listbox" aria-label="故事类型">
        {BOOK_GENRES.map((g) => {
          const active = genre === g.label;
          return (
            <button
              key={g.label}
              type="button"
              role="option"
              aria-selected={active}
              title={g.description}
              disabled={busy}
              className={`chip${active ? " is-active" : ""}`}
              onClick={() => onGenreChange(g.label)}
            >
              {g.label}
            </button>
          );
        })}
        </div>
      </CompactScrollPanel>
      {candidates.length > 0 && (
        <ul className="suggestion-list">
          {candidates.map((c) => (
            <li key={c.genre}>
              <button
                type="button"
                className={`suggestion-link${genre === c.genre ? " is-active" : ""}`}
                disabled={busy}
                onClick={() => onGenreChange(c.genre)}
              >
                {c.genre}
              </button>
              <span> — {c.reason}</span>
              {c.confidence > 0 && (
                <span style={{ opacity: 0.7 }}> ({Math.round(c.confidence * 100)}%)</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
