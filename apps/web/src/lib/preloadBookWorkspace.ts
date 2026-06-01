import { mutate } from "swr";
import { api } from "@/lib/api";
import type { Book, Chapter, Foreshadowing } from "@webnovel/shared";
import type { OutlinePlan } from "@/components/OutlinePlanPanel";
import { LITE_CHAPTERS_QUERY } from "@/lib/chapterContent";

const inflight = new Set<string>();

function workspaceKeys(bookId: string) {
  return {
    book: `/books/${bookId}`,
    chapters: `/books/${bookId}/chapters?${LITE_CHAPTERS_QUERY}`,
    foreshadowings: `/books/${bookId}/foreshadowing`,
    outlinePlan: `/books/${bookId}/outline/plan`,
  };
}

/** 悬停「继续写」时预热工作台数据，缩短进入写作页的等待时间。 */
export function preloadBookWorkspace(bookId: string) {
  if (!bookId || inflight.has(bookId)) return;
  inflight.add(bookId);

  const keys = workspaceKeys(bookId);
  void Promise.all([
    mutate(keys.book, api.get<Book>(keys.book), { revalidate: false }),
    mutate(keys.chapters, api.get<Chapter[]>(keys.chapters), { revalidate: false }),
    mutate(keys.foreshadowings, api.get<Foreshadowing[]>(keys.foreshadowings), { revalidate: false }),
    mutate(
      keys.outlinePlan,
      api.get<OutlinePlan | null>(keys.outlinePlan).catch(() => null),
      { revalidate: false }
    ),
  ]).finally(() => {
    inflight.delete(bookId);
  });
}
