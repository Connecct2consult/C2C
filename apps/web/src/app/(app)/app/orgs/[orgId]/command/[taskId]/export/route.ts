import { apiBaseUrl } from "@/lib/env";
import { isUuid } from "@/lib/business";
import { isExportFormat } from "@/lib/tasks";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/** A finished answer as a PDF, Word or Excel file (E6-6), passed through from the API. The browser
 *  never sees the access token: this server adds it. The API checks that the signed-in person
 *  may see the request (only its creator) and records the download. */
export async function GET(request: Request, { params }: RouteContext<"/app/orgs/[orgId]/command/[taskId]/export">) {
  const { orgId, taskId } = await params;
  const format = new URL(request.url).searchParams.get("format");
  if (!isUuid(orgId) || !isUuid(taskId) || !isExportFormat(format)) return new Response("Not found", { status: 404 });

  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) return new Response("Not signed in", { status: 401 });

  let upstream: Response;
  try {
    upstream = await fetch(`${apiBaseUrl()}/v1/orgs/${orgId}/tasks/${taskId}/export?format=${format}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    return new Response("The download is not available right now. Please try again.", { status: 502 });
  }
  if (!upstream.ok || !upstream.body) {
    return new Response("This answer cannot be downloaded.", { status: upstream.status === 401 ? 401 : 404 });
  }
  const headers = new Headers({ "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" });
  for (const name of ["Content-Type", "Content-Disposition", "Content-Length"]) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(upstream.body, { headers });
}
