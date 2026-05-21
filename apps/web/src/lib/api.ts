import type { Chapter, ChapterGenerateResult, ChapterUpdateOut } from "@webnovel/shared";

// 浏览器走 Next 同源代理 /api，避免 CORS；也可设 NEXT_PUBLIC_API_URL 直连后端
const API_BASE =
  typeof window !== "undefined"
    ? process.env.NEXT_PUBLIC_API_URL || "/api"
    : process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

function errorFromResponse(status: number, statusText: string, bodyText: string): Error {
  const text = bodyText.trim();
  if (text.startsWith("{") || text.startsWith("[")) {
    try {
      const body = JSON.parse(text) as { detail?: string | { msg: string }[] };
      if (typeof body.detail === "string") return new Error(body.detail);
      if (Array.isArray(body.detail)) {
        return new Error(body.detail.map((d) => d.msg).join("; "));
      }
    } catch {
      /* 非 JSON 或格式不符，使用原始文本 */
    }
  }
  if (text) return new Error(text);
  return new Error(statusText || `请求失败 (${status})`);
}

const LONG_RUNNING_MS = 900_000;

const CHAPTER_PATCH_RE = /\/chapters\/[0-9a-f-]{36}$/i;

function isLongRunningPath(path: string): boolean {
  return (
    CHAPTER_PATCH_RE.test(path.split("?")[0]) ||
    path.includes("/consistency-fix") ||
    path.includes("/consistency-check") ||
    path.includes("/diagnosis/") ||
    path.includes("/pace-fix") ||
    path.includes("/pace-check") ||
    path.includes("/generate") ||
    path.includes("/outline/") ||
    path.includes("/outline/revise") ||
    path.includes("/outline/plan") ||
    path.includes("/outline/sync-from-content") ||
    path.includes("/narrative-logic/") ||
    path.includes("/peer-review") ||
    path.includes("/character-graph")
  );
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    signal:
      options.signal ??
      (typeof AbortSignal.timeout === "function" && isLongRunningPath(path)
        ? AbortSignal.timeout(LONG_RUNNING_MS)
        : undefined),
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
  });
  if (!res.ok) {
    const errText = await res.text();
    throw errorFromResponse(res.status, res.statusText, errText);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

function parseContentDispositionFilename(header: string | null): string | null {
  if (!header) return null;
  const star = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (star?.[1]) {
    try {
      return decodeURIComponent(star[1].trim());
    } catch {
      /* ignore */
    }
  }
  const plain = /filename="([^"]+)"/i.exec(header);
  return plain?.[1]?.trim() || null;
}

/** GET 下载文件（如章节导出） */
export async function apiDownload(
  path: string,
  fallbackFilename = "export.txt"
): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, { method: "GET" });
  if (!res.ok) {
    const errText = await res.text();
    throw errorFromResponse(res.status, res.statusText, errText);
  }
  const blob = await res.blob();
  const filename =
    parseContentDispositionFilename(res.headers.get("Content-Disposition")) || fallbackFilename;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  download: apiDownload,
  post: <T>(path: string, body?: unknown, init?: RequestInit) =>
    request<T>(path, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
      ...init,
    }),
  patch: <T>(path: string, body: unknown, query?: Record<string, string | boolean>) => {
    const qs =
      query && Object.keys(query).length
        ? `?${new URLSearchParams(
            Object.fromEntries(Object.entries(query).map(([k, v]) => [k, String(v)]))
          )}`
        : "";
    return request<T>(`${path}${qs}`, { method: "PATCH", body: JSON.stringify(body) });
  },
  put: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body) }),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

/** PATCH 章节；返回解包后的 chapter（兼容 ChapterUpdateOut 响应）。 */
export async function patchChapter(
  chapterId: string,
  body: Record<string, unknown>,
  query?: Record<string, string | boolean>
): Promise<Chapter> {
  const res = await api.patch<ChapterUpdateOut>(`/chapters/${chapterId}`, body, query);
  return res.chapter;
}

export async function patchChapterWithMeta(
  chapterId: string,
  body: Record<string, unknown>,
  query?: Record<string, string | boolean>
): Promise<ChapterUpdateOut> {
  return api.patch<ChapterUpdateOut>(`/chapters/${chapterId}`, body, query);
}

export type StreamChapterCallbacks = {
  onToken: (token: string) => void;
  onDone: (data: Partial<ChapterGenerateResult>) => void;
  onError: (msg: string) => void;
  onAbort?: () => void;
};

function streamChapterPost(
  chapterId: string,
  action: "generate" | "regenerate",
  body: Record<string, unknown>,
  callbacks: StreamChapterCallbacks
): () => void {
  const { onToken, onDone, onError, onAbort } = callbacks;
  const controller = new AbortController();
  const url = `${API_BASE}/chapters/${chapterId}/${action}`;

  void (async () => {
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ ...body, stream: true }),
        signal: controller.signal,
        cache: "no-store",
      });
      if (!res.ok || !res.body) {
        const errText = await res.text();
        onError(errorFromResponse(res.status, res.statusText, errText).message);
        return;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        let event = "";
        for (const line of lines) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) {
            const data = line.slice(5).trim();
            try {
              const parsed = JSON.parse(data) as Partial<ChapterGenerateResult> & {
                token?: string;
                message?: string;
              };
              if (event === "token") onToken(parsed.token || "");
              else if (event === "done") onDone(parsed);
              else if (event === "error") onError(parsed.message || data);
            } catch {
              if (event === "token") onToken(data);
            }
          }
        }
      }
    } catch (e) {
      if (controller.signal.aborted) {
        onAbort?.();
        return;
      }
      const msg = e instanceof Error ? e.message : "流式请求失败";
      onError(msg);
    }
  })();

  return () => controller.abort();
}

/** 流式生成章节；返回 abort 函数可随时中止 */
export function streamChapterGenerate(
  chapterId: string,
  body: Record<string, unknown>,
  callbacks: StreamChapterCallbacks
): () => void {
  return streamChapterPost(chapterId, "generate", body, callbacks);
}

/** 流式重新生成/修正章节 */
export function streamChapterRegenerate(
  chapterId: string,
  body: Record<string, unknown>,
  callbacks: StreamChapterCallbacks
): () => void {
  return streamChapterPost(chapterId, "regenerate", body, callbacks);
}
