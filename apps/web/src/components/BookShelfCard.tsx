"use client";

import Link from "next/link";
import { useState } from "react";
import type { Book } from "@webnovel/shared";
import { api } from "@/lib/api";
import { GenrePicker } from "@/components/GenrePicker";
import { TitlePicker } from "@/components/TitlePicker";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { useConfirm } from "@/components/ConfirmProvider";
import { preloadBookWorkspace } from "@/lib/preloadBookWorkspace";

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
  const confirm = useConfirm();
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
    if (
      !(await confirm({
        title: "删除作品",
        message: `确定删除《${book.title}》？此操作不可恢复，将删除全书章节与大纲。`,
        confirmText: "删除作品",
        tone: "danger",
      }))
    ) return;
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
    <li className="book-shelf-card card">
      <ActionStatusBar status={action.status} onDismiss={action.clear} />
      {editing ? (
        <div className="form-stack">
          <textarea value={logline} onChange={(e) => setLogline(e.target.value)} placeholder="梗概" rows={2} />
          <GenrePicker genre={genre} onGenreChange={setGenre} logline={logline} title={title} disabled={busy} />
          <TitlePicker title={title} onTitleChange={setTitle} logline={logline} genre={genre} disabled={busy} />
          <div className="actions-row">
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
          <div className="book-card-main">
            <h3 className="book-card-title">{book.title}</h3>
            <p className="book-card-logline">{book.logline || "暂无梗概"}</p>
            <span className="book-card-genre">{book.genre}</span>
          </div>
          <div className="book-card-actions" onClick={(e) => e.preventDefault()}>
            <Link
              href={`/books/${book.id}`}
              className="btn btn-primary btn-sm"
              prefetch
              onMouseEnter={() => preloadBookWorkspace(book.id)}
              onFocus={() => preloadBookWorkspace(book.id)}
            >
              继续写
            </Link>
            <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => setEditing(true)}>
              编辑
            </button>
            <BusyButton
              type="button"
              className="btn btn-ghost btn-sm btn-danger-ghost book-card-delete-action"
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
