"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import type { Chapter } from "@webnovel/shared";
import { api } from "@/lib/api";
import { useBookWorkspace } from "@/lib/useBookWorkspace";
import { useAuth } from "@/components/AuthProvider";
import { ActionStatusBar, useActionFeedback } from "@/components/ActionStatus";
import { WorkbenchShell } from "@/components/workbench/WorkbenchShell";
import { OutlinePlanPanel } from "@/components/OutlinePlanPanel";
import { OutlineCatalogEditor } from "@/components/OutlineCatalogEditor";
import { ExportMenu } from "@/components/shared/ExportMenu";
import { writingPagePath } from "@/lib/workbenchPanes";

export default function BookStructurePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const { book, chapters, outlinePlan, loading, refreshAll, setOutlinePlan } = useBookWorkspace(id, Boolean(user));
  const action = useActionFeedback();
  const [activeBtn, setActiveBtn] = useState<string | null>(null);
  const [outlineChapterCount, setOutlineChapterCount] = useState(30);
  const [outlineFeedback, setOutlineFeedback] = useState("");

  useEffect(() => {
    const target = book?.metadata?.target_chapter_count;
    if (typeof target === "number" && target >= 5 && target <= 300) setOutlineChapterCount(target);
  }, [book?.metadata?.target_chapter_count]);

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

  const generatedCount = chapters.filter((chapter: Chapter) => (chapter.content || "").trim()).length;
  const actionBusy = action.status?.phase === "loading";
  const nextChapter = chapters.find((chapter: Chapter) => !(chapter.content || "").trim()) || chapters[0] || null;
  const plannedCount = outlinePlan?.steps.reduce((sum, step) => sum + step.chapter_count, 0) ?? chapters.length;

  const exportBook = (format: "txt" | "md" | "docx") =>
    runBtn(`export-${format}`, `正在导出正文 ${format.toUpperCase()}...`, async () => {
      await api.download(`/books/${id}/export?format=${format}&only_generated=true`, `${book?.title || "book"}.${format}`);
      return `已下载 ${generatedCount} 章正文`;
    });

  const exportOutline = (format: "txt" | "md" | "docx") =>
    runBtn(`export-outline-${format}`, `正在导出大纲 ${format.toUpperCase()}...`, async () => {
      await api.download(`/books/${id}/export-outline?format=${format}`, `${book?.title || "book"}_outline.${format}`);
      return "已下载目录大纲";
    });

  if (loading || !book) {
    return (
      <WorkbenchShell bookId={id}>
        <p style={{ padding: "2rem", color: "var(--muted)" }}>加载结构...</p>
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
        activeBtn,
        actionBusy,
        onExport: exportBook,
        onExportOutline: exportOutline,
      }}
    >
      <div className="workbench-page">
        <header className="workbench-page-header">
          <p className="panel-kicker">结构</p>
          <h1>{book.title}</h1>
          <p>把结构当作创作导航：先确定阶段推进，再回到下一章写作，不在这里堆叠后台工具。</p>
        </header>
        <ActionStatusBar status={action.status} onDismiss={action.clear} />

        <section className="card creation-flow-card" aria-label="结构创作路径">
          <div>
            <p className="panel-kicker">下一步</p>
            <h2 className="panel-title">从阶段计划回到正文推进</h2>
            <p className="panel-subtitle">
              已写 {generatedCount} 章 · 已规划 {plannedCount} 章 · 下一章：
              {nextChapter ? `第 ${nextChapter.order_index} 章「${nextChapter.title || "未命名"}」` : "先生成章节目录"}
            </p>
          </div>
          <div className="creation-flow-card__steps">
            <span>1. 拆分阶段目标</span>
            <span>2. 生成本阶段章节卡</span>
            <span>3. 打开下一章写作</span>
          </div>
          <div className="creation-flow-card__actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={!nextChapter}
              onClick={() => nextChapter && router.push(writingPagePath(id, undefined, nextChapter.id))}
            >
              继续写下一章
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={actionBusy}
              onClick={() => setOutlineFeedback("请围绕下一章增强冲突、爽点和段末钩子，并保持已写章节连续。")}
            >
              填入创作指引
            </button>
          </div>
        </section>

        <section className="card outline-focus-card">
          <div className="outline-toolbar">
            <label className="inline-field">
              目标章节数
              <input
                type="number"
                min={5}
                max={300}
                value={outlineChapterCount}
                onChange={(e) => setOutlineChapterCount(Number(e.target.value))}
                disabled={actionBusy}
              />
            </label>
            <ExportMenu
              generatedCount={generatedCount}
              chapterCount={chapters.length}
              activeBtn={activeBtn}
              actionBusy={actionBusy}
              onExport={exportBook}
              onExportOutline={exportOutline}
            />
          </div>
          <label className="field-label">
            创作指引
            <textarea
              rows={4}
              value={outlineFeedback}
              onChange={(e) => setOutlineFeedback(e.target.value)}
              placeholder="例：中段加大权谋压力；第 20 章前必须回收师门伏笔。"
              disabled={actionBusy}
            />
          </label>
          <OutlinePlanPanel
            bookId={id}
            plan={outlinePlan}
            onPlanChange={(plan) => void setOutlinePlan(plan, { revalidate: false })}
            chapterCount={outlineChapterCount}
            userFeedback={outlineFeedback}
            chapterSlotCount={chapters.length}
            writtenChapterCount={generatedCount}
            disabled={actionBusy}
            activeBtn={activeBtn}
            runBtn={runBtn}
            onAfterAction={refreshAll}
          />
        </section>

        <OutlineCatalogEditor
          bookId={id}
          chapters={chapters}
          onRefresh={refreshAll}
          disabled={actionBusy}
          onOpenChapter={(chapter) => router.push(writingPagePath(id, undefined, chapter.id))}
        />
      </div>
    </WorkbenchShell>
  );
}
