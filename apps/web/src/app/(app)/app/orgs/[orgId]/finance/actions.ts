"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { type FinancialRecord, type RecordBody, defaultPeriod, isoDay, readRecordForm } from "@/lib/finance";

/** The list, showing a period that holds the saved record (its year, when the default would not). */
function listWith(orgId: string, entryDate: string): string {
  const base = `/app/orgs/${orgId}/finance`;
  const { start, end } = defaultPeriod(isoDay(new Date()));
  if (entryDate >= start && entryDate <= end) return base;
  const year = entryDate.slice(0, 4);
  return `${base}?start=${year}-01-01&end=${year}-12-31`;
}

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

async function checked(formData: FormData): Promise<{ body?: RecordBody; state?: FormState }> {
  const t = await getTranslations("finance.errors");
  const read = readRecordForm(formData, isoDay(new Date()));
  if (read.errors) {
    return {
      state: {
        error: t("fix"),
        fieldErrors: Object.fromEntries(Object.entries(read.errors).map(([k, v]) => [k, t(v)])),
      },
    };
  }
  return { body: read.body };
}

/** Adds an income or expense, then shows the list. */
export async function createFinanceRecord(orgId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(orgId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const { body, state } = await checked(formData);
  if (!body) return state;
  try {
    await api<FinancialRecord>(`/v1/orgs/${orgId}/finance/records`, { method: "POST", body: JSON.stringify(body) });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/finance`);
  redirect(listWith(orgId, body.entry_date));
}

/** Saves a change. Every field is sent, so an emptied client or project link is removed. */
export async function updateFinanceRecord(
  orgId: string,
  recordId: string,
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(recordId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const { body, state } = await checked(formData);
  if (!body) return state;
  try {
    await api<FinancialRecord>(`/v1/orgs/${orgId}/finance/records/${recordId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/finance`);
  redirect(listWith(orgId, body.entry_date));
}

export async function deleteFinanceRecord(orgId: string, recordId: string): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(recordId)) return { error: (await getTranslations("common"))("invalidRequest") };
  try {
    await api(`/v1/orgs/${orgId}/finance/records/${recordId}`, { method: "DELETE" });
  } catch (e) {
    // Already gone (404): the list shows the current state either way.
    if (!(e instanceof ApiError && e.status === 404)) return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/finance`);
  redirect(`/app/orgs/${orgId}/finance`);
}
