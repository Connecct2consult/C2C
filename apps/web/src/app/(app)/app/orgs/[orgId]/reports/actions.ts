"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { type Report, isoDay, periodProblem } from "@/lib/reports";

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

/** Makes a report (the API counts the records) and opens it. */
export async function createReport(orgId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(orgId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("reports");
  const title = String(formData.get("title") ?? "").trim();
  const start = String(formData.get("period_start") ?? "");
  const end = String(formData.get("period_end") ?? "");
  const fieldErrors: Record<string, string> = {};
  if (title.length < 2 || title.length > 200) fieldErrors.title = t("errors.title");
  const problem = periodProblem(start, end, isoDay(new Date()));
  if (problem) fieldErrors[problem === "order" || problem === "tooLong" ? "period_end" : "period_start"] = t(`errors.${problem}`);
  if (Object.keys(fieldErrors).length) return { fieldErrors };

  let report: Report;
  try {
    report = await api<Report>(`/v1/orgs/${orgId}/reports`, {
      method: "POST",
      body: JSON.stringify({ title, period_start: start, period_end: end }),
    });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/reports`);
  redirect(`/app/orgs/${orgId}/reports/${report.id}`);
}

export async function deleteReport(orgId: string, reportId: string): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(reportId)) return { error: (await getTranslations("common"))("invalidRequest") };
  try {
    await api(`/v1/orgs/${orgId}/reports/${reportId}`, { method: "DELETE" });
  } catch (e) {
    // Already gone (404): the list shows the current state either way.
    if (!(e instanceof ApiError && e.status === 404)) return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/reports`);
  redirect(`/app/orgs/${orgId}/reports`);
}
