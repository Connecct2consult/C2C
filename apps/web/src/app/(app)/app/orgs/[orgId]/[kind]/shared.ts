import "server-only";
import { notFound } from "next/navigation";
import { ApiError, apiRead } from "@/lib/api";
import { type AnyRecord, type FieldDef, KINDS, type RecordPage, isKind, isUuid, recordTitle } from "@/lib/business";
import { uiPermissions } from "@/lib/navigation";
import type { Me } from "@/lib/types";
import type { LinkOption } from "./record-form";

/** Checks the address and returns what the person may do here (display only; the API decides). */
export async function pageContext(orgId: string, kind: string) {
  if (!isUuid(orgId) || !isKind(kind)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("business.read")) notFound();
  return { kind, perms, orgName: membership.org_name };
}

/** API call that turns "not there / not yours / bad id" into the not-found page. */
export async function apiOrNotFound<T>(path: string): Promise<T> {
  try {
    return await apiRead<T>(path);
  } catch (e) {
    if (e instanceof ApiError && [403, 404, 422].includes(e.status)) notFound();
    throw e;
  }
}

/** Choices for link fields (e.g. which client a project is for): the organisation's records. */
export async function linkOptions(orgId: string, fields: readonly FieldDef[]): Promise<Record<string, LinkOption[]>> {
  const out: Record<string, LinkOption[]> = {};
  for (const f of fields) {
    if (f.type !== "link" || !f.link) continue;
    const page = await apiRead<RecordPage>(`/v1/orgs/${orgId}/${KINDS[f.link].api}?limit=200`);
    out[f.name] = page.items
      .map((r: AnyRecord) => ({ id: r.id, label: recordTitle(f.link!, r) }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }
  return out;
}
