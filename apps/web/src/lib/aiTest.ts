import { api } from "@/lib/api";

export type AiTestResult = {
  ok: boolean;
  provider: string;
  model: string;
  reply: string;
  error: string;
};

export function formatAiTestResult(r: AiTestResult, providerName?: string): string {
  const label = providerName || r.provider;
  if (r.ok) {
    return `${label} 连接成功（${r.model}）：${r.reply}`;
  }
  return `${label} 连接失败：${r.error || "未知错误"}`;
}

export async function testAiProvider(
  providerId: string,
  options?: { apiKey?: string; prompt?: string }
): Promise<AiTestResult> {
  const payload: Record<string, string> = {
    provider: providerId,
    prompt: options?.prompt ?? "用一句话回复：AI已连接",
  };
  if (options?.apiKey?.trim()) {
    payload.api_key = options.apiKey.trim();
  }
  return api.post<AiTestResult>("/ai/test", payload);
}
