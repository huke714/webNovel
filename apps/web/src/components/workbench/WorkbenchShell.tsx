"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { isWritingPage, writingPagePath, type WorkbenchPane } from "@/lib/workbenchPanes";
import type { ReactNode } from "react";
import { useAuth } from "@/components/AuthProvider";
import { RequireAuth } from "@/components/RequireAuth";
import { Sidebar } from "@/components/workbench/Sidebar";
import { StatusBar } from "@/components/workbench/StatusBar";
import { CommandPalette, type WorkbenchCommand } from "@/components/workbench/CommandPalette";
import { ZenModeToggle } from "@/components/workbench/ZenModeToggle";
import { ShortcutsHelpModal } from "@/components/workbench/ShortcutsHelpModal";
import { WorkbenchErrorBoundary } from "@/components/workbench/WorkbenchErrorBoundary";

type ExportFormat = "txt" | "md" | "docx";

export type WorkbenchExportChapter = {
  id: string;
  order_index: number;
  title: string;
  content?: string | null;
};

export type WorkbenchExportProps = {
  generatedCount: number;
  chapterCount: number;
  chapters?: WorkbenchExportChapter[];
  activeBtn: string | null;
  actionBusy: boolean;
  onExport: (format: ExportFormat, chapterIds?: string[]) => void;
  onExportOutline?: (format: ExportFormat) => void;
};

export type WorkbenchImportProps = {
  chapterCount: number;
  activeBtn: string | null;
  actionBusy: boolean;
  onImport: (file: File, mode: "append" | "replace") => void | Promise<void>;
};

type Props = {
  children: ReactNode;
  bookId?: string | null;
  bookTitle?: string;
  chapterTitle?: string;
  wordCount?: number;
  generating?: boolean;
  zenMode?: boolean;
  onZenModeChange?: (zen: boolean) => void;
  onOpenHealth?: () => void;
  onOpenForeshadow?: () => void;
  onOpenNarrative?: () => void;
  onOpenContext?: () => void;
  onNewChapter?: () => void;
  onSave?: () => void;
  onGenerate?: () => void;
  exportProps?: WorkbenchExportProps;
  importProps?: WorkbenchImportProps;
};

const WORKBENCH_UPDATES = [
  "侧栏数据入口合并导入导出",
  "导航分区更清晰",
  "移动端支持更多菜单",
  "命令面板可搜索导入导出",
];

const WORKBENCH_UPDATE_TEXT = `应用新功能：${WORKBENCH_UPDATES.join(" · ")}`;

