"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { ACTIVITY_KINDS, type Lead, parseLeadForm } from "@/lib/sales";

const BASE = "/v1/platform/sales";

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

async function invalid(): Promise<FormState> {
  return { error: (await getTranslations("common"))("invalidRequest") };
}

/** Adds (leadId null) or updates a lead. The API checks staff permission and two-factor sign-in. */
export async function saveLead(leadId: string | null, _prev: FormState, formData: FormData): Promise<FormState> {
  if (leadId !== null && !isUuid(leadId)) return invalid();
  const t = await getTranslations("sales");
  const { payload, fieldErrors } = parseLeadForm(formData, leadId ? "update" : "create");
  if (Object.keys(fieldErrors).length > 0) {
    return {
      error: t("errors.fix"),
      fieldErrors: Object.fromEntries(Object.entries(fieldErrors).map(([k, code]) => [k, t(`errors.${code}`)])),
    };
  }
  let saved: Lead;
  try {
    saved = leadId
      ? await api<Lead>(`${BASE}/leads/${leadId}`, { method: "PATCH", body: JSON.stringify(payload) })
      : await api<Lead>(`${BASE}/leads`, { method: "POST", body: JSON.stringify(payload) });
  } catch (e) {
    if (e instanceof ApiError && e.code === "currency_required")
      return { fieldErrors: { currency: t("errors.currencyNeeded") } };
    return { error: await apiMessage(e) };
  }
  revalidatePath("/app/platform", "layout");
  if (!leadId) redirect(`/app/platform/sales/${saved.id}`);
  return { message: t("saved") };
}

export async function deleteLead(leadId: string): Promise<FormState> {
  if (!isUuid(leadId)) return invalid();
  try {
    await api(`${BASE}/leads/${leadId}`, { method: "DELETE" });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath("/app/platform", "layout");
  redirect("/app/platform/sales");
}

export async function logActivity(leadId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(leadId)) return invalid();
  const t = await getTranslations("sales");
  const kind = String(formData.get("kind") ?? "");
  const summary = String(formData.get("summary") ?? "").trim();
  const when = String(formData.get("happened_at") ?? "").trim();
  const fieldErrors: Record<string, string> = {};
  if (!(ACTIVITY_KINDS as readonly string[]).includes(kind)) fieldErrors.kind = t("errors.required");
  if (!summary) fieldErrors.summary = t("errors.summary");
  else if (summary.length > 2000) fieldErrors.summary = t("errors.tooLong");
  // <input type="datetime-local"> gives "YYYY-MM-DDTHH:MM"; the form says it is UTC.
  if (when && !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(when)) fieldErrors.happened_at = t("errors.date");
  if (Object.keys(fieldErrors).length) return { error: t("errors.fix"), fieldErrors };
  try {
    await api(`${BASE}/leads/${leadId}/activities`, {
      method: "POST",
      body: JSON.stringify({ kind, summary, ...(when ? { happened_at: `${when}:00Z` } : {}) }),
    });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/platform/sales/${leadId}`);
  return { message: t("logged") };
}

export async function deleteActivity(leadId: string, activityId: string): Promise<void> {
  if (!isUuid(leadId) || !isUuid(activityId)) return;
  await api(`${BASE}/leads/${leadId}/activities/${activityId}`, { method: "DELETE" });
  revalidatePath(`/app/platform/sales/${leadId}`);
}

/** From the website requests list: make a lead (or go back to the list if one exists) and open it. */
export async function leadFromEnquiry(enquiryId: string): Promise<void> {
  if (!isUuid(enquiryId)) return;
  let id: string;
  try {
    id = (await api<Lead>(`${BASE}/from-enquiry/${enquiryId}`, { method: "POST" })).id;
  } catch (e) {
    if (e instanceof ApiError && e.code === "enquiry_already_converted") redirect("/app/platform/enquiries");
    throw e;
  }
  revalidatePath("/app/platform", "layout");
  redirect(`/app/platform/sales/${id}`);
}
