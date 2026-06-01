"use client";

import useSWR from "swr";
import type { Book, Chapter, Foreshadowing } from "@webnovel/shared";
import type { OutlinePlan } from "@/components/OutlinePlanPanel";
import { LITE_CHAPTERS_QUERY } from "@/lib/chapterContent";
import { swrFetcher } from "@/lib/swrFetcher";

export function useBookWorkspace(bookId: string | undefined, enabled: boolean) {
  const bookKey = enabled && bookId ? `/books/${bookId}` : null;
  const chaptersKey = enabled && bookId ? `/books/${bookId}/chapters?${LITE_CHAPTERS_QUERY}` : null;
  const foreshadowKey = enabled && bookId ? `/books/${bookId}/foreshadowing` : null;
  const planKey = enabled && bookId ? `/books/${bookId}/outline/plan` : null;

  const bookSwr = useSWR<Book>(bookKey, swrFetcher);
  const chaptersSwr = useSWR<Chapter[]>(chaptersKey, swrFetcher);
  const foreshadowSwr = useSWR<Foreshadowing[]>(foreshadowKey, swrFetcher);
  const planSwr = useSWR<OutlinePlan | null>(planKey, async (path: string) => {
    try {
      return await swrFetcher<OutlinePlan | null>(path);
    } catch {
      return null;
    }
  });

  const refreshAll = async () => {
    await Promise.all([
      bookSwr.mutate(),
      chaptersSwr.mutate(),
      foreshadowSwr.mutate(),
      planSwr.mutate(),
    ]);
  };

  const loading =
    !bookSwr.data &&
    !bookSwr.error &&
    (bookSwr.isLoading || chaptersSwr.isLoading || foreshadowSwr.isLoading);

  return {
    book: bookSwr.data ?? null,
    chapters: chaptersSwr.data ?? [],
    foreshadowings: foreshadowSwr.data ?? [],
    outlinePlan: planSwr.data ?? null,
    loading,
    error: bookSwr.error,
    setBook: bookSwr.mutate,
    setChapters: chaptersSwr.mutate,
    setForeshadowings: foreshadowSwr.mutate,
    setOutlinePlan: planSwr.mutate,
    refreshAll,
  };
}