export function WorkbenchShell({
  children,
  bookId,
  bookTitle,
  chapterTitle,
  wordCount,
  generating,
  zenMode: zenModeProp,
  onZenModeChange,
  onOpenHealth,
  onOpenForeshadow,
  onOpenNarrative,
  onOpenContext,
  onNewChapter,
  onSave,
  onGenerate,
  exportProps,
  importProps,
}: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const { user } = useAuth();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [zenInternal, setZenInternal] = useState(false);

  const zenMode = zenModeProp ?? zenInternal;
  const setZenMode = (value: boolean) => {
    onZenModeChange?.(value);
    if (zenModeProp === undefined) setZenInternal(value);
  };

  const openPaneOrNavigate = useCallback(
    (pane: WorkbenchPane, handler?: () => void) => {
      if (!bookId) return;
      if (handler && isWritingPage(pathname, bookId)) {
        handler();
        return;
      }
      router.push(writingPagePath(bookId, pane));
    },
    [bookId, pathname, router]
  );

  const handleOpenHealth = useCallback(
    () => openPaneOrNavigate("health", onOpenHealth),
    [onOpenHealth, openPaneOrNavigate]
  );
  const handleOpenForeshadow = useCallback(
    () => openPaneOrNavigate("foreshadow", onOpenForeshadow),
    [onOpenForeshadow, openPaneOrNavigate]
  );
  const handleOpenNarrative = useCallback(
    () => openPaneOrNavigate("narrative", onOpenNarrative),
    [onOpenNarrative, openPaneOrNavigate]
  );
  const handleOpenContext = useCallback(
    () => openPaneOrNavigate("context", onOpenContext),
    [onOpenContext, openPaneOrNavigate]
  );

  const goToWriting = useCallback(() => {
    if (!bookId) return;
    if (isWritingPage(pathname, bookId)) return;
    router.push(writingPagePath(bookId));
  }, [bookId, pathname, router]);

  const commands = useMemo<WorkbenchCommand[]>(() => {
    const list: WorkbenchCommand[] = [
      { id: "bookshelf", label: "回到书架", hint: "查看所有作品", action: () => router.push("/") },
      { id: "help", label: "键盘快捷键", shortcut: "Ctrl+/", action: () => setHelpOpen(true) },
      { id: "zen", label: zenMode ? "退出禅模式" : "进入禅模式", shortcut: "Ctrl+P", action: () => setZenMode(!zenMode) },
    ];
    if (bookId) {
      list.push(
        { id: "writing", label: "打开写作台", hint: "回到当前章节正文", action: () => router.push(`/books/${bookId}`) },
        { id: "structure", label: "打开结构", hint: "大纲与章节管理", action: () => router.push(`/books/${bookId}/structure`) },
        { id: "bible", label: "打开设定", hint: "世界观、人物与文风", action: () => router.push(`/books/${bookId}/bible`) },
        { id: "context", label: "本章上下文", action: handleOpenContext },
        { id: "health", label: "章节健康度", hint: "诊断与一致性", shortcut: "Ctrl+D", action: handleOpenHealth },
        { id: "foreshadow", label: "伏笔线索", action: handleOpenForeshadow },
        { id: "narrative", label: "叙事引擎", action: handleOpenNarrative },
        {
          id: "new-chapter",
          label: "新增章节",
          shortcut: "Ctrl+N",
          action: () => (onNewChapter ? onNewChapter() : goToWriting()),
        },
        {
          id: "save",
          label: "保存当前章节",
          shortcut: "Ctrl+S",
          action: () => (onSave ? onSave() : goToWriting()),
        },
        {
          id: "generate",
          label: "AI继续写",
          shortcut: "Ctrl+G",
          action: () => (onGenerate ? onGenerate() : goToWriting()),
        },
        { id: "settings", label: "工作台设置", hint: "AI接入和书籍偏好", action: () => router.push(`/books/${bookId}/settings`) }
      );
      if (exportProps || importProps) {
        if (importProps) {
          list.push({
            id: "import-chapters",
            label: "导入章节",
            hint: "从 TXT / MD / DOCX 导入",
            action: () => router.push(`/books/${bookId}/settings`),
          });
        }
        if (exportProps) {
          list.push(
            {
              id: "export-txt",
              label: "导出正文 TXT",
              hint: "下载已生成章节",
              action: () => exportProps.onExport("txt"),
            },
            {
              id: "export-md",
              label: "导出正文 MD",
              action: () => exportProps.onExport("md"),
            },
            {
              id: "export-outline",
              label: "导出大纲",
              hint: "下载目录大纲",
              action: () => exportProps.onExportOutline?.("txt"),
            }
          );
        }
      }
    }
    return list;
  }, [
    bookId,
    exportProps,
    importProps,
    goToWriting,
    handleOpenHealth,
    handleOpenContext,
    handleOpenForeshadow,
    handleOpenNarrative,
    onGenerate,
    onNewChapter,
    onSave,
    router,
    zenMode,
  ]);

  useEffect(() => {
    if (zenMode) setSidebarCollapsed(true);
  }, [zenMode]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey;
      if (!mod) return;
      const key = e.key.toLowerCase();
      if (key === "k") {
        e.preventDefault();
        setPaletteOpen(true);
      } else if (key === "/" || (e.shiftKey && key === "?")) {
        e.preventDefault();
        setHelpOpen(true);
      } else if (key === "p") {
        e.preventDefault();
        setZenMode(!zenMode);
      } else if (key === "d" && bookId) {
        e.preventDefault();
        handleOpenHealth();
      } else if (key === "n" && bookId) {
        e.preventDefault();
        if (onNewChapter) onNewChapter();
        else goToWriting();
      } else if (key === "s" && bookId) {
        e.preventDefault();
        if (onSave) onSave();
        else goToWriting();
      } else if (key === "g" && bookId) {
        e.preventDefault();
        if (onGenerate) onGenerate();
        else goToWriting();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [bookId, goToWriting, handleOpenHealth, onGenerate, onNewChapter, onSave, setZenMode, zenMode]);

  const frameClass = [
    "workbench-frame",
    sidebarCollapsed ? "workbench-frame--collapsed" : "",
    zenMode ? "workbench-frame--zen" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <RequireAuth>
      <div className={frameClass}>
        {!zenMode ? (
          <Sidebar
            collapsed={sidebarCollapsed}
            onCollapsedChange={setSidebarCollapsed}
            activePath={pathname}
            bookId={bookId}
            exportProps={exportProps}
            importProps={importProps}
          />
        ) : null}
        <main className="workbench-main">
          {!zenMode ? (
            <div className="workbench-update-ticker" aria-label="应用更新">
              <div className="workbench-update-ticker__track">
                {[0, 1].map((index) => (
                  <span key={index} className="workbench-update-ticker__item">
                    {WORKBENCH_UPDATE_TEXT}
                  </span>
                ))}
              </div>
            </div>
          ) : null}
          <WorkbenchErrorBoundary label="工作台内容">
            {children}
          </WorkbenchErrorBoundary>
        </main>
        {!zenMode ? (
          <StatusBar
            user={user}
            bookTitle={bookTitle}
            chapterTitle={chapterTitle}
            wordCount={wordCount}
            generating={generating}
            trailing={<ZenModeToggle active={zenMode} onToggle={() => setZenMode(!zenMode)} />}
          />
        ) : (
          <div className="zen-mode-bar">
            <ZenModeToggle active={zenMode} onToggle={() => setZenMode(!zenMode)} />
            {chapterTitle ? <span className="zen-mode-bar__chapter">{chapterTitle}</span> : null}
          </div>
        )}
        {!zenMode ? (
          <button type="button" className="command-fab" onClick={() => setPaletteOpen(true)} aria-label="打开命令面板">
            Ctrl K
          </button>
        ) : null}
        <WorkbenchErrorBoundary label="命令面板">
          <CommandPalette open={paletteOpen} commands={commands} onClose={() => setPaletteOpen(false)} />
        </WorkbenchErrorBoundary>
        <ShortcutsHelpModal open={helpOpen} onClose={() => setHelpOpen(false)} />
      </div>
    </RequireAuth>
  );
}
