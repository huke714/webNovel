"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import type { ImportMode } from "@/components/shared/ImportMenu";

export type ChapterImportResult = {
  message: string;
  imported: number;
  skipped: number;
  mode: string;
  chapter_ids: string[];
};

type ActionRunner = (
  loadingMessage: string,
  fn: () => Promise<string | void>,
  successMessage?: string
) => Promise<boolean | string | void>;

type Options = {
  bookId: string;
  onImported?: () => void | Promise<void>;
  run: ActionRunner;
};

export function useBookChapterImport({ bookId, onImported, run }: Options) {
  const [importBtn, setImportBtn] = useState<string | null>(null);

  const importChapters = useCallback(
    async (file: File, mode: ImportMode) => {
      setImportBtn("import-chapters");
      try {
        await run(
          `正在导入《${file.name}》…`,
          async () => {
            const form = new FormData();
            form.append("file", file);
            const result = await api.uploadForm<ChapterImportResult>(
              `/books/${bookId}/import-chapters?mode=${mode}`,
              form
            );
            await onImported?.();
            return result.message || `已导入 ${result.imported} 章`;
          },
          undefined
        );
      } finally {
        setImportBtn(null);
      }
    },
    [bookId, onImported, run]
  );

  return { importBtn, importChapters };
}
