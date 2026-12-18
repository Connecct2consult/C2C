"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { type Task, requestProblem } from "@/lib/tasks";

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

/** Hands a request to the AI team and opens the task, where its progress shows live. */
export async function createTask(orgId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(orgId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("command");
  const request = String(formData.get("request") ?? "").trim();
  const problem = requestProblem(request);
  if (problem) return { fieldErrors: { request: t(`errors.${problem}`) } };

  let task: Task;
  try {
    task = await api<Task>(`/v1/orgs/${orgId}/tasks`, { method: "POST", body: JSON.stringify({ request }) });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/command`);
  redirect(`/app/orgs/${orgId}/command/${task.id}`);
}

/** Runs a failed task again from where it stopped (finished steps are not repeated). */
export async function retryTask(orgId: string, taskId: string): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(taskId)) return { error: (await getTranslations("common"))("invalidRequest") };
  try {
    await api(`/v1/orgs/${orgId}/tasks/${taskId}/retry`, { method: "POST" });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/command/${taskId}`);
  return undefined;
}
