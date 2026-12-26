import "server-only";
import { notFound } from "next/navigation";
import { ApiError, apiRead } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { uiPermissions } from "@/lib/navigation";
import type { Me } from "@/lib/types";
import type { LinkOption } from "./record-form";

/** Checks the address and returns what the person may do here (display only; the API decides). */
export async function financeContext(orgId: string) {
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("finance.records.read")) notFound();
  return { perms, canWrite: perms.has("finance.records.write") };
}

/** API call that turns "not there / not yours / not allowed / bad id" into the not-found page. */
export async function apiOrNotFound<T>(path: string): Promise<T> {
  try {
    return await apiRead<T>(path);
  } catch (e) {
    if (e instanceof ApiError && [403, 404, 422].includes(e.status)) notFound();
    throw e;
  }
}

type Named = { items: { id: string; name: string }[] };

/** Clients and projects a record may be linked to (only when the person may see them). */
export async function linkChoices(
  orgId: string,
  perms: ReadonlySet<string>,
): Promise<{ clients: LinkOption[]; projects: LinkOption[] }> {
  if (!perms.has("business.read")) return { clients: [], projects: [] };
  const [clients, projects] = await Promise.all([
    apiRead<Named>(`/v1/orgs/${orgId}/clients?limit=200`),
    apiRead<Named>(`/v1/orgs/${orgId}/projects?limit=200`),
  ]);
  const options = (page: Named) =>
    page.items.map((r) => ({ id: r.id, label: r.name })).sort((a, b) => a.label.localeCompare(b.label));
  return { clients: options(clients), projects: options(projects) };
}
