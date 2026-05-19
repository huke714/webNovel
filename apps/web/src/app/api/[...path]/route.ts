import { NextRequest, NextResponse } from "next/server";

/** 与 LLM 修订/生成类接口匹配，代理等待时间（毫秒） */
const PROXY_TIMEOUT_MS = 900_000;

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const API_ORIGIN = (
  process.env.INTERNAL_API_URL ||
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/api\/?$/, "") ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailers",
  "transfer-encoding",
  "upgrade",
  "host",
  "content-length",
]);

function formatProxyError(err: unknown): { detail: string; status: number } {
  const message = err instanceof Error ? err.message : "API 代理失败";
  const cause =
    err instanceof Error && err.cause instanceof Error
      ? err.cause.message
      : err instanceof Error && err.cause != null
        ? String(err.cause)
        : "";
  const combined = `${message} ${cause}`.toLowerCase();

  const isTimeout =
    combined.includes("timeout") ||
    combined.includes("aborted") ||
    (err instanceof Error && err.name === "TimeoutError");

  if (isTimeout) {
    return {
      detail: "请求超时：大纲/章节生成需调用 AI 并可能耗时数分钟，请稍后重试或检查 API Key",
      status: 504,
    };
  }
  if (combined.includes("econnrefused")) {
    return {
      detail: `无法连接后端 API（${API_ORIGIN}），请先启动 API 并访问 http://localhost:8000/health`,
      status: 502,
    };
  }
  if (message === "fetch failed" || combined.includes("econnreset") || combined.includes("socket")) {
    return {
      detail: `后端连接中断（${API_ORIGIN}）。请确认 API 进程未退出；长篇任务请保持 API 窗口打开，避免 reload 中断请求`,
      status: 502,
    };
  }
  return { detail: message, status: 502 };
}

async function proxyRequest(req: NextRequest, pathSegments: string[]) {
  const path = pathSegments.join("/");
  const target = `${API_ORIGIN}/${path}${req.nextUrl.search}`;

  const headers = new Headers();
  req.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) {
      headers.set(key, value);
    }
  });

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  let body: BodyInit | undefined;
  if (hasBody) {
    const buf = await req.arrayBuffer();
    if (buf.byteLength > 0) {
      body = buf;
      headers.set("content-length", String(buf.byteLength));
    }
  }

  try {
    const upstream = await fetch(target, {
      method: req.method,
      headers,
      body,
      signal: AbortSignal.timeout(PROXY_TIMEOUT_MS),
      cache: "no-store",
    });

    const responseHeaders = new Headers();
    upstream.headers.forEach((value, key) => {
      if (!HOP_BY_HOP.has(key.toLowerCase())) {
        responseHeaders.set(key, value);
      }
    });

    if (upstream.status === 204 || upstream.status === 205) {
      return new NextResponse(null, {
        status: upstream.status,
        headers: responseHeaders,
      });
    }

    return new NextResponse(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch (err) {
    const { detail, status } = formatProxyError(err);
    return NextResponse.json({ detail }, { status });
  }
}

type RouteCtx = { params: { path: string[] } };

export async function GET(req: NextRequest, ctx: RouteCtx) {
  return proxyRequest(req, ctx.params.path);
}

export async function POST(req: NextRequest, ctx: RouteCtx) {
  return proxyRequest(req, ctx.params.path);
}

export async function PUT(req: NextRequest, ctx: RouteCtx) {
  return proxyRequest(req, ctx.params.path);
}

export async function PATCH(req: NextRequest, ctx: RouteCtx) {
  return proxyRequest(req, ctx.params.path);
}

export async function DELETE(req: NextRequest, ctx: RouteCtx) {
  return proxyRequest(req, ctx.params.path);
}
