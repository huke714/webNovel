export type WorkbenchPane =
  | "health"
  | "diagnosis"
  | "continuity"
  | "foreshadow"
  | "narrative"
  | "context";

const PANE_VALUES = new Set<WorkbenchPane>([
  "health",
  "diagnosis",
  "continuity",
  "foreshadow",
  "narrative",
  "context",
]);

export function paneFromSearchParam(value: string | null): WorkbenchPane | null {
  if (!value) return null;
  if (value === "diagnosis" || value === "continuity") return "health";
  return PANE_VALUES.has(value as WorkbenchPane) ? (value as WorkbenchPane) : null;
}

export function writingPagePath(bookId: string, pane?: WorkbenchPane, chapterId?: string) {
  const params = new URLSearchParams();
  if (pane) params.set("pane", pane);
  if (chapterId) params.set("chapter", chapterId);
  const qs = params.toString();
  return qs ? `/books/${bookId}?${qs}` : `/books/${bookId}`;
}

export function chapterIdFromSearchParam(value: string | null): string | null {
  const id = value?.trim();
  return id || null;
}

export function isWritingPage(pathname: string, bookId: string) {
  const base = `/books/${bookId}`;
  return pathname === base || pathname === `${base}/`;
}

export function isBookSubPage(pathname: string, bookId: string) {
  const prefix = `/books/${bookId}/`;
  if (!pathname.startsWith(prefix)) return false;
  const rest = pathname.slice(prefix.length);
  return Boolean(rest && !rest.includes("/", 1));
}
