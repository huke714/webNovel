"use client";

import dynamic from "next/dynamic";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import type { Chapter } from "@webnovel/shared";
import { api, patchChapter } from "@/lib/api";
import { chapterHasContent, chapterNeedsContentHydration } from "@/lib/chapterContent";
import { useBookWorkspace } from "@/lib/useBookWorkspace";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { ChapterNavigator, chapterLabel } from "@/components/ChapterNavigator";
import { ChapterOutlineRefPanel } from "@/components/ChapterOutlineRefPanel";
import { SlidePane } from "@/components/panels/SlidePane";
import { WorkbenchShell, type WorkbenchExportProps } from "@/components/workbench/WorkbenchShell";
import { HeroSplash } from "@/components/HeroSplash";
import { WritingCanvas } from "@/components/writing/WritingCanvas";
import type { PolishLevel } from "@/components/writing/FloatingToolbar";
import { IconRail, type IconRailPane } from "@/components/writing/IconRail";
import { CopilotBar } from "@/components/writing/CopilotBar";
import { useAuth } from "@/components/AuthProvider";
import { useCopilotStream, defaultCopilotInstruction } from "@/lib/useCopilotStream";
import { useChapterHealth } from "@/lib/useChapterHealth";
import { paneFromSearchParam, chapterIdFromSearchParam } from "@/lib/workbenchPanes";
import { useBookChapterImport } from "@/lib/useBookChapterImport";
import { storeWritingChapter } from "@/lib/writingSession";

const BookOnboarding = dynamic(
  () => import("@/components/onboarding/BookOnboarding").then((mod) => ({ default: mod.BookOnboarding })),
  { ssr: false }
);
const ChapterHealthPane = dynamic(
  () => import("@/components/panels/ChapterHealthPane").then((mod) => ({ default: mod.ChapterHealthPane })),
  { ssr: false }
);
const ForeshadowPane = dynamic(
  () => import("@/components/panels/ForeshadowPane").then((mod) => ({ default: mod.ForeshadowPane })),
  { ssr: false }
);
const NarrativePane = dynamic(
  () => import("@/components/panels/NarrativePane").then((mod) => ({ default: mod.NarrativePane })),
  { ssr: false }
);

type Pane = IconRailPane | null;

type OutlineSnapshot = {
  core_events?: string[];
  shuangdian_type?: string;
  emotion_curve?: string[];
  conflict?: string;
  gain?: string;
  hook?: string;
};

function visibleCharCount(text: string) {
  return Array.from(text || "").filter((char) => /\S/.test(char)).length;
}

function polishInstruction(level: PolishLevel) {
  if (level === "light") return "轻度润色当前正文：修正语病与重复，不改变情节。";
  if (level === "deep") return "深度润色当前正文：重写表达并强化情绪张力，保持剧情事实不变。";
  return "中度润色当前正文：优化节奏与描写密度，保持剧情事实不变。";
}

function generationPhaseLabel(phase: "idle" | "streaming" | "postCheck", hasDraft: boolean) {
  if (phase === "streaming") return "AI 正在生成";
  if (phase === "postCheck") return "等待校验";
  return hasDraft ? "可继续写" : "准备生成";
}

export default function WritingWorkbenchPage() {
  return (
    <Suspense fallback={<HeroSplash mode="loading" loadingHint="正在载入写作台…" />}>
      <WritingWorkbenchPageInner />
    </Suspense>
  );
}

