"use client";

import { useCallback, useState } from "react";
import type { TitleSuggestResult } from "@webnovel/shared";
import { api } from "@/lib/api";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";

type Props = {
  title: string;
  onTitleChange: (title: string) => void;
  logline: string;
  genre: string;
  disabled?: boolean;
};

export function TitlePicker({ title, onTitleChange, logline, genre, disabled }: Props) {
  const suggestAction = useActionFeedback();
  const [candidates, setCandidates] = useState<TitleSuggestResult["candidates"]>([]);

  const suggest = useCallback(async () => {
    if (!logline.trim()) {
      suggestAction.setStatus({ phase: "error", message: "请先填写梗概，再生成书名" });
      return;
    }
    await suggestAction.run(
      "正在根据梗概与类型生成备选书名…",
      async () => {
        const res = await api.post<TitleSuggestResult>("/books/suggest-title", {
          logline: logline.trim(),
          genre,
          title: title.trim(),
        });
        onTitleChange(res.recommended);
        setCandidates(res.candidates);
      },
      "书名推荐完成，点击下方可选用"
    );
  }, [logline, genre, title, onTitleChange, suggestAction]);

  const busy = suggestAction.status?.phase === "loading" || disabled;

  return (
    <div className="picker-stack">
      <div className="title-picker-row">
        <input
          placeholder="书名"
          value={title}
          onChange={(e) => onTitleChange(e.target.value)}
          disabled={busy}
          className="title-picker-input"
        />
        <BusyButton
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={suggest}
          disabled={busy}
          busy={suggestAction.status?.phase === "loading"}
          busyLabel="生成中…"
        >
          生成备选书名
        </BusyButton>
      </div>
      <ActionStatusBar status={suggestAction.status} onDismiss={suggestAction.clear} />
      {candidates.length > 0 && (
        <ul className="title-suggestion-list">
          {candidates.map((c) => {
            const active = title === c.title;
            return (
              <li
                key={c.title}
                className={`title-suggestion-item${active ? " is-active" : ""}${busy ? " is-disabled" : ""}`}
                onClick={() => !busy && onTitleChange(c.title)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (!busy && (e.key === "Enter" || e.key === " ")) {
                    e.preventDefault();
                    onTitleChange(c.title);
                  }
                }}
              >
                <strong>{c.title}</strong>
                <span>— {c.reason}</span>
                {c.confidence > 0 && (
                  <span style={{ color: "var(--muted)", opacity: 0.7, marginLeft: "0.25rem" }}>
                    ({Math.round(c.confidence * 100)}%)
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
