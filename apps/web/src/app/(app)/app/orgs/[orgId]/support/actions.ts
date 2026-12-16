"use server";

import { revalidatePath } from "next/cache";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";

const HOURS = new Set(["1", "8", "24", "72", "168"]);

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

/** An owner or admin lets C2C support read the organisation's records for a while. */
export async function openSupportAccess(orgId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  const t = await getTranslations("support");
  if (!isUuid(orgId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const reason = String(formData.get("reason") ?? "").trim();
  const hours = String(formData.get("hours") ?? "");
  const fieldErrors: Record<string, string> = {};
  if (reason.length < 5 || reason.length > 500) fieldErrors.reason = t("errors.reason");
  if (!HOURS.has(hours)) fieldErrors.hours = t("errors.hours");
  if (Object.keys(fieldErrors).length) return { fieldErrors };
  try {
    await api(`/v1/orgs/${orgId}/support/grants`, {
      method: "POST",
      body: JSON.stringify({ reason, hours: Number(hours) }),
    });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/support`);
  return { message: t("opened") };
}

export async function endSupportAccess(orgId: string, grantId: string): Promise<void> {
  if (!isUuid(orgId) || !isUuid(grantId)) return;
  try {
    await api(`/v1/orgs/${orgId}/support/grants/${grantId}/end`, { method: "POST" });
  } catch (e) {
    // Already ended (409): the page shows the current state either way.
    if (!(e instanceof ApiError && e.status === 409)) throw e;
  }
  revalidatePath(`/app/orgs/${orgId}/support`);
}