function WritingWorkbenchPageInner() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user } = useAuth();
  const { book, chapters, foreshadowings, loading, refreshAll, setChapters, setForeshadowings } = useBookWorkspace(id, Boolean(user));
  const feedback = useActionFeedback();
  const [activeChapter, setActiveChapter] = useState<Chapter | null>(null);
  const [draftContent, setDraftContent] = useState("");
  const [pane, setPane] = useState<Pane>(null);
  const [zenMode, setZenMode] = useState(false);
  const [saving, setSaving] = useState(false);
  const [addBusy, setAddBusy] = useState(false);
  const [syncOutlineBusy, setSyncOutlineBusy] = useState(false);
  const [exportBtn, setExportBtn] = useState<string | null>(null);
  const [highlightQuery, setHighlightQuery] = useState<string | null>(null);
  const [onboardingOpen, setOnboardingOpen] = useState(false);
  const [graphSuggest, setGraphSuggest] = useState(false);
  const syncOutlineTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const sortedChapters = useMemo(() => [...chapters].sort((a, b) => a.order_index - b.order_index), [chapters]);
  const generatedCount = chapters.filter((c) => chapterHasContent(c)).length;
  const openForeshadowCount = foreshadowings.filter((f) => f.status === "open").length;

  const { health, checking, runHealthCheck } = useChapterHealth(activeChapter?.id, draftContent);

  const updateChapterCache = useCallback(
    (chapter: Chapter, content = chapter.content) => {
      const next = { ...chapter, content, has_content: Boolean((content || "").trim()) };
      setActiveChapter(next);
      if (next.id) storeWritingChapter(id, next.id);
      void setChapters((prev: Chapter[] | undefined) => (prev ?? []).map((row) => (row.id === next.id ? next : row)), {
        revalidate: false,
      });
    },
    [id, setChapters]
  );

  const renameChapter = useCallback(
    async (title: string) => {
      if (!activeChapter) return;
      try {
        const updated = await patchChapter(activeChapter.id, { title });
        const next = { ...activeChapter, title: updated.title };
        setActiveChapter(next);
        void setChapters((prev: Chapter[] | undefined) =>
          (prev ?? []).map((row) => (row.id === next.id ? { ...row, title: updated.title } : row)),
          { revalidate: false }
        );
      } catch {
        feedback.setStatus({ phase: "error", message: "章节标题保存失败" });
      }
    },
    [activeChapter, feedback, setChapters]
  );

  const copilot = useCopilotStream({
    chapter: activeChapter,
    draftContent,
    onChapterUpdated: updateChapterCache,
    onForeshadowingsRefresh: () => void setForeshadowings(),
  });

  useEffect(() => {
    if (searchParams.get("onboarding") === "1") setOnboardingOpen(true);
    const p = paneFromSearchParam(searchParams.get("pane"));
    if (p) {
      if (p === "health" || p === "diagnosis" || p === "continuity") setPane("health");
      else if (p === "foreshadow" || p === "narrative" || p === "context") setPane(p);
    }
    const chapterId = chapterIdFromSearchParam(searchParams.get("chapter"));
    if (chapterId && chapters.length) {
      const target = chapters.find((c) => c.id === chapterId);
      if (target) setActiveChapter(target);
    }
    if (searchParams.has("pane") || searchParams.has("chapter") || searchParams.has("onboarding")) {
      const params = new URLSearchParams(searchParams.toString());
      params.delete("pane");
      params.delete("chapter");
      params.delete("onboarding");
      const qs = params.toString();
      router.replace(`/books/${id}${qs ? `?${qs}` : ""}`, { scroll: false });
    }
  }, [chapters, id, router, searchParams]);

  useEffect(() => {
    const stored = typeof window !== "undefined" ? localStorage.getItem(`webnovel-writing-chapter:${id}`) : null;
    const fromUrl = chapterIdFromSearchParam(searchParams.get("chapter"));
    const preferredId = fromUrl || stored;
    const fallback = sortedChapters.find((c) => chapterHasContent(c)) || sortedChapters[0] || null;
    if (!activeChapter) {
      const pick = preferredId ? sortedChapters.find((c) => c.id === preferredId) || fallback : fallback;
      setActiveChapter(pick);
      return;
    }
    const latest = chapters.find((c) => c.id === activeChapter.id);
    if (!latest) {
      setActiveChapter(fallback);
      return;
    }
    const hasLocalDraft = draftContent !== (activeChapter.content || "");
    if (!copilot.generating && !saving && !hasLocalDraft && latest !== activeChapter) {
      setActiveChapter(latest);
    }
  }, [activeChapter, chapters, copilot.generating, draftContent, id, saving, searchParams, sortedChapters]);

  useEffect(() => {
    setDraftContent(activeChapter?.content || "");
  }, [activeChapter?.id, activeChapter?.content]);

  useEffect(() => {
    if (!activeChapter?.id || !chapterNeedsContentHydration(activeChapter)) return;
    let cancelled = false;
    void api
      .get<Chapter>(`/chapters/${activeChapter.id}`)
      .then((full) => {
        if (cancelled) return;
        updateChapterCache(full, full.content);
      })
      .catch(() => {
        if (!cancelled) feedback.setStatus({ phase: "error", message: "章节正文加载失败" });
      });
    return () => {
      cancelled = true;
    };
  }, [activeChapter, feedback, updateChapterCache]);

  useEffect(() => {
    copilot.setInstruction("");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reset instruction when chapter changes only
  }, [activeChapter?.id]);

  useEffect(() => {
    if (copilot.phase !== "postCheck" || !activeChapter) return;
    void runHealthCheck({ openOnBlocking: true }).then((result) => {
      if (result?.openPane) setPane("health");
      setGraphSuggest(true);
      copilot.acknowledgePostCheck();
    });
  }, [activeChapter, copilot.phase, runHealthCheck]);

  const selectChapter = (chapter: Chapter) => {
    setActiveChapter(chapter);
    storeWritingChapter(id, chapter.id);
  };

  const scheduleOutlineSync = useCallback(() => {
    if (!activeChapter || !(draftContent || "").trim()) return;
    if (syncOutlineTimerRef.current) clearTimeout(syncOutlineTimerRef.current);
    syncOutlineTimerRef.current = setTimeout(() => {
      void api.post(`/chapters/${activeChapter.id}/outline/sync-from-content`).catch(() => undefined);
    }, 8000);
  }, [activeChapter, draftContent]);

  const addChapterAtEnd = async () => {
    setAddBusy(true);
    await feedback.run(
      "正在新增章节...",
      async () => {
        const insertAfter = sortedChapters.length ? sortedChapters[sortedChapters.length - 1].order_index : null;
        await api.post(`/books/${id}/outline/chapters`, {
          title: `第${sortedChapters.length + 1}章`,
          insert_after: insertAfter,
        });
        const next = await api.get<Chapter[]>(`/books/${id}/chapters?omit_content=1`);
        await setChapters(next, { revalidate: false });
        const latest = [...next].sort((a, b) => b.order_index - a.order_index)[0] || null;
        setActiveChapter(latest);
        if (latest) storeWritingChapter(id, latest.id);
      },
      "章节已添加"
    );
    setAddBusy(false);
  };

  const saveChapter = async () => {
    if (!activeChapter) return;
    setSaving(true);
    await feedback.run("正在保存章节...", async () => {
      const updated = await patchChapter(activeChapter.id, { content: draftContent });
      updateChapterCache(updated, updated.content);
      scheduleOutlineSync();
      const result = await runHealthCheck({ silent: true, openOnBlocking: true });
      if (result?.openPane) setPane("health");
      return "章节已保存";
    });
    setSaving(false);
  };

  const syncOutlineFromContent = async () => {
    if (!activeChapter) return;
    setSyncOutlineBusy(true);
    await feedback.run(
      "正在根据正文同步本章大纲...",
      async () => {
        const result = await api.post<Chapter>(`/chapters/${activeChapter.id}/outline/sync-from-content`);
        updateChapterCache(result);
      },
      "本章推进卡已更新"
    );
    setSyncOutlineBusy(false);
  };

  const applyFixContent = (text: string) => {
    setDraftContent(text);
    copilot.run("continue", "", text);
  };

  const exportChapterQuery = (format: "txt" | "md" | "docx", chapterIds?: string[]) => {
    const params = new URLSearchParams({ format, only_generated: "true" });
    chapterIds?.forEach((chapterId) => params.append("chapter_ids", chapterId));
    return `/books/${id}/export?${params.toString()}`;
  };

  const exportProps: WorkbenchExportProps = {
    generatedCount,
    chapterCount: chapters.length,
    chapters,
    activeBtn: exportBtn,
    actionBusy: feedback.status?.phase === "loading",
    onExport: (format, chapterIds) => {
      setExportBtn(`export-${format}`);
      void feedback
        .run(
          `正在导出正文 ${format.toUpperCase()}...`,
          async () => {
            await api.download(
              exportChapterQuery(format, chapterIds),
              `${book?.title || "book"}.${format}`
            );
          },
          "导出完成"
        )
        .finally(() => setExportBtn(null));
    },
    onExportOutline: (format) => {
      setExportBtn(`export-outline-${format}`);
      void feedback
        .run(
          `正在导出大纲 ${format.toUpperCase()}...`,
          async () => {
            await api.download(
              `/books/${id}/export-outline?format=${format}`,
              `${book?.title || "book"}_outline.${format}`
            );
          },
          "导出完成"
        )
        .finally(() => setExportBtn(null));
    },
  };

  const { importBtn, importChapters } = useBookChapterImport({
    bookId: id,
    onImported: () => void refreshAll(),
    run: (loadingMessage, fn, successMessage) => feedback.run(loadingMessage, fn, successMessage),
  });

  const transferActiveBtn = exportBtn || importBtn;
  const transferBusy = feedback.status?.phase === "loading";

  const healthHint =
    health && health.issueCount > 0
      ? `${health.blockingCount > 0 ? `${health.blockingCount} 项须修复` : `${health.issueCount} 项建议`}`
      : null;
  const activeOutline = (activeChapter?.outline_snapshot || {}) as OutlineSnapshot;
  const activeChapterIndex = activeChapter ? sortedChapters.findIndex((c) => c.id === activeChapter.id) + 1 : 0;
  const hasDraft = Boolean(draftContent.trim());
  const generationObjective =
    copilot.instruction.trim() ||
    (hasDraft
      ? defaultCopilotInstruction("continue")
      : "从本章推进卡生成首版正文，并保持人物状态、伏笔与节奏连续。");
  const generationContext = [
    activeOutline.conflict ? `冲突：${activeOutline.conflict}` : "",
    activeOutline.gain ? `收益：${activeOutline.gain}` : "",
    activeOutline.hook ? `钩子：${activeOutline.hook}` : "",
    ...(activeOutline.core_events || []).slice(0, 2).map((event) => `情节点：${event}`),
  ].filter(Boolean);

  const openRailPane = (p: IconRailPane) => setPane((cur) => (cur === p ? null : p));

  if (loading || !book) {
    return <HeroSplash mode="loading" loadingHint="正在载入写作台…" />;
  }

  return (
    <WorkbenchShell
      bookId={id}
      bookTitle={book.title}
      chapterTitle={activeChapter ? chapterLabel(activeChapter) : ""}
      wordCount={visibleCharCount(draftContent)}
      generating={copilot.generating}
      zenMode={zenMode}
      onZenModeChange={setZenMode}
      exportProps={{
        ...exportProps,
        activeBtn: transferActiveBtn,
        actionBusy: transferBusy,
      }}
      importProps={{
        chapterCount: chapters.length,
        activeBtn: transferActiveBtn,
        actionBusy: transferBusy,
        onImport: importChapters,
      }}
      onOpenHealth={() => setPane("health")}
      onOpenForeshadow={() => setPane("foreshadow")}
      onOpenNarrative={() => setPane("narrative")}
      onOpenContext={() => setPane("context")}
      onNewChapter={addChapterAtEnd}
      onSave={() => void saveChapter()}
      onGenerate={() => copilot.run("continue")}
    >
      <BookOnboarding
        bookId={id}
        bookTitle={book.title}
        open={onboardingOpen}
        onClose={() => setOnboardingOpen(false)}
      />

      <div className={`writing-workbench${zenMode ? " writing-workbench--zen" : ""}`}>
        <ActionStatusBar status={feedback.status} onDismiss={feedback.clear} />
        {!zenMode ? (
          <ChapterNavigator
            chapters={chapters}
            activeId={activeChapter?.id}
            lockOtherChapters={copilot.generating}
            onSelect={selectChapter}
            onAddChapter={addChapterAtEnd}
            addChapterBusy={addBusy}
            addChapterDisabled={saving || copilot.generating}
          />
        ) : null}

        <div className="writing-workbench__main">
          {activeChapter ? (
            <>
              <div className="writing-workbench__canvas-wrap">
                <div className={`generation-studio${zenMode ? " generation-studio--zen" : ""}`}>
                  {!zenMode ? (
                    <section className="generation-hero" aria-label="AI 生成概览">
                      <div className="generation-hero__copy">
                        <p className="generation-eyebrow">AI Generation Canvas</p>
                        <h1>让下一章生成有明确目标</h1>
                        <p>
                          当前聚焦第 {activeChapterIndex || "—"} / {sortedChapters.length || "—"} 章，AI 将围绕本章推进卡、人物状态和已写正文继续推进。
                        </p>
                        <div className="generation-hero__chips" aria-label="当前生成状态">
                          <span>{generationPhaseLabel(copilot.phase, hasDraft)}</span>
                          <span>{visibleCharCount(draftContent)} 字</span>
                          {healthHint ? <span>{healthHint}</span> : <span>一致性待命</span>}
                        </div>
                      </div>
                      <div className="generation-hero__focus">
                        <span>Next Intent</span>
                        <p>{generationObjective}</p>
                      </div>
                    </section>
                  ) : null}

                  <div className="generation-studio__body">
                    <div className="generation-studio__editor">
                      <WritingCanvas
                        chapter={activeChapter}
                        value={draftContent}
                        disabled={copilot.generating || saving}
                        streaming={copilot.generating}
                        zenMode={zenMode}
                        onChange={setDraftContent}
                        onTitleChange={renameChapter}
                        onRewriteSelection={(text) => copilot.run("rewrite", text)}
                        onExpandSelection={(text) => copilot.run("expand", text)}
                        onPolishSelection={(level, text) => copilot.run("compress", text, `${polishInstruction(level)}\n\n选中片段：\n${text}`)}
                        onOpenDiagnosis={() => setPane("health")}
                        highlightQuery={highlightQuery}
                        onHighlightConsumed={() => setHighlightQuery(null)}
                      />
                    </div>
                    {!zenMode ? (
                      <aside className="generation-studio__aside" aria-label="生成上下文">
                        <ChapterOutlineRefPanel
                          chapter={activeChapter}
                          outline={activeOutline}
                          onSyncOutline={syncOutlineFromContent}
                          syncBusy={syncOutlineBusy}
                          syncDisabled={copilot.generating || saving || !(draftContent || "").trim()}
                          variant="inline"
                        />
                        <section className="generation-context-panel">
                          <div>
                            <p className="generation-eyebrow">Context Lock</p>
                            <h2>生成时优先锁定</h2>
                          </div>
                          <ul>
                            {generationContext.length ? (
                              generationContext.map((item) => <li key={item}>{item}</li>)
                            ) : (
                              <li>暂无推进卡要点，可先到大纲页补充冲突、收益和钩子。</li>
                            )}
                          </ul>
                        </section>
                      </aside>
                    ) : null}
                  </div>
                </div>
                <CopilotBar
                  phase={copilot.phase}
                  instruction={copilot.instruction}
                  onInstructionChange={copilot.setInstruction}
                  onContinue={() => copilot.run("continue")}
                  onStop={copilot.stop}
                  onSave={() => void saveChapter()}
                  saving={saving}
                  healthHint={checking ? "检查中…" : healthHint}
                />
                {graphSuggest ? (
                  <div className="copilot-suggest-chips">
                    <button
                      type="button"
                      className="copilot-suggest-chips__chip"
                      onClick={() => {
                        setGraphSuggest(false);
                        void api.post(`/chapters/${activeChapter.id}/character-graph/update`).then(() => {
                          feedback.setStatus({ phase: "success", message: "人物关系图已更新" });
                        });
                      }}
                    >
                      更新人物关系图？
                    </button>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => setGraphSuggest(false)}>
                      忽略
                    </button>
                  </div>
                ) : null}
              </div>
              <IconRail
                activePane={pane}
                healthBadge={health?.issueCount ?? 0}
                blockingBadge={health?.blockingCount ?? 0}
                foreshadowCount={openForeshadowCount}
                checking={checking}
                zenMode={zenMode}
                onOpen={openRailPane}
              />
            </>
          ) : (
            <section className="card empty-writing-state">
              <h2 className="panel-title">还没有章节</h2>
              <p className="panel-subtitle">先新增第一章，或在结构中规划章节。</p>
              <BusyButton className="btn btn-primary" busy={addBusy} busyLabel="新增中..." onClick={addChapterAtEnd}>
                新增第一章
              </BusyButton>
            </section>
          )}
        </div>
      </div>

      {activeChapter ? (
        <>
          <SlidePane
            open={pane === "health"}
            title="章节健康度"
            subtitle="诊断与一致性"
            onClose={() => setPane(null)}
          >
            <ChapterHealthPane
              bookId={id}
              chapterId={activeChapter.id}
              content={draftContent}
              onHighlightIssue={(message) => setHighlightQuery(message)}
              onApplyFix={applyFixContent}
            />
          </SlidePane>
          <SlidePane open={pane === "foreshadow"} title="伏笔线索" subtitle="全书伏笔与当前章节关联" onClose={() => setPane(null)}>
            <ForeshadowPane
              bookId={id}
              chapters={chapters}
              foreshadowings={foreshadowings}
              activeChapter={activeChapter}
              onChanged={() => void setForeshadowings()}
              disabled={copilot.generating || saving}
            />
          </SlidePane>
          <SlidePane open={pane === "narrative"} title="叙事引擎" subtitle="人物、时间线与一致性检查" onClose={() => setPane(null)}>
            <NarrativePane bookId={id} activeChapter={activeChapter} disabled={copilot.generating || saving} />
          </SlidePane>
          <SlidePane open={pane === "context"} title="本章上下文" subtitle="大纲与前文承接" onClose={() => setPane(null)}>
            <div className="context-pane-stack">
              <ChapterOutlineRefPanel
                chapter={activeChapter}
                outline={activeOutline}
                onSyncOutline={syncOutlineFromContent}
                syncBusy={syncOutlineBusy}
                syncDisabled={copilot.generating || saving || !(draftContent || "").trim()}
              />
            </div>
          </SlidePane>
        </>
      ) : null}
    </WorkbenchShell>
  );
}
