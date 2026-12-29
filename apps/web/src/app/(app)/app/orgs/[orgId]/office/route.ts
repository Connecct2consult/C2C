import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import type { Snapshot } from "@/lib/office/real";

/** The live office, read again by the page while it is open. The browser never sees the access
 *  token: this server adds it. The API returns only what the signed-in person may see. */
export async function GET(_request: Request, { params }: RouteContext<"/app/orgs/[orgId]/office">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) return new Response("Not found", { status: 404 });
  try {
    return Response.json(await api<Snapshot>(`/v1/orgs/${orgId}/office`), { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    return new Response("Not available", { status: e instanceof ApiError ? e.status : 502 });
  }
}
