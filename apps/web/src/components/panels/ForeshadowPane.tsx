"use client";

import type { Chapter, Foreshadowing } from "@webnovel/shared";
import { ForeshadowingPanel } from "@/components/ForeshadowingPanel";
import { ChapterForeshadowPanel } from "@/components/ChapterForeshadowPanel";

type Props = {
  bookId: string;
  chapters: Chapter[];
  foreshadowings: Foreshadowing[];
  activeChapter?: Chapter | null;
  onChanged: () => void | Promise<void>;
  disabled?: boolean;
};

/** Slide-over pane: book-wide foreshadowing management + current chapter links. */
export function ForeshadowPane({
  bookId,
  chapters,
  foreshadowings,
  activeChapter,
  onChanged,
  disabled,
}: Props) {
  return (
    <div className="pane-stack">
      <ForeshadowingPanel
        bookId={bookId}
        chapters={chapters}
        foreshadowings={foreshadowings}
        onChanged={onChanged}
        disabled={disabled}
      />
      {activeChapter ? (
        <section className="pane-section">
          <p className="panel-kicker">本章关联</p>
          <ChapterForeshadowPanel chapter={activeChapter} chapters={chapters} foreshadowings={foreshadowings} />
        </section>
      ) : null}
    </div>
  );
}
