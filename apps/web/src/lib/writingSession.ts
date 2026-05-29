const KEY_PREFIX = "webnovel-writing-chapter:";

export function storeWritingChapter(bookId: string, chapterId: string) {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(`${KEY_PREFIX}${bookId}`, chapterId);
  } catch {
    /* ignore */
  }
}

export function readStoredWritingChapter(bookId: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return localStorage.getItem(`${KEY_PREFIX}${bookId}`);
  } catch {
    return null;
  }
}
