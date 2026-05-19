"use client";

import Link from "next/link";
import { AppTopBar } from "@/components/AppTopBar";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Book, Chapter, Foreshadowing } from "@webnovel/shared";
import { api } from "@/lib/api";
import { ChapterEditor } from "@/components/ChapterEditor";
import { AiHub } from "@/components/AiHub";
import { NarrativeLogicPanel } from "@/components/NarrativeLogicPanel";
import { BookExportPanel } from "@/components/BookExportPanel";
import { ChapterNavigator } from "@/components/ChapterNavigator";
import { OutlineCatalogEditor } from "@/components/OutlineCatalogEditor";
import { OutlinePlanPanel, type OutlinePlan } from "@/components/OutlinePlanPanel";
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
  const [outlineFeedback, setOutlineFeedback] = useState("");
  const action = useActionFeedback();
  const [activeBtn, setActiveBtn] = useState<string | null>(null);
  const [chapterGenerating, setChapterGenerating] = useState(false);
  const [outlinePlan, setOutlinePlan] = useState<OutlinePlan | null>(null);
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
    const [b, chs, fs, plan] = await Promise.all([
      api.get<Book>(`/books/${id}`),
      api.get<Chapter[]>(`/books/${id}/chapters`),
      api.get<Foreshadowing[]>(`/books/${id}/foreshadowing`),
      api.get<OutlinePlan | null>(`/books/${id}/outline/plan`).catch(() => null),
    ]);
    setOutlinePlan(plan);
    setBook(b);
    setChapters(chs);
    setForeshadowings(fs);
    const target = b.metadata?.target_chapter_count;
    if (typeof target === "number" && target >= 5 && target <= 300) {
      setOutlineChapterCount(target);
    }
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

  const generatedCount = chapters.filter((c) => (c.content || "").trim()).length;

  const exportBook = (format: "txt" | "md" | "docx") =>
    runBtn(
      `export-${format}`,
      `正在导出正文 ${format.toUpperCase()}…`,
      async () => {
        await api.download(
          `/books/${id}/export?format=${format}&only_generated=true`,
          `${book?.title || "book"}.${format}`
        );
        return `已下载 ${generatedCount} 章正文（${format.toUpperCase()}）`;
      }
    );

  const exportOutline = (format: "txt" | "md" | "docx") =>
    runBtn(
      `export-outline-${format}`,
      `正在导出目录大纲 ${format.toUpperCase()}…`,
      async () => {
        await api.download(
          `/books/${id}/export-outline?format=${format}`,
          `${book?.title || "book"}_目录大纲.${format}`
        );
        return `已下载全书目录大纲（${chapters.length} 章，${format.toUpperCase()}）`;
      }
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
      <AppTopBar sticky backHref="/dashboard" backLabel="书架" title={book.title}>
        <nav style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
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
      </AppTopBar>

      <main style={{ flex: 1, padding: "1rem 1.5rem" }}>
        <ActionStatusBar status={action.status} onDismiss={action.clear} />
        {chapterGenerating && tab !== "write" && activeChapter && (
          <div
            className="action-status action-status--loading"
            style={{ marginBottom: "1rem" }}
            role="status"
          >
            <span className="spinner" aria-hidden />
            <span style={{ flex: 1 }}>
              正在生成「{activeChapter.title || `第${activeChapter.order_index}章`}」正文，可切换页面查看，生成不会中断
            </span>
            <button type="button" className="btn btn-primary" style={{ fontSize: "0.8rem" }} onClick={() => setTabAndUrl("write")}>
              回到写作
            </button>
          </div>
        )}
        {tab === "ai" && (
          <AiHub
            bookId={id}
            onNavigateWrite={() => setTabAndUrl("write")}
            onNavigateOutline={() => setTabAndUrl("outline")}
            onAfterAction={load}
          />
        )}

        {tab === "write" && !chapterGenerating && !activeChapter && (
          <div className="card">
            <p style={{ color: "var(--muted)" }}>暂无章节，请先到「大纲」设定章节数并拆分阶段，或重置后从「写作」逐章生成正文。</p>
          </div>
        )}

        {(tab === "write" || chapterGenerating) && activeChapter && (
          <div style={{ display: tab === "write" ? "block" : "none" }} aria-hidden={tab !== "write"}>
            <ChapterNavigator
              chapters={chapters}
              activeId={activeChapter.id}
              lockOtherChapters={chapterGenerating}
              onSelect={(ch) => setActiveChapter(ch)}
            />
            <ChapterEditor
              key={activeChapter.id}
              chapter={activeChapter}
              chapters={chapters}
              foreshadowings={foreshadowings}
              onGeneratingChange={setChapterGenerating}
              onUpdate={(ch) => {
                setActiveChapter(ch);
                setChapters((prev) => prev.map((c) => (c.id === ch.id ? ch : c)));
              }}
              onRelatedDataChanged={() => {
                void api
                  .get<Foreshadowing[]>(`/books/${id}/foreshadowing`)
                  .then(setForeshadowings)
                  .catch(() => {});
              }}
            />
          </div>
        )}

        {tab === "outline" && (
          <div>
            <NarrativeLogicPanel bookId={id} onStudied={() => void load()} />
            <section className="card" style={{ marginBottom: "1rem" }}>
              <h3 style={{ fontSize: "0.95rem", margin: "0 0 0.5rem", color: "var(--accent)" }}>阶段与章节</h3>
              <p style={{ margin: "0 0 1rem", fontSize: "0.85rem", color: "var(--muted)" }}>
                流程：学习同类佳作 → 生成世界观 → 拆分阶段 → 创建章节占位 → 到「写作」页逐章写正文（先正文后标题）。不在此一次性生成全书目录。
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
                  max={300}
                  step={1}
                  value={outlineChapterCount}
                  onChange={(e) => setOutlineChapterCount(Number(e.target.value))}
                  style={{ width: 88 }}
                  disabled={actionBusy}
                />
              </label>
            </div>
              <label style={{ display: "block", fontSize: "0.8rem", color: "var(--muted)", marginBottom: "0.35rem" }}>
                创作指引（可选）
              </label>
              <textarea
                rows={4}
                style={{ width: "100%", resize: "vertical", minHeight: 88, marginBottom: "0.75rem" }}
                placeholder="例：前段偏宅斗，中段加大权谋；或：加强第 10–15 章反派压迫感"
                value={outlineFeedback}
                onChange={(e) => setOutlineFeedback(e.target.value)}
                disabled={actionBusy}
              />
              <OutlinePlanPanel
                bookId={id}
                plan={outlinePlan}
                onPlanChange={setOutlinePlan}
                chapterCount={outlineChapterCount}
                userFeedback={outlineFeedback}
                chapterSlotCount={chapters.length}
                disabled={actionBusy}
                activeBtn={activeBtn}
                runBtn={runBtn}
                onAfterAction={load}
              />
            </section>


            <OutlineCatalogEditor
              bookId={id}
              chapters={chapters}
              onRefresh={load}
              disabled={actionBusy}
              onOpenChapter={(ch) => {
                setActiveChapter(ch);
                setTabAndUrl("write");
              }}
            />
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center", marginTop: "1rem" }}>
              <BookExportPanel
                generatedCount={generatedCount}
                chapterCount={chapters.length}
                activeBtn={activeBtn}
                actionBusy={actionBusy}
                onExport={exportBook}
                onExportOutline={exportOutline}
              />
              <BusyButton
                className="btn btn-ghost"
                style={{ color: "var(--danger)", marginLeft: "auto" }}
                busy={activeBtn === "outline-reset"}
                busyLabel="重置中…"
                disabled={actionBusy}
                onClick={resetOutline}
              >
                重置为空白第一章
              </BusyButton>
            </div>
          </div>
        )}

        {tab === "world" && (
          <div>
            <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginBottom: "0.75rem" }}>
              叙事逻辑观请在大纲页建立；生成世界观后可到「大纲」页拆分阶段、创建章节占位，再到「写作」页逐章创作。
            </p>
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
            <p style={{ fontSize: "0.8rem", color: "var(--muted)", margin: 0 }}>
              导出正文与目录请前往「大纲」页。
            </p>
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
