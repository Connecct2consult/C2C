import { apiBaseUrl } from "@/lib/env";
import { isUuid } from "@/lib/business";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/** Live progress of one task, passed through from the API (Server-Sent Events). The browser never
 *  sees the access token: this server adds it, as for every other API call. The API checks that
 *  the signed-in person may see the task. */
export async function GET(request: Request, { params }: RouteContext<"/app/orgs/[orgId]/command/[taskId]/stream">) {
  const { orgId, taskId } = await params;
  if (!isUuid(orgId) || !isUuid(taskId)) return new Response("Not found", { status: 404 });

  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) return new Response("Not signed in", { status: 401 });

  const after = new URL(request.url).searchParams.get("after");
  const query = after && /^\d{1,18}$/.test(after) ? `?after=${after}` : "";
  const lastEventId = request.headers.get("last-event-id");
  const headers: Record<string, string> = { Authorization: `Bearer ${token}`, Accept: "text/event-stream" };
  if (lastEventId && /^\d{1,18}$/.test(lastEventId)) headers["Last-Event-ID"] = lastEventId;

  let upstream: Response;
  try {
    upstream = await fetch(`${apiBaseUrl()}/v1/orgs/${orgId}/tasks/${taskId}/stream${query}`, {
      headers,
      cache: "no-store",
      signal: request.signal, // the person left the page: stop reading from the API too
    });
  } catch {
    return new Response("Progress is not available right now", { status: 502 });
  }
  if (!upstream.ok || !upstream.body) {
    // 204 tells the browser not to keep reconnecting (e.g. the task is not theirs, or is gone).
    return new Response(null, { status: upstream.status === 401 ? 401 : 204 });
  }
  return new Response(upstream.body, {
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      "X-Accel-Buffering": "no",
    },
  });
}
