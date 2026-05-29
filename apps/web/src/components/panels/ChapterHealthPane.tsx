"use client";

import { useState } from "react";
import { NovelDiagnosisPanel } from "@/components/diagnosis/NovelDiagnosisPanel";
import { ContinuityPanel } from "@/components/continuity/ContinuityPanel";

type Tab = "diagnosis" | "continuity";

type Props = {
  bookId: string;
  chapterId: string;
  content: string;
  initialDiagnosis?: import("@webnovel/shared").DiagnosisReportOut | null;
  onHighlightIssue?: (message: string) => void;
  onApplyFix?: (content: string) => void;
};

/** Unified chapter health: diagnosis + continuity in one pane. */
export function ChapterHealthPane({
  bookId,
  chapterId,
  content,
  initialDiagnosis,
  onHighlightIssue,
  onApplyFix,
}: Props) {
  const [tab, setTab] = useState<Tab>("diagnosis");

  return (
    <div className="health-pane">
      <div className="health-pane__tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "diagnosis"}
          className={`health-pane__tab${tab === "diagnosis" ? " health-pane__tab--active" : ""}`}
          onClick={() => setTab("diagnosis")}
        >
          诊断
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "continuity"}
          className={`health-pane__tab${tab === "continuity" ? " health-pane__tab--active" : ""}`}
          onClick={() => setTab("continuity")}
        >
          一致性
        </button>
      </div>
      <div className="health-pane__body" role="tabpanel">
        {tab === "diagnosis" ? (
          <NovelDiagnosisPanel
            chapterId={chapterId}
            content={content}
            onSelectIssue={(message) => onHighlightIssue?.(message)}
            onApplySuggestion={(text) => {
              onHighlightIssue?.(text.slice(0, 80));
              onApplyFix?.(text);
            }}
          />
        ) : (
          <ContinuityPanel bookId={bookId} chapterId={chapterId} content={content} />
        )}
      </div>
    </div>
  );
}
