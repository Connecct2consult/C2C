import "server-only";
import { apiBaseUrl } from "@/lib/env";
import { parseApiError } from "@/lib/api-error";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly requestId?: string,
  ) {
    super(message);
  }
}

/** Calls the FastAPI backend with the signed-in user's Supabase access token. */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new ApiError(401, "unauthorized", "Not signed in");

  const res = await fetch(`${apiBaseUrl()}${path}`, {
    ...init,
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...init.headers, Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    const e = parseApiError(res.status, await res.text());
    throw new ApiError(e.status, e.code, e.message, e.requestId);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}
