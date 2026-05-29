"use client";

import { useState } from "react";
import type { Chapter } from "@webnovel/shared";
import { useActionFeedback } from "@/components/ActionStatus";
import { NarrativeStatePanel } from "@/components/NarrativeStatePanel";

type Props = {
  bookId: string;
  activeChapter: Chapter | null;
  disabled?: boolean;
};

/** Slide-over pane: narrative engine overview for the active chapter. */
export function NarrativePane({ bookId, activeChapter, disabled }: Props) {
  const action = useActionFeedback();
  const [activeBtn, setActiveBtn] = useState<string | null>(null);

  const runBtn = async (
    key: string,
    loadingMessage: string,
    fn: () => Promise<string | void>,
    successMessage?: string
  ) => {
    setActiveBtn(key);
    try {
      return await action.run(loadingMessage, fn, successMessage);
    } finally {
      setActiveBtn(null);
    }
  };

  return (
    <div className="pane-stack">
      <NarrativeStatePanel
        bookId={bookId}
        activeChapter={activeChapter}
        disabled={disabled || action.status?.phase === "loading"}
        activeBtn={activeBtn}
        runBtn={runBtn}
      />
    </div>
  );
}
