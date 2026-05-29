"use client";

import { useEffect, useState } from "react";
import type { Book } from "@webnovel/shared";
import { api } from "@/lib/api";
import { BookShelfCard } from "@/components/BookShelfCard";
import { GenrePicker } from "@/components/GenrePicker";
import { TitlePicker } from "@/components/TitlePicker";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { WorkbenchShell } from "@/components/workbench/WorkbenchShell";
import { useAuth } from "@/components/AuthProvider";

export default function BookshelfPage() {
  const { user } = useAuth();
  const [books, setBooks] = useState<Book[]>([]);
  const [title, setTitle] = useState("");
  const [logline, setLogline] = useState("");
  const [genre, setGenre] = useState("玄幻");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const createAction = useActionFeedback();

  const load = () => {
    setLoading(true);
    return api.get<Book[]>("/books").then(setBooks).finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) void load();
  }, [user]);

  const createBook = async () => {
    if (!title.trim()) {
      createAction.setStatus({ phase: "error", message: "请填写书名" });
      return;
    }
    setCreating(true);
    await createAction.run(
      "正在创建书籍...",
      async () => {
        const created = await api.post<Book>("/books", {
          title: title.trim(),
          genre,
          target_words: 1_000_000,
          logline: logline.trim(),
        });
        setTitle("");
        setLogline("");
        setGenre("玄幻");
        setCreateOpen(false);
        await load();
        if (created?.id) {
          window.location.href = `/books/${created.id}?onboarding=1`;
        }
      },
      "书籍创建成功，打开作品即可进入写作台"
    );
    setCreating(false);
  };

  return (
    <WorkbenchShell>
      <div className="bookshelf-page">
        <header className="workbench-page-header bookshelf-header">
          <div>
            <p className="panel-kicker">AI小说创作工作台</p>
            <h1>书架</h1>
            <p>从这里直接进入当前章节，把大纲、世界观和 AI 协同留在写作旁边。</p>
          </div>
          <button type="button" className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            新建作品
          </button>
        </header>

        <section className="bookshelf-library" aria-labelledby="library-title">
          <div className="dashboard-section-head">
            <div>
              <p className="panel-kicker">继续创作</p>
              <h2 id="library-title" className="panel-title">我的作品</h2>
            </div>
            <span className="dashboard-section-count">{loading ? "加载中" : `${books.length} 本`}</span>
          </div>

          {loading ? (
            <div className="dashboard-state-card" aria-live="polite">
              <span className="spinner" aria-hidden />
              <p>正在加载书架...</p>
            </div>
          ) : books.length === 0 ? (
            <div className="dashboard-state-card dashboard-empty">
              <p className="dashboard-empty-title">还没有作品</p>
              <p>创建第一本书后，系统会直接带你进入写作台。</p>
            </div>
          ) : (
            <ul className="books-grid">
              {books.map((book) => (
                <BookShelfCard key={book.id} book={book} onChanged={load} />
              ))}
            </ul>
          )}
        </section>
      </div>

      {createOpen ? (
        <div className="command-palette-overlay" role="presentation" onMouseDown={() => !creating && setCreateOpen(false)}>
          <div
            className="command-palette bookshelf-create-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-book-title"
            onMouseDown={(e) => e.stopPropagation()}
          >
            <header className="shortcuts-help__header">
              <div>
                <p className="panel-kicker">新作品</p>
                <h2 id="create-book-title" className="panel-title">创建一本书</h2>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" disabled={creating} onClick={() => setCreateOpen(false)}>
                关闭
              </button>
            </header>
            <ActionStatusBar status={createAction.status} onDismiss={createAction.clear} />
            <div className="bookshelf-create-grid bookshelf-create-grid--modal">
              <label className="field-block">
                <span>故事梗概</span>
                <textarea
                  placeholder="一句话写下这本书最想讲的爽点、冲突或主角命运"
                  value={logline}
                  onChange={(e) => setLogline(e.target.value)}
                  rows={3}
                />
              </label>
              <GenrePicker genre={genre} onGenreChange={setGenre} logline={logline} title={title} disabled={creating} />
              <TitlePicker title={title} onTitleChange={setTitle} logline={logline} genre={genre} disabled={creating} />
              <BusyButton className="btn btn-primary" onClick={createBook} busy={creating} busyLabel="创建中..." disabled={creating}>
                创建并加入书架
              </BusyButton>
            </div>
          </div>
        </div>
      ) : null}
    </WorkbenchShell>
  );
}
