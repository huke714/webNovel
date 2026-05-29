"use client";

import { useCallback, useRef, useState } from "react";
import type { DiagnosisReportOut } from "@webnovel/shared";
import { api } from "@/lib/api";

export type ChapterHealthSummary = {
  issueCount: number;
  blockingCount: number;
  summary: string;
  diagnosis: DiagnosisReportOut | null;
};

export function useChapterHealth(chapterId: string | undefined, content: string) {
  const [health, setHealth] = useState<ChapterHealthSummary | null>(null);
  const [checking, setChecking] = useState(false);
  const lastRunRef = useRef<string>("");

  const runHealthCheck = useCallback(
    async (opts?: { silent?: boolean; openOnBlocking?: boolean }): Promise<{ summary: ChapterHealthSummary; openPane: boolean } | null> => {
      if (!chapterId || !content.trim()) {
        setHealth(null);
        return null;
      }
      const fingerprint = `${chapterId}:${content.length}:${content.slice(0, 64)}`;
      if (!opts?.silent && fingerprint === lastRunRef.current && health) {
        return { summary: health, openPane: false };
      }

      setChecking(true);
      try {
        const diag = await api.post<{
          summary: string;
          score: number;
          issues: { severity: string; message: string; suggestion?: string }[];
          metrics: Record<string, unknown>;
        }>(`/authoring/chapters/${chapterId}/diagnosis`);

        const blockingCount = diag.issues.filter((i) => i.severity === "error").length;
        const summary: ChapterHealthSummary = {
          issueCount: diag.issues.length,
          blockingCount,
          summary: diag.summary || "",
          diagnosis: {
            ...(diag as DiagnosisReportOut),
            chapter_id: chapterId,
            passed: diag.issues.length === 0,
            has_blocking: blockingCount > 0,
            version: "authoring",
            auto_fixed: false,
            repair_attempts: 0,
            content: null,
          } as DiagnosisReportOut,
        };
        lastRunRef.current = fingerprint;
        setHealth(summary);
        const openPane = Boolean(opts?.openOnBlocking && blockingCount > 0);
        return { summary, openPane };
      } catch {
        return null;
      } finally {
        setChecking(false);
      }
    },
    [chapterId, content, health]
  );

  const clearHealth = useCallback(() => {
    setHealth(null);
    lastRunRef.current = "";
  }, []);

  return { health, checking, runHealthCheck, clearHealth, setHealth };
}
