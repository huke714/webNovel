"use client";

import Link from "next/link";
import { useState } from "react";
import type { Book } from "@webnovel/shared";
import { api } from "@/lib/api";
import { GenrePicker } from "@/components/GenrePicker";
import { TitlePicker } from "@/components/TitlePicker";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";

type Props = {
  book: Book;
  onChanged: () => void;
};

export function BookShelfCard({ book, onChanged }: Props) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(book.title);
  const [logline, setLogline] = useState(book.logline);
  const [genre, setGenre] = useState(book.genre);
  const action = useActionFeedback();
  const [activeBtn, setActiveBtn] = useState<"save" | "delete" | null>(null);
  const busy = action.status?.phase === "loading";

  const save = async () => {
    setActiveBtn("save");
    try {
      await action.run(
        "正在保存书籍信息…",
        async () => {
          await api.patch<Book>(`/books/${book.id}`, {
            title: title.trim(),
            logline: logline.trim(),
            genre,
          });
          setEditing(false);
          onChanged();
        },
        "书籍信息已保存"
      );
    } finally {
      setActiveBtn(null);
    }
  };

  const deleteBook = async () => {
    if (!confirm(`确定删除《${book.title}》？此操作不可恢复，将删除全书章节与大纲。`)) return;
    setActiveBtn("delete");
    try {
      await action.run(
        "正在删除书籍…",
        async () => {
          await api.delete(`/books/${book.id}`);
          onChanged();
        },
        "书籍已删除"
      );
    } finally {
      setActiveBtn(null);
    }
  };

  return (
    <li className="card">
      <ActionStatusBar status={action.status} onDismiss={action.clear} />
      {editing ? (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          <textarea value={logline} onChange={(e) => setLogline(e.target.value)} placeholder="梗概" rows={2} />
          <GenrePicker genre={genre} onGenreChange={setGenre} logline={logline} title={title} disabled={busy} />
          <TitlePicker title={title} onTitleChange={setTitle} logline={logline} genre={genre} disabled={busy} />
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <BusyButton type="button" className="btn btn-primary" onClick={save} disabled={busy} busy={activeBtn === "save"} busyLabel="保存中…">
              保存
            </BusyButton>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => {
                setTitle(book.title);
                setLogline(book.logline);
                setGenre(book.genre);
                setEditing(false);
              }}
              disabled={busy}
            >
              取消
            </button>
          </div>
        </div>
      ) : (
        <>
          <Link href={`/books/${book.id}?tab=write`}>
            <h3>{book.title}</h3>
            <p style={{ color: "var(--muted)", fontSize: "0.9rem", marginTop: "0.25rem" }}>
              {book.logline || "暂无梗概"}
            </p>
            <span style={{ fontSize: "0.8rem", color: "var(--accent)" }}>{book.genre}</span>
          </Link>
          <div
            style={{
              display: "flex",
              gap: "0.5rem",
              marginTop: "0.75rem",
              flexWrap: "wrap",
              borderTop: "1px solid var(--border)",
              paddingTop: "0.75rem",
            }}
            onClick={(e) => e.preventDefault()}
          >
            <Link href={`/books/${book.id}?tab=outline`} className="btn btn-ghost" style={{ fontSize: "0.8rem" }}>
              大纲
            </Link>
            <button
              type="button"
              className="btn btn-ghost"
              style={{ fontSize: "0.8rem" }}
              disabled={busy}
              onClick={() => setEditing(true)}
            >
              编辑
            </button>
            <BusyButton
              type="button"
              className="btn btn-ghost"
              style={{ fontSize: "0.8rem", color: "var(--danger)" }}
              disabled={busy}
              busy={activeBtn === "delete"}
              busyLabel="删除中…"
              onClick={deleteBook}
            >
              删除
            </BusyButton>
          </div>
        </>
      )}
    </li>
  );
}
