const RETRYABLE_STATUS = new Set([408, 429, 502, 503, 504]);

export function isRetryableError(error: unknown): boolean {
  if (!error || typeof error !== "object") return true;
  const status = (error as { status?: number; response?: { status?: number } }).status
    ?? (error as { response?: { status?: number } }).response?.status;
  if (typeof status === "number") return RETRYABLE_STATUS.has(status);
  const code = (error as { code?: string }).code;
  if (code === "ECONNABORTED" || code === "ERR_NETWORK") return true;
  const message = error instanceof Error ? error.message : String(error);
  return /network|timeout|fetch failed/i.test(message);
}

export async function withExponentialBackoff<T>(
  fn: () => Promise<T>,
  options: { maxAttempts?: number; baseMs?: number } = {}
): Promise<T> {
  const maxAttempts = options.maxAttempts ?? 3;
  const baseMs = options.baseMs ?? 400;
  let lastError: unknown;
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      return await fn();
    } catch (error) {
      lastError = error;
      if (attempt >= maxAttempts - 1 || !isRetryableError(error)) throw error;
      const delay = baseMs * 2 ** attempt;
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  }
  throw lastError;
}
