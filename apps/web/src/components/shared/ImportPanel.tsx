"use client";

import { useCallback, useRef, useState } from "react";
import { BusyButton } from "@/components/ActionStatus";
import { useConfirm } from "@/components/ConfirmProvider";
import { CHAPTER_IMPORT_ACCEPT } from "@/lib/chapterImportFile";
import { useChapterImportDrop } from "@/lib/useChapterImportDrop";
import type { ImportMode } from "@/components/shared/ImportMenu";

export type ImportPanelProps = {
  chapterCount: number;
  activeBtn: string | null;
  actionBusy: boolean;
  onImport: (file: File, mode: ImportMode) => void | Promise<void>;
  onClose?: () => void;
  embedded?: boolean;
};

export function ImportPanel({
  chapterCount,
  activeBtn,
  actionBusy,
  onImport,
  onClose,
  embedded,
}: ImportPanelProps) {
  const confirm = useConfirm();
  const [mode, setMode] = useState<ImportMode>("append");
  const inputRef = useRef<HTMLInputElement>(null);

  const { dragActive, importFile, dropHandlers } = useChapterImportDrop({
    chapterCount,
    mode,
    disabled: actionBusy,
    onImport: async (file, importMode) => {
      onClose?.();
      await onImport(file, importMode);
    },
    confirm,
  });

  const pickFile = useCallback(() => {
    inputRef.current?.click();
  }, []);

  const handleFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    onClose?.();
    await importFile(file);
  };

  return (
    <div className={`import-panel${embedded ? " import-panel--embedded" : ""}`}>
      <input
        ref={inputRef}
        type="file"
        accept={CHAPTER_IMPORT_ACCEPT}
        hidden
        onChange={(event) => void handleFile(event)}
      />
      {!embedded ? (
        <div className="export-menu__header">
          <div>
            <span className="export-menu__eyebrow">Import</span>
            <h3>导入章节</h3>
          </div>
          <span className="export-menu__summary">当前 {chapterCount} 章</span>
        </div>
      ) : null}
      <div className="import-menu__body">
        <p className="import-menu__hint">
          支持 TXT、Markdown、DOCX。可拖拽文件到下方区域，或点击按钮选择文件；系统会按「第N章」标题自动拆分章节。
        </p>
        <div className={`import-menu__dropzone${dragActive ? " is-active" : ""}`} {...dropHandlers}>
          <span className="import-menu__dropzone-icon" aria-hidden>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" x2="12" y1="3" y2="15" />
            </svg>
          </span>
          <strong>{dragActive ? "松开即可导入" : "拖拽文件到此处"}</strong>
          <small>TXT · Markdown · DOCX</small>
        </div>
        <fieldset className="import-menu__modes">
          <legend>导入方式</legend>
          <label className={`import-menu__mode${mode === "append" ? " is-active" : ""}`}>
            <input
              type="radio"
              name="import-mode"
              value="append"
              checked={mode === "append"}
              onChange={() => setMode("append")}
            />
            <span>
              <strong>追加到末尾</strong>
              <small>保留现有章节，在目录末尾新增导入内容</small>
            </span>
          </label>
          <label className={`import-menu__mode${mode === "replace" ? " is-active" : ""}`}>
            <input
              type="radio"
              name="import-mode"
              value="replace"
              checked={mode === "replace"}
              onChange={() => setMode("replace")}
            />
            <span>
              <strong>替换全部章节</strong>
              <small>清空当前章节后，用文件内容重建目录</small>
            </span>
          </label>
        </fieldset>
      </div>
      <div className="export-menu__footer">
        <div className="export-menu__actions">
          <BusyButton
            type="button"
            className="btn btn-primary export-menu__primary"
            role="menuitem"
            disabled={actionBusy}
            busy={activeBtn === "import-chapters"}
            busyLabel="导入中…"
            onClick={() => void pickFile()}
          >
            选择文件并导入
          </BusyButton>
        </div>
      </div>
    </div>
  );
}
