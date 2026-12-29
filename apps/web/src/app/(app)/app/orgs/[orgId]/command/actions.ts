"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { ANSWER_MAX, ATTACH_MAX, NOTE_MAX, type Task, attachmentIds, followUpRequest, requestProblem } from "@/lib/tasks";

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
  const attachment_ids = attachmentIds(formData.getAll("attachment"));
  if (!attachment_ids) return { error: t("attach.tooMany", { max: ATTACH_MAX }) };

  let task: Task;
  try {
    task = await api<Task>(`/v1/orgs/${orgId}/tasks`, { method: "POST", body: JSON.stringify({ request, attachment_ids }) });
  } catch (e) {
    // A refused attachment (deleted, or no longer visible): refresh the list so it drops out.
    if (attachment_ids.length) revalidatePath(`/app/orgs/${orgId}/command`, "layout");
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/command`);
  redirect(`/app/orgs/${orgId}/command/${task.id}`);
}

/** Asks a follow-up on a finished request: a new request in the same conversation. The AI team
 *  is given the earlier questions and answers; the API checks the earlier request is yours. */
export async function followUpTask(
  orgId: string,
  taskId: string,
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(taskId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("command");
  const request = String(formData.get("request") ?? "").trim();
  const problem = requestProblem(request);
  if (problem) return { fieldErrors: { request: t(`errors.${problem}`) } };
  const attachment_ids = attachmentIds(formData.getAll("attachment"));
  if (!attachment_ids) return { error: t("attach.tooMany", { max: ATTACH_MAX }) };

  let task: Task;
  try {
    task = await api<Task>(`/v1/orgs/${orgId}/tasks`, {
      method: "POST",
      body: JSON.stringify({ request, follows_task_id: taskId, attachment_ids }),
    });
  } catch (e) {
    // A refused attachment (deleted, or no longer visible): refresh the list so it drops out.
    if (attachment_ids.length) revalidatePath(`/app/orgs/${orgId}/command`, "layout");
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/command`);
  redirect(`/app/orgs/${orgId}/command/${task.id}`);
}

/** Starts a new task that carries the first request, the question and the answer (the API has no way
 *  to continue a task), and marks the question as answered. */
async function sendAnswer(orgId: string, taskId: string, answer: string): Promise<{ task: Task } | { error: string }> {
  const t = await getTranslations("command");
  try {
    const asked = await api<Task>(`/v1/orgs/${orgId}/tasks/${taskId}`);
    if (asked.status !== "needs_input" || !asked.result) return { error: t("answer.notWaiting") };
    const request = followUpRequest(asked.request, asked.result, answer, {
      asked: t("answer.askedLabel"),
      answer: t("answer.answerLabel"),
    });
    const body = JSON.stringify({ request, answers_task_id: taskId });
    return { task: await api<Task>(`/v1/orgs/${orgId}/tasks`, { method: "POST", body }) };
  } catch (e) {
    return { error: await apiMessage(e) };
  }
}

/** Answers the AI team's question on a task that needs input, and opens the task that goes on with it. */
export async function answerTask(orgId: string, taskId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(taskId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("command");
  const answer = String(formData.get("answer") ?? "").trim();
  if (answer.length < 2) return { fieldErrors: { answer: t("answer.short") } };
  if (answer.length > ANSWER_MAX) return { fieldErrors: { answer: t("answer.long", { max: ANSWER_MAX }) } };

  const sent = await sendAnswer(orgId, taskId, answer);
  if ("error" in sent) return sent;
  revalidatePath(`/app/orgs/${orgId}/command`);
  redirect(`/app/orgs/${orgId}/command/${sent.task.id}`);
}

/** From the live office: a new request, for one AI employee when named, or about finished work. The
 *  office shows it by itself, so no page opens. */
export async function sendFromOffice(
  orgId: string,
  message: { text: string; agent?: string; follows?: string },
): Promise<{ error?: string }> {
  const { text, agent, follows } = message;
  if (!isUuid(orgId) || (follows !== undefined && !isUuid(follows)) || (agent !== undefined && !/^[a-z_]{2,40}$/.test(agent))) {
    return { error: (await getTranslations("common"))("invalidRequest") };
  }
  const request = String(text).trim();
  const problem = requestProblem(request);
  if (problem) return { error: (await getTranslations("command"))(`errors.${problem}`) };
  try {
    await api<Task>(`/v1/orgs/${orgId}/tasks`, {
      method: "POST",
      body: JSON.stringify({ request, agent_key: agent, follows_task_id: follows }),
    });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/command`);
  return {};
}

/** From the live office: answers a question of the AI team without leaving the page. */
export async function replyFromOffice(orgId: string, taskId: string, text: string): Promise<{ error?: string }> {
  if (!isUuid(orgId) || !isUuid(taskId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("command");
  const answer = String(text).trim();
  if (answer.length < 2) return { error: t("answer.short") };
  if (answer.length > ANSWER_MAX) return { error: t("answer.long", { max: ANSWER_MAX }) };
  const sent = await sendAnswer(orgId, taskId, answer);
  if ("error" in sent) return sent;
  revalidatePath(`/app/orgs/${orgId}/command`);
  return {};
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

/** Saves a note the AI team keeps in mind: a personal one, or (people who manage settings) one for the whole company. */
export async function addNote(orgId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(orgId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("command.notes");
  const content = String(formData.get("content") ?? "").trim();
  const scope = formData.get("scope") === "company" ? "company" : "personal";
  const agentRaw = String(formData.get("agent_key") ?? "");
  const agent_key = /^[a-z_]{2,40}$/.test(agentRaw) ? agentRaw : null;
  if (content.length < 3) return { fieldErrors: { content: t("short") } };
  if (content.length > NOTE_MAX) return { fieldErrors: { content: t("long", { max: NOTE_MAX }) } };
  try {
    await api(`/v1/orgs/${orgId}/ai/notes`, { method: "POST", body: JSON.stringify({ content, scope, agent_key }) });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/command/notes`);
  return { message: t("saved") };
}

/** Removes a note (the API checks who may). */
export async function deleteNote(orgId: string, noteId: string): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(noteId)) return { error: (await getTranslations("common"))("invalidRequest") };
  try {
    await api(`/v1/orgs/${orgId}/ai/notes/${noteId}`, { method: "DELETE" });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/command/notes`);
  return undefined;
}
