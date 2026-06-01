import axios, { AxiosError, type AxiosRequestConfig, type RawAxiosRequestHeaders } from "axios";
import type { Chapter, ChapterGenerateResult, ChapterUpdateOut } from "@webnovel/shared";
import {
  clearStoredAuth,
  emitAuthChanged,
  getStoredAccessToken,
  persistAuth,
  type AuthResponse,
} from "@/lib/auth";
import { isRetryableError, withExponentialBackoff } from "@/lib/retry";

// 浏览器走 Next 同源代理 /api，避免 CORS；也可设 NEXT_PUBLIC_API_URL 直连后端
const API_BASE =
  typeof window !== "undefined"
    ? process.env.NEXT_PUBLIC_API_URL || "/api"
    : process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:4441";

export class ApiError extends Error {
  status: number;
  detail: unknown;
  type = "";
  issues: unknown[] = [];

  constructor(message: string, status: number, detail: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    if (detail && typeof detail === "object") {
      const data = detail as { type?: string; issues?: unknown[] };
      this.type = data.type || "";
      this.issues = Array.isArray(data.issues) ? data.issues : [];
    }
  }
}

function errorFromPayload(status: number, statusText: string, payload: unknown): Error {
  if (typeof payload === "string") {
    const text = payload.trim();
    if (text.startsWith("{") || text.startsWith("[")) {
      try {
        return errorFromPayload(status, statusText, JSON.parse(text));
      } catch {
        /* 非 JSON 或格式不符，使用原始文本 */
      }
    }
    if (text) return new Error(text);
  }
  if (payload && typeof payload === "object") {
    const body = payload as { detail?: string | { msg: string }[] | { message?: string; type?: string; issues?: unknown[] } };
    if (typeof body.detail === "string") return new Error(body.detail);
    if (Array.isArray(body.detail)) {
      return new Error(body.detail.map((d) => d.msg).join("; "));
    }
    if (body.detail && typeof body.detail === "object") {
      return new ApiError(body.detail.message || statusText || `请求失败 (${status})`, status, body.detail);
    }
  }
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
    path.includes("/narrative-state") ||
    path.includes("/scene-plan") ||
    path.includes("/beat-plan") ||
    path.includes("/consistency-gate") ||
    path.includes("/state-mutation") ||
    path.includes("/import-chapters") ||
    path.includes("/peer-review") ||
    path.includes("/character-graph")
  );
}

type RetriableAxiosConfig = AxiosRequestConfig & {
  _retry?: boolean;
  skipAuthRefresh?: boolean;
};

export const http = axios.create({
  baseURL: API_BASE,
  withCredentials: true,
});

function isAuthEndpoint(url = ""): boolean {
  return /\/auth\/(login|register|refresh|logout|me)$/.test(url.split("?")[0]);
}

function redirectToLogin() {
  if (typeof window === "undefined") return;
  const { pathname, search } = window.location;
  if (pathname === "/login") return;
  const next = encodeURIComponent(`${pathname}${search}`);
  window.location.assign(`/login?next=${next}`);
}

let refreshPromise: Promise<AuthResponse> | null = null;

async function refreshAccessToken(): Promise<AuthResponse> {
  if (!refreshPromise) {
    refreshPromise = http
      .post<AuthResponse>("/auth/refresh", undefined, { skipAuthRefresh: true } as RetriableAxiosConfig)
      .then((res) => {
        persistAuth(res.data.access_token, res.data.user);
        emitAuthChanged(res.data.user);
        return res.data;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

http.interceptors.request.use((config) => {
  const token = getStoredAccessToken();
  if (token) {
    config.headers = config.headers ?? {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

http.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as RetriableAxiosConfig | undefined;
    if (
      typeof window === "undefined" ||
      !original ||
      original.skipAuthRefresh ||
      original._retry ||
      error.response?.status !== 401 ||
      isAuthEndpoint(original.url)
    ) {
      return Promise.reject(error);
    }

    original._retry = true;
    try {
      const refreshed = await refreshAccessToken();
      original.headers = original.headers ?? {};
      original.headers.Authorization = `Bearer ${refreshed.access_token}`;
      return http(original);
    } catch (refreshError) {
      clearStoredAuth();
      emitAuthChanged(null);
      redirectToLogin();
      return Promise.reject(refreshError);
    }
  }
);

async function requestOnce<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await http.request<T>({
    url: path,
    method: options.method || "GET",
    data: options.body,
    signal:
      options.signal ??
      (typeof AbortSignal.timeout === "function" && isLongRunningPath(path)
        ? AbortSignal.timeout(LONG_RUNNING_MS)
        : undefined),
    timeout: isLongRunningPath(path) ? LONG_RUNNING_MS : 0,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers as RawAxiosRequestHeaders | undefined),
    },
  });
  return res.data;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const canRetry = method === "GET" || method === "HEAD";
  try {
    if (!canRetry) return await requestOnce<T>(path, options);
    return await withExponentialBackoff(() => requestOnce<T>(path, options), { maxAttempts: 3 });
  } catch (e) {
    if (axios.isAxiosError(e)) {
      if (e.response) {
        const err = errorFromPayload(e.response.status, e.response.statusText, e.response.data);
        (err as Error & { status?: number }).status = e.response.status;
        throw err;
      }
      if (isRetryableError(e)) throw e;
    }
    throw e;
  }
}

async function readResponsePayload(data: unknown): Promise<unknown> {
  if (data instanceof Blob) {
    const text = await data.text();
    if (!text.trim()) return text;
    try {
      return JSON.parse(text) as unknown;
    } catch {
      return text;
    }
  }
  return data;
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
  let res;
  try {
    res = await http.get<Blob>(path, { responseType: "blob", timeout: isLongRunningPath(path) ? LONG_RUNNING_MS : 0 });
  } catch (e) {
    if (axios.isAxiosError(e) && e.response) {
      const payload = await readResponsePayload(e.response.data);
      throw errorFromPayload(e.response.status, e.response.statusText, payload);
    }
    throw e;
  }
  const blob = res.data;
  if (blob.type.includes("json")) {
    const payload = await readResponsePayload(blob);
    throw errorFromPayload(res.status, res.statusText, payload);
  }
  const filename =
    parseContentDispositionFilename(String(res.headers["content-disposition"] || "")) || fallbackFilename;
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

/** POST multipart/form-data（如章节导入） */
export async function apiUploadForm<T>(path: string, formData: FormData): Promise<T> {
  try {
    const res = await http.post<T>(path, formData, {
      timeout: LONG_RUNNING_MS,
    });
    return res.data;
  } catch (e) {
    if (axios.isAxiosError(e) && e.response) {
      const payload = await readResponsePayload(e.response.data);
      throw errorFromPayload(e.response.status, e.response.statusText, payload);
    }
    throw e;
  }
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  download: apiDownload,
  uploadForm: apiUploadForm,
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
      let res: Response | null = null;
      for (let attempt = 0; attempt < 2; attempt += 1) {
        const token = getStoredAccessToken();
        res = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
          body: JSON.stringify({ ...body, stream: true }),
          signal: controller.signal,
          cache: "no-store",
          credentials: "include",
        });
        if (res.status !== 401 || attempt === 1) break;
        await refreshAccessToken();
      }
      if (!res) return;
      if (!res.ok || !res.body) {
        const errText = await res.text();
        onError(errorFromPayload(res.status, res.statusText, errText).message);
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
