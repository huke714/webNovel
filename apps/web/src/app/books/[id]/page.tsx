"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Book, Chapter, Foreshadowing } from "@webnovel/shared";
import { api } from "@/lib/api";
import { ChapterEditor } from "@/components/ChapterEditor";
import { AiHub } from "@/components/AiHub";
import { NarrativeLogicPanel } from "@/components/NarrativeLogicPanel";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";

type Tab = "ai" | "write" | "outline" | "world" | "foreshadowing" | "settings";

const TAB_KEYS: Tab[] = ["ai", "write", "outline", "world", "foreshadowing", "settings"];

export default function BookWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [book, setBook] = useState<Book | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [foreshadowings, setForeshadowings] = useState<Foreshadowing[]>([]);
  const [activeChapter, setActiveChapter] = useState<Chapter | null>(null);
  const [tab, setTab] = useState<Tab>("write");
  const [outlineChapterCount, setOutlineChapterCount] = useState(30);
  const action = useActionFeedback();
  const [activeBtn, setActiveBtn] = useState<string | null>(null);
  const [chapterGenerating, setChapterGenerating] = useState(false);
  const actionBusy = action.status?.phase === "loading";

  const runBtn = async (
    key: string,
    loadingMessage: string,
    fn: () => Promise<string | void>,
    successMessage?: string
  ) => {
    setActiveBtn(key);
    try {
      return await action.run(loadingMessage, fn, successMessage);
    } finally {
      setActiveBtn(null);
    }
  };

  const load = async () => {
    const [b, chs, fs] = await Promise.all([
      api.get<Book>(`/books/${id}`),
      api.get<Chapter[]>(`/books/${id}/chapters`),
      api.get<Foreshadowing[]>(`/books/${id}/foreshadowing`),
    ]);
    setBook(b);
    setChapters(chs);
    setForeshadowings(fs);
    if (!activeChapter && chs.length) setActiveChapter(chs[0]);
  };

  useEffect(() => {
    load();
  }, [id]);

  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t && TAB_KEYS.includes(t as Tab)) {
      setTab(t as Tab);
    } else {
      setTab("write");
    }
  }, [id]);

  const setTabAndUrl = (t: Tab) => {
    setTab(t);
    router.replace(`/books/${id}?tab=${t}`, { scroll: false });
  };

  const generateWorld = () =>
    runBtn(
      "world",
      "正在学习参考作品并建立逻辑观，随后生成世界观…",
      async () => {
        await api.post(`/books/${id}/world/generate`);
        await load();
      },
      "世界观已生成，可在「世界观」页查看"
    );

  const generateOutline = async (regenerate = false) => {
    const count = outlineChapterCount;
    if (!Number.isFinite(count) || count < 5 || count > 200) {
      action.setStatus({ phase: "error", message: "章节数须在 5–200 之间" });
      return;
    }
    const msg = regenerate
      ? `将清空现有章节与正文，并重新 AI 生成约 ${count} 章大纲。确定继续？`
      : `将替换现有大纲结构，并 AI 生成约 ${count} 章。确定继续？`;
    if (!confirm(msg)) return;
    const body = { replace: true, chapter_count: count };
    await runBtn(
      regenerate ? "outline-regen" : "outline-gen",
      regenerate
        ? `正在学习参考作品并生成 ${count} 章大纲…`
        : `正在学习参考作品并 AI 生成 ${count} 章大纲…`,
      async () => {
        const res = regenerate
          ? await api.post<{ chapter_count: number; target_chapter_count?: number }>(
              `/books/${id}/outline/regenerate`,
              body
            )
          : await api.post<{ chapter_count: number; target_chapter_count?: number }>(
              `/books/${id}/outline/generate`,
              body
            );
        await load();
        return `大纲已生成，共 ${res.chapter_count} 章${
          res.target_chapter_count ? `（目标 ${res.target_chapter_count} 章）` : ""
        }`;
      }
    );
  };

  const resetOutline = async () => {
    if (!confirm("将删除全书分卷与章节（含已写正文），并恢复为空白第一章。确定继续？")) return;
    await runBtn(
      "outline-reset",
      "正在重置大纲结构…",
      async () => {
        await api.post(`/books/${id}/outline/reset`);
        await load();
      },
      "大纲已重置为空白第一章"
    );
  };

  const deleteBook = async () => {
    if (!book || !confirm(`确定删除《${book.title}》？不可恢复。`)) return;
    const ok = await runBtn(
      "delete",
      "正在删除书籍…",
      async () => {
        await api.delete(`/books/${id}`);
      },
      "书籍已删除"
    );
    if (ok) router.push("/dashboard");
  };

  const bootstrapStyle = async () => {
    const sample = prompt("粘贴一段你喜欢的网文片段：");
    if (!sample) return;
    await runBtn(
      "style",
      "正在从片段提取个人文风…",
      async () => {
        await api.post(`/books/${id}/style/bootstrap`, { fragments: [sample] });
      },
      "风格卡已提取并保存"
    );
  };

  const exportBook = (format: string) =>
    runBtn(
      `export-${format}`,
      `正在提交 ${format.toUpperCase()} 导出任务…`,
      async () => {
        await api.post("/export", { book_id: id, format });
      },
      "导出任务已加入队列，完成后可在后台查看"
    );

  const syncCharacters = async () => {
    if (!confirm("将根据梗概与已写正文同步人物表，统一主角名与人物关系。确定继续？")) {
      return;
    }
    const replace = confirm("是否清空现有人物后重建？\n确定 = 清空并重建（名称混乱时推荐）\n取消 = 仅补充缺失人物");
    await runBtn(
      "sync",
      "正在同步人物表（调用 AI），请稍候…",
      async () => {
        const chars = await api.post<{ name: string }[]>(
          `/books/${id}/characters/bootstrap?replace=${replace}`
        );
        return `人物表已更新，共 ${chars.length} 人。请确认主角姓名后再写作。`;
      }
    );
  };

  if (!book) return <p style={{ padding: "2rem", color: "var(--muted)" }}>加载中…</p>;

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <header
        style={{
          borderBottom: "1px solid var(--border)",
          padding: "0.75rem 1.5rem",
          display: "flex",
          alignItems: "center",
          gap: "1rem",
        }}
      >
        <Link href="/dashboard" style={{ color: "var(--muted)" }}>← 书架</Link>
        <h1 style={{ fontSize: "1.1rem", flex: 1 }}>{book.title}</h1>
        <nav style={{ display: "flex", gap: "0.5rem" }}>
          {(["write", "outline", "world", "foreshadowing", "ai", "settings"] as Tab[]).map((t) => (
            <button
              key={t}
              className={`btn ${tab === t ? "btn-primary" : "btn-ghost"}`}
              onClick={() => setTabAndUrl(t)}
            >
              {
                {
                  ai: "AI 助手",
                  write: "写作",
                  outline: "大纲",
                  world: "世界观",
                  foreshadowing: "伏笔",
                  settings: "设置",
                }[t]
              }
            </button>
          ))}
        </nav>
      </header>

      <main style={{ flex: 1, padding: "1rem 1.5rem" }}>
        <ActionStatusBar status={action.status} onDismiss={action.clear} />
        {tab === "ai" && (
          <AiHub
            bookId={id}
            onNavigateWrite={() => setTabAndUrl("write")}
            onAfterAction={load}
          />
        )}

        {tab === "write" && !activeChapter && (
          <div className="card">
            <p style={{ color: "var(--muted)" }}>暂无章节，请先到「大纲」生成或重置章节结构。</p>
          </div>
        )}

        {tab === "write" && activeChapter && (
          <div>
            <div style={{ marginBottom: "0.75rem", display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {chapters.map((ch) => (
                <button
                  key={ch.id}
                  className={`btn ${ch.id === activeChapter.id ? "btn-primary" : "btn-ghost"}`}
                  disabled={chapterGenerating && ch.id !== activeChapter.id}
                  title={chapterGenerating && ch.id !== activeChapter.id ? "生成进行中，请稍后再切换章节" : undefined}
                  onClick={() => {
                    if (chapterGenerating && ch.id !== activeChapter.id) return;
                    setActiveChapter(ch);
                  }}
                >
                  {ch.title || `第${ch.order_index}章`}
                </button>
              ))}
            </div>
            <ChapterEditor
              key={activeChapter.id}
              chapter={activeChapter}
              foreshadowings={foreshadowings}
              onGeneratingChange={setChapterGenerating}
              onUpdate={(ch) => {
                setActiveChapter(ch);
                setChapters((prev) => prev.map((c) => (c.id === ch.id ? ch : c)));
              }}
            />
          </div>
        )}

        {tab === "outline" && (
          <div>
            <NarrativeLogicPanel bookId={id} onStudied={() => void load()} />
            <div className="card">
            <p style={{ marginBottom: "1rem", color: "var(--muted)" }}>
              从梗概 AI 展开分卷分章大纲（将先建立叙事逻辑观）。可指定章节总数。重新生成会先清空现有章节与正文。
            </p>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "0.75rem",
                flexWrap: "wrap",
                marginBottom: "1rem",
              }}
            >
              <label style={{ fontSize: "0.9rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                目标章节数
                <input
                  type="number"
                  min={5}
                  max={200}
                  step={1}
                  value={outlineChapterCount}
                  onChange={(e) => setOutlineChapterCount(Number(e.target.value))}
                  style={{ width: 88 }}
                  disabled={actionBusy}
                />
              </label>
              <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>建议 15–60，范围 5–200</span>
            </div>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1.5rem" }}>
              <BusyButton
                className="btn btn-primary"
                busy={activeBtn === "outline-gen"}
                busyLabel="生成中…"
                disabled={actionBusy}
                onClick={() => generateOutline(false)}
              >
                AI 生成大纲
              </BusyButton>
              <BusyButton
                className="btn btn-ghost"
                busy={activeBtn === "outline-regen"}
                busyLabel="生成中…"
                disabled={actionBusy}
                onClick={() => generateOutline(true)}
              >
                重新生成大纲
              </BusyButton>
              <BusyButton
                className="btn btn-ghost"
                busy={activeBtn === "outline-reset"}
                busyLabel="重置中…"
                disabled={actionBusy}
                onClick={resetOutline}
              >
                重置大纲
              </BusyButton>
            </div>
            <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginBottom: "0.75rem" }}>
              共 {chapters.length} 章
            </p>
            <ul style={{ listStyle: "none" }}>
              {chapters.map((ch) => (
                <li key={ch.id} style={{ padding: "0.5rem 0", borderBottom: "1px solid var(--border)" }}>
                  <strong>{ch.title || `第${ch.order_index}章`}</strong>
                  <span style={{ color: "var(--muted)", marginLeft: "0.5rem" }}>
                    {(ch.outline_snapshot as { shuangdian_type?: string })?.shuangdian_type}
                  </span>
                  {ch.content ? (
                    <span style={{ fontSize: "0.75rem", color: "var(--success)", marginLeft: "0.5rem" }}>
                      已有正文
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
            </div>
          </div>
        )}

        {tab === "world" && (
          <div>
            <NarrativeLogicPanel bookId={id} onStudied={() => void load()} />
            <div className="card">
            <BusyButton
              className="btn btn-primary"
              busy={activeBtn === "world"}
              busyLabel="生成中…"
              disabled={actionBusy}
              onClick={generateWorld}
            >
              AI 生成世界观
            </BusyButton>
            <WorldPanel bookId={id} />
            </div>
          </div>
        )}

        {tab === "foreshadowing" && (
          <div className="card">
            <h3>伏笔追踪</h3>
            <ul style={{ listStyle: "none", marginTop: "1rem" }}>
              {foreshadowings.map((f) => (
                <li key={f.id} style={{ padding: "0.5rem 0", borderBottom: "1px solid var(--border)" }}>
                  <span style={{ color: f.status === "open" ? "var(--warn)" : "var(--success)" }}>
                    [{f.status}]
                  </span>{" "}
                  {f.description}
                  <span style={{ color: "var(--muted)", fontSize: "0.8rem", marginLeft: "0.5rem" }}>
                    {f.importance}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {tab === "settings" && (
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: "0.75rem", maxWidth: 480 }}>
            <p style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
              若出现主角名混乱、关系错乱、场景重复，请先「同步人物表」，再对已有章节执行「保存并校验」或「一键修订」。
            </p>
            <BusyButton
              className="btn btn-primary"
              busy={activeBtn === "sync"}
              busyLabel="同步中…"
              disabled={actionBusy}
              onClick={syncCharacters}
            >
              同步人物表（锁定主角名与关系）
            </BusyButton>
            <BusyButton className="btn btn-ghost" busy={activeBtn === "style"} busyLabel="处理中…" disabled={actionBusy} onClick={bootstrapStyle}>
              提取个人文风
            </BusyButton>
            <BusyButton className="btn btn-ghost" busy={activeBtn === "export-txt"} busyLabel="提交中…" disabled={actionBusy} onClick={() => exportBook("txt")}>
              导出 TXT
            </BusyButton>
            <BusyButton className="btn btn-ghost" busy={activeBtn === "export-md"} busyLabel="提交中…" disabled={actionBusy} onClick={() => exportBook("md")}>
              导出 Markdown
            </BusyButton>
            <BusyButton className="btn btn-ghost" busy={activeBtn === "export-docx"} busyLabel="提交中…" disabled={actionBusy} onClick={() => exportBook("docx")}>
              导出 Word
            </BusyButton>
            <Link href="/admin/training" className="btn btn-ghost">训练师后台</Link>
            <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "0.5rem 0" }} />
            <BusyButton
              className="btn btn-ghost"
              style={{ color: "var(--danger)" }}
              busy={activeBtn === "delete"}
              busyLabel="删除中…"
              disabled={actionBusy}
              onClick={deleteBook}
            >
              从书架删除本书
            </BusyButton>
          </div>
        )}
      </main>
    </div>
  );
}

function WorldPanel({ bookId }: { bookId: string }) {
  const [world, setWorld] = useState<Record<string, unknown> | null>(null);
  useEffect(() => {
    api.get<Record<string, unknown> | null>(`/books/${bookId}/world`).then(setWorld);
  }, [bookId]);
  if (!world) return <p style={{ marginTop: "1rem", color: "var(--muted)" }}>尚未设定世界观</p>;
  return (
    <pre style={{ marginTop: "1rem", fontSize: "0.85rem", whiteSpace: "pre-wrap" }}>
      {JSON.stringify(world, null, 2)}
    </pre>
  );
}
