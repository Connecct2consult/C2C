import type { ApiSchemas } from "./types";

/** AI tasks for the Command Center (Phase 4, backlog E2-8). The API runs a task in the background:
 *  the Executive AI hands it to one specialist and then writes the answer. These helpers only
 *  shape what the pages show; the API decides who may see or create a task. */

export type Task = ApiSchemas["TaskOut"];
export type TaskSummary = ApiSchemas["TaskSummaryOut"];
export type TaskStep = ApiSchemas["StepOut"];
export type TaskEvent = ApiSchemas["EventOut"];
export type Agent = ApiSchemas["AgentOut"];
/** An AI employee on the My team page: its name in this company, and what it finished lately. */
export type TeamMember = ApiSchemas["TeamMemberOut"];
export type AINote = ApiSchemas["NoteOut"];
export type Credits = ApiSchemas["CreditsOut"];

export const TASK_STATUSES = ["queued", "running", "needs_input", "completed", "failed"] as const;
export type TaskStatus = (typeof TASK_STATUSES)[number];

export const REQUEST_MIN = 5;
export const REQUEST_MAX = 4000; // the API and the database check the same limits

/** Company files given to the AI team with a request (E6-2); the API checks the same limit, that
 *  the person may see each file and that C2C could read its text. */
export const ATTACH_MAX = 5;
export type Attachable = { id: string; name: string; folder: string; kind: string };
export type Attachment = ApiSchemas["AttachmentOut"];

/** The attached file ids from a form, each once; null when there are too many. */
export function attachmentIds(values: FormDataEntryValue[]): string[] | null {
  const ids = [...new Set(values.map(String).filter((v) => /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(v)))];
  return ids.length > ATTACH_MAX ? null : ids;
}

/** Statuses after which nothing changes any more (unless the person asks to try again). */
export function isFinished(status: string): boolean {
  return status === "completed" || status === "failed" || status === "needs_input";
}

export function statusKey(status: string): TaskStatus {
  return (TASK_STATUSES as readonly string[]).includes(status) ? (status as TaskStatus) : "running";
}

/** Colour of a status badge (design tokens only). */
export function statusTone(status: string): string {
  switch (status) {
    case "completed":
      return "bg-success/10 text-success";
    case "failed":
      return "bg-danger/10 text-danger";
    case "needs_input":
      return "bg-accent/10 text-accent";
    default:
      return "bg-surface-muted text-text-muted";
  }
}

/** Name and job title on one line, e.g. "David (Finance AI)". The title says it is an AI. */
export function fullName(agent: Pick<Agent, "name" | "title">): string {
  return `${agent.name} (${agent.title})`;
}

/** The same by key; the key itself if the registry no longer lists it. */
export function agentName(agents: readonly Pick<Agent, "key" | "name" | "title">[], key: string): string {
  const agent = agents.find((a) => a.key === key);
  return agent ? fullName(agent) : key;
}

/** "Work on it again" is offered for failed tasks only (the API also accepts interrupted ones). */
/** Whether trying again can help: the API says so for each failed task (E4-3); a reply without
 *  that field (an older API) falls back to any failed task. */
export function canRetry(task: Pick<Task, "status"> & { can_retry?: boolean }): boolean {
  return task.status === "failed" && (task.can_retry ?? true);
}

/** Longest answer a person can give to the AI's question (the rest of a follow-up is context). */
export const ANSWER_MAX = 2000;
/** Longest note the AI team keeps in mind (API: 500). */
export const NOTE_MAX = 500;

/** The request for a follow-up task when the AI team asked a question (status needs_input). The
 *  API cannot continue a task, so a new one carries the first request, the question and the
 *  answer. Earlier parts are shortened first so the whole stays within REQUEST_MAX. */
export function followUpRequest(
  original: string,
  question: string,
  answer: string,
  labels: { asked: string; answer: string },
): string {
  const tail = `${labels.answer}\n${answer.trim().slice(0, ANSWER_MAX)}`;
  const cut = (text: string, room: number) => (text.length <= room ? text : `${text.slice(0, Math.max(0, room - 1))}…`);
  let room = REQUEST_MAX - tail.length - labels.asked.length - 6; // 6: the line breaks between parts
  const q = cut(question.trim(), Math.max(0, Math.min(question.trim().length, Math.floor(room / 2))));
  room -= q.length;
  const first = cut(original.trim(), Math.max(0, room));
  return `${first}\n\n${labels.asked}\n${q}\n\n${tail}`;
}

/** Problem with a request before it is sent, as a message key under "command.errors". */
export function requestProblem(text: string): "short" | "long" | null {
  const n = text.trim().length;
  if (n < REQUEST_MIN) return "short";
  if (n > REQUEST_MAX) return "long";
  return null;
}

/** The file formats a finished answer can be downloaded as (E6-6). */
export const EXPORT_FORMATS = ["pdf", "docx", "xlsx"] as const;
export type ExportFormat = (typeof EXPORT_FORMATS)[number];

export function isExportFormat(value: unknown): value is ExportFormat {
  return typeof value === "string" && (EXPORT_FORMATS as readonly string[]).includes(value);
}

/** Pieces of AI work and credits really charged for each day, newest first. A day may have one
 *  without the other: work that was not charged, or a charge made just after midnight. */
export function usageDays(
  work: { key: string; calls: number }[],
  charged: { key: string; credits: number }[],
): { key: string; calls: number; credits: number }[] {
  const calls = new Map(work.map((d) => [d.key, d.calls]));
  const credits = new Map(charged.map((d) => [d.key, d.credits]));
  return [...new Set([...calls.keys(), ...credits.keys()])]
    .sort()
    .reverse()
    .map((key) => ({ key, calls: calls.get(key) ?? 0, credits: credits.get(key) ?? 0 }));
}
