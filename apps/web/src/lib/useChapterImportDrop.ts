"use client";

import { useCallback, useRef, useState, type DragEvent } from "react";
import type { ImportMode } from "@/components/shared/ImportMenu";
import { hasFileDrag, pickImportableFile } from "@/lib/chapterImportFile";

type ConfirmFn = (options: {
  title?: string;
  message: string;
  confirmText?: string;
  tone?: "default" | "danger";
}) => Promise<boolean>;

type Options = {
  chapterCount: number;
  mode: ImportMode;
  disabled?: boolean;
  onImport: (file: File, mode: ImportMode) => void | Promise<void>;
  confirm?: ConfirmFn;
};

export function useChapterImportDrop({ chapterCount, mode, disabled, onImport, confirm }: Options) {
  const [dragActive, setDragActive] = useState(false);
  const depthRef = useRef(0);

  const importFile = useCallback(
    async (file: File) => {
      if (disabled) return;
      if (mode === "replace" && chapterCount > 0 && confirm) {
        const ok = await confirm({
          title: "替换全部章节",
          message: `将删除当前 ${chapterCount} 章并导入《${file.name}》，此操作不可恢复。`,
          confirmText: "确认替换",
          tone: "danger",
        });
        if (!ok) return;
      }
      await onImport(file, mode);
    },
    [chapterCount, confirm, disabled, mode, onImport]
  );

  const resetDrag = useCallback(() => {
    depthRef.current = 0;
    setDragActive(false);
  }, []);

  const onDragEnter = useCallback(
    (event: DragEvent) => {
      if (disabled || !hasFileDrag(event.dataTransfer)) return;
      event.preventDefault();
      depthRef.current += 1;
      setDragActive(true);
    },
    [disabled]
  );

  const onDragOver = useCallback(
    (event: DragEvent) => {
      if (disabled || !hasFileDrag(event.dataTransfer)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
      setDragActive(true);
    },
    [disabled]
  );

  const onDragLeave = useCallback((event: DragEvent) => {
    if (!hasFileDrag(event.dataTransfer)) return;
    event.preventDefault();
    depthRef.current = Math.max(0, depthRef.current - 1);
    if (depthRef.current === 0) setDragActive(false);
  }, []);

  const onDrop = useCallback(
    (event: DragEvent) => {
      if (disabled || !hasFileDrag(event.dataTransfer)) return;
      event.preventDefault();
      resetDrag();
      const file = pickImportableFile(event.dataTransfer.files);
      if (!file) return;
      void importFile(file);
    },
    [disabled, importFile, resetDrag]
  );

  return {
    dragActive,
    importFile,
    resetDrag,
    dropHandlers: {
      onDragEnter,
      onDragOver,
      onDragLeave,
      onDrop,
    },
  };
}
