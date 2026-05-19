"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Book } from "@webnovel/shared";
import { api } from "@/lib/api";
import { BookShelfCard } from "@/components/BookShelfCard";
import { GenrePicker } from "@/components/GenrePicker";
import { TitlePicker } from "@/components/TitlePicker";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";

export default function DashboardPage() {
  const [books, setBooks] = useState<Book[]>([]);
  const [title, setTitle] = useState("");
  const [logline, setLogline] = useState("");
  const [genre, setGenre] = useState("玄幻");
  const [loading, setLoading] = useState(true);
  const createAction = useActionFeedback();

  const load = () => api.get<Book[]>("/books").then(setBooks).finally(() => setLoading(false));

  useEffect(() => {
    load();
  }, []);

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
    <div style={{ maxWidth: 800, margin: "0 auto", padding: "2rem 1.5rem" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "2rem", flexWrap: "wrap", gap: "0.5rem" }}>
        <h1>我的书籍</h1>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <Link href="/settings/ai" className="btn btn-primary">
            AI 接入
          </Link>
          <Link href="/" className="btn btn-ghost">
            首页
          </Link>
        </div>
      </header>

      <div className="card" style={{ marginBottom: "2rem" }}>
        <h2 style={{ fontSize: "1rem", marginBottom: "1rem" }}>新建书籍</h2>
        <ActionStatusBar status={createAction.status} onDismiss={createAction.clear} />
        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          <textarea placeholder="一句话梗概（先填梗概再生成书名/类型）" value={logline} onChange={(e) => setLogline(e.target.value)} rows={2} />
          <GenrePicker genre={genre} onGenreChange={setGenre} logline={logline} title={title} />
          <TitlePicker title={title} onTitleChange={setTitle} logline={logline} genre={genre} />
          <BusyButton
            className="btn btn-primary"
            onClick={createBook}
            style={{ alignSelf: "flex-start" }}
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
        <ul style={{ listStyle: "none", display: "grid", gap: "1rem" }}>
          {books.map((b) => (
            <BookShelfCard key={b.id} book={b} onChanged={load} />
          ))}
        </ul>
      )}
    </div>
  );
}
