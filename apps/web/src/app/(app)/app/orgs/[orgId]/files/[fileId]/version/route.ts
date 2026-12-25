import { isUuid } from "@/lib/business";
import { apiBaseUrl } from "@/lib/env";
import { MAX_FILE_BYTES } from "@/lib/files";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const refuse = (code: string, status: number) => Response.json({ code }, { status });

/** A new version of one file, passed straight through to the API, which checks everything (same
 *  name and type, virus scan, space). The browser never sees the access token: this server adds it. */
export async function PUT(request: Request, { params }: RouteContext<"/app/orgs/[orgId]/files/[fileId]/version">) {
  // Our own pages only. Browsers set this header themselves.
  if (request.headers.get("sec-fetch-site") !== "same-origin") return refuse("unknown", 403);
  const { orgId, fileId } = await params;
  if (!isUuid(orgId) || !isUuid(fileId) || !request.body) return refuse("unknown", 400);
  if (Number(request.headers.get("content-length") ?? 0) > MAX_FILE_BYTES) return refuse("file_too_large", 413);

  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) return refuse("unknown", 401);

  try {
    const upstream = await fetch(`${apiBaseUrl()}/v1/orgs/${orgId}/files/${fileId}/content`, {
      method: "PUT",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" },
      body: request.body,
      cache: "no-store",
      duplex: "half", // needed to pass a body on while it is still arriving
    } as RequestInit);
    if (upstream.ok) return new Response(null, { status: 204 });
    const body = (await upstream.json().catch(() => null)) as { error?: { code?: string } } | null;
    return refuse(body?.error?.code ?? "unknown", upstream.status);
  } catch {
    return refuse("unknown", 502);
  }
}
