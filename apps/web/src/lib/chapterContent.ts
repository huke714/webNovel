type ChapterContentFields = {
  content?: string | null;
  has_content?: boolean;
};

export function chapterHasContent(ch: ChapterContentFields): boolean {
  if (typeof ch.has_content === "boolean") return ch.has_content;
  return Boolean((ch.content || "").trim());
}

export function chapterNeedsContentHydration(ch: ChapterContentFields): boolean {
  return chapterHasContent(ch) && !(ch.content || "").trim();
}

export const LITE_CHAPTERS_QUERY = "omit_content=1";
