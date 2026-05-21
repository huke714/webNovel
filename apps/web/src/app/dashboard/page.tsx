"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Book } from "@webnovel/shared";
import { api } from "@/lib/api";
import { BookShelfCard } from "@/components/BookShelfCard";
import { GenrePicker } from "@/components/GenrePicker";
import { TitlePicker } from "@/components/TitlePicker";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { AppTopBar } from "@/components/AppTopBar";
import { RequireAuth } from "@/components/RequireAuth";
import { useAuth } from "@/components/AuthProvider";

export default function DashboardPage() {
  const { user } = useAuth();
  const [books, setBooks] = useState<Book[]>([]);
  const [title, setTitle] = useState("");
  const [logline, setLogline] = useState("");
  const [genre, setGenre] = useState("玄幻");
  const [loading, setLoading] = useState(true);
  const createAction = useActionFeedback();

  const load = () => api.get<Book[]>("/books").then(setBooks).finally(() => setLoading(false));

  useEffect(() => {
    if (user) {
      load();
    }
  }, [user]);

  const createBook = () => {
    if (!title.trim()) {
      createAction.setStatus({ phase: "error", message: "请填写书名" });
      return;
    }
    createAction.run(
      "正在创建书籍…",
      async () => {
        await api.post("/books", { title, genre, target_words: 1000000, logline });
        setTitle("");
        setLogline("");
        setGenre("玄幻");
        load();
      },
      "书籍创建成功"
    );
  };

  return (
    <RequireAuth>
      <div className="app-page">
      <AppTopBar
        title="我的书籍"
        actions={
          <>
            <Link href="/settings/ai" className="btn btn-primary">
              AI 接入
            </Link>
            <Link href="/" className="btn btn-ghost">
              首页
            </Link>
          </>
        }
      />

      <div className="card dashboard-create-card">
        <h2 className="panel-title">新建书籍</h2>
        <p className="panel-subtitle">从一句话梗概开始，系统会为新书生成规则配置、阶段大纲和章节卡。</p>
        <ActionStatusBar status={createAction.status} onDismiss={createAction.clear} />
        <div className="form-stack">
          <textarea placeholder="一句话梗概（先填梗概再生成书名/类型）" value={logline} onChange={(e) => setLogline(e.target.value)} rows={2} />
          <GenrePicker genre={genre} onGenreChange={setGenre} logline={logline} title={title} />
          <TitlePicker title={title} onTitleChange={setTitle} logline={logline} genre={genre} />
          <BusyButton
            className="btn btn-primary"
            onClick={createBook}
            busy={createAction.status?.phase === "loading"}
            busyLabel="创建中…"
            disabled={createAction.status?.phase === "loading"}
          >
            创建
          </BusyButton>
        </div>
      </div>

      {loading ? (
        <p style={{ color: "var(--muted)" }}>加载中…</p>
      ) : books.length === 0 ? (
        <p style={{ color: "var(--muted)" }}>暂无书籍，创建第一本开始写作。</p>
      ) : (
        <ul className="books-grid">
          {books.map((b) => (
            <BookShelfCard key={b.id} book={b} onChanged={load} />
          ))}
        </ul>
      )}
      </div>
    </RequireAuth>
  );
}
