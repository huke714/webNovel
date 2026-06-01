"use client";

import type { ReactNode } from "react";
import { useConfirm } from "@/components/ConfirmProvider";
import type { ImportMode } from "@/components/shared/ImportMenu";
import { useChapterImportDrop } from "@/lib/useChapterImportDrop";

type Props = {
  children: ReactNode;
  chapterCount: number;
  mode?: ImportMode;
  disabled?: boolean;
  onImport: (file: File, mode: ImportMode) => void | Promise<void>;
  label?: string;
  hint?: string;
};

export function ChapterImportDropZone({
  children,
  chapterCount,
  mode = "append",
  disabled,
  onImport,
  label = "拖拽章节文件到此处",
  hint = "支持 TXT、Markdown、DOCX，松开后按当前导入方式写入",
}: Props) {
  const confirm = useConfirm();
  const { dragActive, dropHandlers } = useChapterImportDrop({
    chapterCount,
    mode,
    disabled,
    onImport,
    confirm,
  });

  return (
    <div
      className={`chapter-import-dropzone${dragActive ? " chapter-import-dropzone--active" : ""}${disabled ? " chapter-import-dropzone--disabled" : ""}`}
      {...dropHandlers}
    >
      {children}
      {dragActive ? (
        <div className="chapter-import-dropzone__overlay" aria-hidden>
          <div className="chapter-import-dropzone__panel">
            <strong>{label}</strong>
            <span>{hint}</span>
          </div>
        </div>
      ) : null}
    </div>
  );
}
