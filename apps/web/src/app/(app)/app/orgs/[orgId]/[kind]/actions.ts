"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isKind, isUuid, kindDef, parseRecordForm } from "@/lib/business";

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

async function invalid(): Promise<FormState> {
  return { error: (await getTranslations("common"))("invalidRequest") };
}

/** Creates (recordId null) or updates a business record. The API checks permission and organisation. */
export async function saveRecord(
  orgId: string,
  kind: string,
  recordId: string | null,
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  if (!isUuid(orgId) || !isKind(kind) || (recordId !== null && !isUuid(recordId))) return invalid();
  const { payload, fieldErrors } = parseRecordForm(kind, formData, recordId ? "update" : "create");
  const t = await getTranslations("business");
  if (Object.keys(fieldErrors).length > 0) {
    return {
      error: t("errors.fix"),
      fieldErrors: Object.fromEntries(Object.entries(fieldErrors).map(([k, code]) => [k, t(`errors.${code}`)])),
    };
  }
  const base = `/v1/orgs/${orgId}/${kindDef(kind).api}`;
  try {
    if (recordId) await api(`${base}/${recordId}`, { method: "PATCH", body: JSON.stringify(payload) });
    else await api(base, { method: "POST", body: JSON.stringify(payload) });
  } catch (e) {
    if (e instanceof ApiError && e.code === "invalid_dates") return { fieldErrors: { due_date: t("errors.dueBeforeStart") } };
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/${kind}`, "layout");
  if (!recordId) redirect(`/app/orgs/${orgId}/${kind}`);
  return { message: t("ui.saved") };
}

export async function deleteRecord(orgId: string, kind: string, recordId: string): Promise<FormState> {
  if (!isUuid(orgId) || !isKind(kind) || !isUuid(recordId)) return invalid();
  try {
    await api(`/v1/orgs/${orgId}/${kindDef(kind).api}/${recordId}`, { method: "DELETE" });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/${kind}`, "layout");
  redirect(`/app/orgs/${orgId}/${kind}`);
}
