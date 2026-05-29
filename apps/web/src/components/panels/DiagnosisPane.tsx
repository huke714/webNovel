"use client";

import { NovelDiagnosisPanel } from "@/components/diagnosis/NovelDiagnosisPanel";

type Props = {
  chapterId: string;
  content: string;
  onApplySuggestion?: (text: string) => void;
  onHighlightIssue?: (message: string) => void;
};

/** Slide-over pane: unified chapter diagnosis (extracted from writing context). */
export function DiagnosisPane({ chapterId, content, onApplySuggestion, onHighlightIssue }: Props) {
  return (
    <div className="pane-stack">
      <NovelDiagnosisPanel
        chapterId={chapterId}
        content={content}
        onSelectIssue={(message) => onHighlightIssue?.(message)}
        onApplySuggestion={(text) => {
          onHighlightIssue?.(text.slice(0, 80));
          onApplySuggestion?.(text);
        }}
      />
    </div>
  );
}
