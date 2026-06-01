"use client";

import { useEffect, useMemo, useState } from "react";
import { BusyButton } from "@/components/ActionStatus";
import { chapterHasContent } from "@/lib/chapterContent";

export type ExportFormat = "txt" | "md" | "docx";

export type ExportChapter = {
  id: string;
  order_index: number;
  title: string;
  content?: string | null;
};

export type ExportPanelProps = {
  generatedCount: number;
  chapterCount: number;
  chapters?: ExportChapter[];
  activeBtn: string | null;
  actionBusy: boolean;
  onExport: (format: ExportFormat, chapterIds?: string[]) => void;
  onExportOutline?: (format: ExportFormat) => void;
  onClose?: () => void;
  embedded?: boolean;
};

export function ExportPanel({
  generatedCount,
  chapterCount,
  chapters,
  activeBtn,
  actionBusy,
  onExport,
  onExportOutline,
  onClose,
  embedded,
}: ExportPanelProps) {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [exportFormat, setExportFormat] = useState<ExportFormat>("txt");
  const selectableChapters = useMemo(
    () => [...(chapters ?? [])].sort((a, b) => a.order_index - b.order_index),
    [chapters]
  );
  const chaptersWithContent = useMemo(
    () => selectableChapters.filter((chapter) => chapterHasContent(chapter)),
    [selectableChapters]
  );

  useEffect(() => {
    if (!chapters) return;
    const validIds = new Set(selectableChapters.map((chapter) => chapter.id));
    const generatedIds = chaptersWithContent.map((chapter) => chapter.id);
    setSelectedIds((prev) => {
      const next = prev.filter((id) => validIds.has(id));
      if (next.length) return next;
      return generatedIds;
    });
  }, [chapters, chaptersWithContent, selectableChapters]);

  const generatedIdSet = useMemo(
    () => new Set(chaptersWithContent.map((chapter) => chapter.id)),
    [chaptersWithContent]
  );
  const selectedChapterIds = chapters ? selectedIds.filter((id) => generatedIdSet.has(id)) : undefined;
  const selectedBodyCount = selectedChapterIds?.length ?? 0;
  const allContentSelected = chaptersWithContent.length > 0 && selectedBodyCount === chaptersWithContent.length;
  const bodyDisabled = actionBusy || generatedCount === 0 || Boolean(chapters && selectedBodyCount === 0);
  const outlineDisabled = actionBusy || chapterCount === 0;

  const invertSelection = () => {
    const selected = new Set(selectedIds);
    setSelectedIds(chaptersWithContent.filter((chapter) => !selected.has(chapter.id)).map((chapter) => chapter.id));
  };

  const close = () => onClose?.();

  return (
    <div className={`export-panel${embedded ? " export-panel--embedded" : ""}`}>
      {!embedded ? (
        <div className="export-menu__header">
          <div>
            <span className="export-menu__eyebrow">Export</span>
            <h3>导出作品</h3>
          </div>
          <span className="export-menu__summary">
            正文 {generatedCount}/{chapterCount}
            {chapters ? ` · 已选 ${selectedBodyCount}` : ""}
          </span>
        </div>
      ) : null}
      {chapters ? (
        <div className="export-menu__picker" aria-label="选择导出章节">
          <div className="export-menu__picker-actions">
            <span>章节选择</span>
            <button
              type="button"
              className={`export-menu__select-btn${allContentSelected ? " is-active" : ""}`}
              onClick={() => setSelectedIds(chaptersWithContent.map((chapter) => chapter.id))}
            >
              全选
            </button>
            <button type="button" className="export-menu__select-btn" onClick={invertSelection}>
              反选
            </button>
            <button type="button" className="export-menu__select-btn" onClick={() => setSelectedIds([])}>
              清空
            </button>
          </div>
          <div className="export-menu__chapter-list">
            {selectableChapters.map((chapter) => {
              const hasContent = chapterHasContent(chapter);
              const checked = selectedIds.includes(chapter.id);
              return (
                <label
                  key={chapter.id}
                  className={`export-menu__chapter${checked ? " is-selected" : ""}${hasContent ? "" : " is-disabled"}`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={!hasContent}
                    onChange={(event) => {
                      const nextChecked = event.currentTarget.checked;
                      setSelectedIds((prev) =>
                        nextChecked ? [...prev, chapter.id] : prev.filter((id) => id !== chapter.id)
                      );
                    }}
                  />
                  <span className="export-menu__chapter-main">
                    <span className="export-menu__chapter-order">第{chapter.order_index}章</span>
                    <span className="export-menu__chapter-title">{chapter.title || "未命名"}</span>
                  </span>
                  <span className="export-menu__chapter-state">{hasContent ? "正文" : "空"}</span>
                </label>
              );
            })}
          </div>
        </div>
      ) : null}
      <div className="export-menu__footer">
        <label className="export-menu__format-select">
          <span>导出格式</span>
          <select
            value={exportFormat}
            onChange={(event) => setExportFormat(event.currentTarget.value as ExportFormat)}
            aria-label="导出格式"
          >
            <option value="txt">TXT 文本</option>
            <option value="md">MD Markdown</option>
            <option value="docx">DOCX Word</option>
          </select>
        </label>
        <div className="export-menu__actions">
          <BusyButton
            type="button"
            className="btn btn-primary export-menu__primary"
            role="menuitem"
            disabled={bodyDisabled}
            busy={activeBtn === `export-${exportFormat}`}
            busyLabel="导出中…"
            onClick={() => {
              close();
              onExport(exportFormat, selectedChapterIds);
            }}
          >
            导出正文
          </BusyButton>
          {onExportOutline ? (
            <BusyButton
              type="button"
              className="btn btn-ghost export-menu__secondary"
              role="menuitem"
              disabled={outlineDisabled}
              busy={activeBtn === `export-outline-${exportFormat}`}
              busyLabel="导出中…"
              onClick={() => {
                close();
                onExportOutline(exportFormat);
              }}
            >
              导出大纲
            </BusyButton>
          ) : null}
        </div>
      </div>
    </div>
  );
}
