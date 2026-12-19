"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { ANSWER_MAX, type Task, followUpRequest, requestProblem } from "@/lib/tasks";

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

/** Answers the AI team's question on a task that needs input: starts a new task that carries the
 *  first request, the question and the answer (the API has no way to continue a task), then opens it. */
export async function answerTask(orgId: string, taskId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(taskId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("command");
  const answer = String(formData.get("answer") ?? "").trim();
  if (answer.length < 2) return { fieldErrors: { answer: t("answer.short") } };
  if (answer.length > ANSWER_MAX) return { fieldErrors: { answer: t("answer.long", { max: ANSWER_MAX }) } };

  let task: Task;
  try {
    const asked = await api<Task>(`/v1/orgs/${orgId}/tasks/${taskId}`);
    if (asked.status !== "needs_input" || !asked.result) return { error: t("answer.notWaiting") };
    const request = followUpRequest(asked.request, asked.result, answer, {
      asked: t("answer.askedLabel"),
      answer: t("answer.answerLabel"),
    });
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
