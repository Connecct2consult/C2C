import { isUuid } from "@/lib/business";
import { apiBaseUrl } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/** A company file as a download, passed through from the API, which checks every time that this
 *  person may see it and records the download. There is no link that works without signing in. */
export async function GET(_request: Request, { params }: RouteContext<"/app/orgs/[orgId]/files/[fileId]/download">) {
  const { orgId, fileId } = await params;
  if (!isUuid(orgId) || !isUuid(fileId)) return new Response("Not found", { status: 404 });

  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) return new Response("Not signed in", { status: 401 });

  let upstream: Response;
  try {
    upstream = await fetch(`${apiBaseUrl()}/v1/orgs/${orgId}/files/${fileId}/content`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    return new Response("The download is not available right now. Please try again.", { status: 502 });
  }
  if (upstream.status >= 500) return new Response("The download is not available right now. Please try again.", { status: 502 });
  if (!upstream.ok || !upstream.body) return new Response("Not found", { status: upstream.status === 401 ? 401 : 404 });
  const headers = new Headers({ "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": "attachment" });
  for (const name of ["Content-Type", "Content-Disposition", "Content-Length"]) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(upstream.body, { headers });
}
