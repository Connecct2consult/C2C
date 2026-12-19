import type { ApiSchemas } from "./types";

/** AI tasks for the Command Center (Phase 4, backlog E2-8). The API runs a task in the background:
 *  the Executive AI hands it to one specialist and then writes the answer. These helpers only
 *  shape what the pages show; the API decides who may see or create a task. */

export type Task = ApiSchemas["TaskOut"];
export type TaskSummary = ApiSchemas["TaskSummaryOut"];
export type TaskStep = ApiSchemas["StepOut"];
export type TaskEvent = ApiSchemas["EventOut"];
export type Agent = ApiSchemas["AgentOut"];
export type Credits = ApiSchemas["CreditsOut"];

export const TASK_STATUSES = ["queued", "running", "needs_input", "completed", "failed"] as const;
export type TaskStatus = (typeof TASK_STATUSES)[number];

export const REQUEST_MIN = 5;
export const REQUEST_MAX = 4000; // the API and the database check the same limits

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

/** Name of an AI employee by key; the key itself if the registry no longer lists it. */
export function agentName(agents: readonly Agent[], key: string): string {
  return agents.find((a) => a.key === key)?.name ?? key;
}

/** "Work on it again" is offered for failed tasks only (the API also accepts interrupted ones). */
export function canRetry(task: Pick<Task, "status">): boolean {
  return task.status === "failed";
}

/** Problem with a request before it is sent, as a message key under "command.errors". */
export function requestProblem(text: string): "short" | "long" | null {
  const n = text.trim().length;
  if (n < REQUEST_MIN) return "short";
  if (n > REQUEST_MAX) return "long";
  return null;
}
