import "server-only";
import { cacheLife } from "next/cache";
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

type ReadResult = { data: unknown } | { error: { status: number; code: string; message: string; requestId?: string } };

/** "private": never stored on the server. Only lets the menu load a tab into this person's own browser
 *  memory ahead of the click, for three minutes; logging out or saving something clears it. */
async function readPrivate(path: string): Promise<ReadResult> {
  "use cache: private";
  cacheLife({ stale: 180 }); // seconds: a colleague's change can show up to this late
  try {
    return { data: await api<unknown>(path) };
  } catch (e) {
    // Error classes do not survive the cache boundary, so carry the fields and rebuild it outside.
    if (e instanceof ApiError) return { error: { status: e.status, code: e.code, message: e.message, requestId: e.requestId } };
    throw e;
  }
}

/** Like api(), for the READS of a company's menu pages, so the page can be loaded before the click.
 *  Not for staff pages: opening a customer's data there is recorded, and a preload is not a visit. */
export async function apiRead<T>(path: string): Promise<T> {
  const r = await readPrivate(path);
  if ("error" in r) throw new ApiError(r.error.status, r.error.code, r.error.message, r.error.requestId);
  return r.data as T;
}
