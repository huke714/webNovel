"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { useBookWorkspace } from "@/lib/useBookWorkspace";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { CharacterGraphPanel } from "@/components/CharacterGraphPanel";
import { WorkbenchShell } from "@/components/workbench/WorkbenchShell";
import { readStoredWritingChapter } from "@/lib/writingSession";
import { chapterHasContent } from "@/lib/chapterContent";
import { useBookChapterImport } from "@/lib/useBookChapterImport";
import { writingPagePath } from "@/lib/workbenchPanes";

type BibleTab = "world" | "characters" | "style";

type WorldSetting = {
  era_background?: string;
  power_system?: Record<string, unknown>;
  factions?: unknown[];
  key_rules?: unknown[];
};

function BiblePageInner() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user } = useAuth();
  const { book, chapters, loading, refreshAll } = useBookWorkspace(id, Boolean(user));
  const action = useActionFeedback();
  const [tab, setTab] = useState<BibleTab>("world");
  const [activeBtn, setActiveBtn] = useState<string | null>(null);
  const [world, setWorld] = useState<WorldSetting | null>(null);
  const [eraBackground, setEraBackground] = useState("");
  const [dirty, setDirty] = useState(false);
  const [styleSample, setStyleSample] = useState("");

  useEffect(() => {
    const t = searchParams.get("tab");
    if (t === "characters" || t === "world" || t === "style") setTab(t);
  }, [searchParams]);

  const loadWorld = useCallback(async () => {
    const data = await api.get<WorldSetting | null>(`/books/${id}/world`).catch(() => null);
    setWorld(data);
    setEraBackground(data?.era_background || "");
    setDirty(false);
  }, [id]);

  useEffect(() => {
    if (user) void loadWorld();
  }, [loadWorld, user]);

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

  const sessionChapterId = readStoredWritingChapter(id);
  const activeChapter = useMemo(() => {
    if (sessionChapterId) {
      const found = chapters.find((c) => c.id === sessionChapterId);
      if (found) return found;
    }
    return chapters.find((c) => chapterHasContent(c)) || chapters[0] || null;
  }, [chapters, sessionChapterId]);

  const generatedCount = chapters.filter((chapter) => chapterHasContent(chapter)).length;
  const actionBusy = action.status?.phase === "loading";
  const worldReady = Boolean(
    eraBackground.trim() ||
      Object.keys(world?.power_system || {}).length ||
      (world?.factions?.length || 0) ||
      (world?.key_rules?.length || 0)
  );

  const bootstrapStyle = async () => {
    if (!styleSample.trim()) {
      action.setStatus({ phase: "error", message: "请先粘贴样例片段" });
      return;
    }
    await action.run(
      "正在提取文风...",
      async () => {
        await api.post(`/books/${id}/style/bootstrap`, { fragments: [styleSample.trim()] });
      },
      "文风设定已保存"
    );
  };

  const bootstrapCharacters = async () => {
    await runBtn("bootstrap-chars", "正在生成人物名册...", async () => {
      await api.post(`/books/${id}/characters/bootstrap`);
    }, "人物名册已更新");
  };

  const exportChapterQuery = (format: "txt" | "md" | "docx", chapterIds?: string[]) => {
    const params = new URLSearchParams({ format, only_generated: "true" });
    chapterIds?.forEach((chapterId) => params.append("chapter_ids", chapterId));
    return `/books/${id}/export?${params.toString()}`;
  };

  const exportBook = (format: "txt" | "md" | "docx", chapterIds?: string[]) =>
    runBtn(`export-${format}`, `正在导出正文 ${format.toUpperCase()}...`, async () => {
      await api.download(exportChapterQuery(format, chapterIds), `${book?.title || "book"}.${format}`);
      return `已下载 ${chapterIds?.length || generatedCount} 章正文`;
    });

  const exportOutline = (format: "txt" | "md" | "docx") =>
    runBtn(`export-outline-${format}`, `正在导出大纲 ${format.toUpperCase()}...`, async () => {
      await api.download(`/books/${id}/export-outline?format=${format}`, `${book?.title || "book"}_outline.${format}`);
      return "已下载目录大纲";
    });

  const { importBtn, importChapters } = useBookChapterImport({
    bookId: id,
    onImported: refreshAll,
    run: runBtn,
  });

  const transferActiveBtn = activeBtn || importBtn;

  if (loading || !book) {
    return (
      <WorkbenchShell bookId={id}>
        <p style={{ padding: "2rem", color: "var(--muted)" }}>加载设定...</p>
      </WorkbenchShell>
    );
  }

  return (
    <WorkbenchShell
      bookId={id}
      bookTitle={book.title}
      exportProps={{
        generatedCount,
        chapterCount: chapters.length,
        chapters,
        activeBtn: transferActiveBtn,
        actionBusy,
        onExport: exportBook,
        onExportOutline: exportOutline,
      }}
      importProps={{
        chapterCount: chapters.length,
        activeBtn: transferActiveBtn,
        actionBusy,
        onImport: importChapters,
      }}
    >
      <div className="workbench-page bible-page">
        <header className="workbench-page-header">
          <p className="panel-kicker">设定</p>
          <h1>{book.title}</h1>
          <p>只保留会影响下一章生成的设定：故事规则、人物状态和文风样本都会进入写作台上下文。</p>
        </header>
        <ActionStatusBar status={action.status} onDismiss={action.clear} />

        <section className="card creation-flow-card" aria-label="设定创作路径">
          <div>
            <p className="panel-kicker">上下文准备</p>
            <h2 className="panel-title">让 AI 先知道这本书如何运转</h2>
            <p className="panel-subtitle">
              世界观{worldReady ? "已就绪" : "待整理"} · 人物参照
              {activeChapter ? `第 ${activeChapter.order_index} 章` : "待选择"} · 文风样本
              {styleSample.trim() ? "待提取" : "可选"}
            </p>
          </div>
          <div className="creation-flow-card__steps">
            <span>1. 整理故事规则</span>
            <span>2. 同步人物关系</span>
            <span>3. 回到写作台生成正文</span>
          </div>
          <div className="creation-flow-card__actions">
            <button type="button" className="btn btn-primary" onClick={() => router.push(writingPagePath(id))}>
              回到写作台
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setTab(worldReady ? "characters" : "world")}>
              {worldReady ? "检查人物关系" : "整理世界观"}
            </button>
          </div>
        </section>

        <div className="bible-tabs" role="tablist">
          {(["world", "characters", "style"] as BibleTab[]).map((t) => (
            <button
              key={t}
              type="button"
              role="tab"
              aria-selected={tab === t}
              className={`bible-tabs__btn${tab === t ? " bible-tabs__btn--active" : ""}`}
              onClick={() => setTab(t)}
            >
              {t === "world" ? "世界观" : t === "characters" ? "人物" : "文风"}
            </button>
          ))}
        </div>

        {tab === "world" ? (
          <section className="card library-world-card">
            <div className="library-section-head">
              <div>
                <h2 className="panel-title">故事规则</h2>
                <p className="panel-subtitle">沉淀会影响剧情判断的规则，写作台会用它约束下一章生成。</p>
              </div>
              <div className="copilot-actions">
                <BusyButton
                  className="btn btn-primary"
                  busy={activeBtn === "world"}
                  busyLabel="生成中..."
                  disabled={actionBusy}
                  onClick={() =>
                    runBtn("world", "正在生成世界观...", async () => {
                      await api.post(`/books/${id}/world/generate`);
                      await loadWorld();
                    })
                  }
                >
                  生成下一章可用的世界观
                </BusyButton>
                <BusyButton
                  className="btn btn-ghost"
                  busy={activeBtn === "save"}
                  busyLabel="保存中..."
                  disabled={actionBusy || !dirty}
                  onClick={() =>
                    runBtn("save", "正在保存...", async () => {
                      const updated = await api.patch<WorldSetting>(`/books/${id}/world`, {
                        era_background: eraBackground.trim(),
                      });
                      setWorld(updated);
                      setDirty(false);
                    })
                  }
                >
                  保存编辑
                </BusyButton>
              </div>
            </div>
            <label className="field-block">
              <span>时代背景</span>
              <textarea
                rows={6}
                value={eraBackground}
                onChange={(e) => {
                  setEraBackground(e.target.value);
                  setDirty(true);
                }}
                disabled={actionBusy}
              />
            </label>
            {world ? (
              <div className="world-summary">
                <dl>
                  <div>
                    <dt>力量体系</dt>
                    <dd>{Object.keys(world.power_system || {}).length} 项</dd>
                  </div>
                  <div>
                    <dt>势力</dt>
                    <dd>{world.factions?.length || 0} 个</dd>
                  </div>
                  <div>
                    <dt>关键规则</dt>
                    <dd>{world.key_rules?.length || 0} 条</dd>
                  </div>
                </dl>
              </div>
            ) : null}
          </section>
        ) : null}

        {tab === "characters" ? (
          <section className="card">
            <div className="library-section-head">
              <div>
                <h2 className="panel-title">人物关系</h2>
                <p className="panel-subtitle">
                  当前参照章节：{activeChapter ? `第 ${activeChapter.order_index} 章` : "无"}
                </p>
              </div>
              <BusyButton className="btn btn-ghost" disabled={actionBusy} onClick={bootstrapCharacters}>
                同步人物名册
              </BusyButton>
            </div>
            <CharacterGraphPanel
              bookId={id}
              chapters={chapters}
              activeChapter={activeChapter}
              disabled={actionBusy}
              activeBtn={activeBtn}
              runBtn={runBtn}
            />
          </section>
        ) : null}

        {tab === "style" ? (
          <section className="card settings-section">
            <h2 className="panel-title">文风设定</h2>
            <p className="panel-subtitle">粘贴喜欢的网文片段，提取个人文风并注入 AI 续写。</p>
            <textarea
              rows={6}
              value={styleSample}
              onChange={(e) => setStyleSample(e.target.value)}
              placeholder="粘贴一段你喜欢的网文片段…"
              disabled={actionBusy}
            />
            <BusyButton className="btn btn-primary" disabled={actionBusy} onClick={bootstrapStyle}>
              提取个人文风
            </BusyButton>
          </section>
        ) : null}
      </div>
    </WorkbenchShell>
  );
}

export default function BiblePage() {
  return (
    <Suspense fallback={<p style={{ padding: "2rem", color: "var(--muted)" }}>加载设定...</p>}>
      <BiblePageInner />
    </Suspense>
  );
}
