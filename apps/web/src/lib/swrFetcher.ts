import { api } from "@/lib/api";

/** SWR fetcher keyed by API path (same as `api.get`). */
export function swrFetcher<T>(path: string): Promise<T> {
  return api.get<T>(path);
}
