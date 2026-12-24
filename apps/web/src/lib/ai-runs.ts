import type { ApiSchemas } from "./types";
import { TASK_STATUSES } from "./tasks";

/** AI work for C2C staff (backlog E4-8, E9-3): what ran, what stopped and why, what it used. The API
 *  never sends the client's request, the answer or the AI's work, so there is none to show here. */

export type AIRun = ApiSchemas["AIRun"];
export type AIRunDetail = ApiSchemas["AIRunDetail"];
export type AgentEntry = ApiSchemas["AgentEntry"];
export type AgentVersion = ApiSchemas["AgentVersionOut"];

export const RUN_PERIODS = ["1", "7", "30", "90"] as const;
export const FAILURE_KINDS = [
  "provider",
  "allowance",
  "limit",
  "credit_cap",
  "setup",
  "step",
  "interrupted",
  "internal",
] as const;
/** Most requests one page shows (the API returns the newest first). */
export const RUN_LIMIT = 100;

type Params = Record<string, string | string[] | undefined>;
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

/** The API query for the page's filters; anything unknown in the address is left out. */
export function runListQuery(sp: Params): URLSearchParams {
  const one = (k: string) => {
    const v = sp[k];
    return (Array.isArray(v) ? v[0] : v) ?? "";
  };
  const pick = (k: string, allowed: readonly string[]) => (allowed.includes(one(k)) ? one(k) : "");
  const qs = new URLSearchParams({ days: pick("days", RUN_PERIODS) || "7", limit: String(RUN_LIMIT) });
  const status = pick("status", TASK_STATUSES);
  const kind = pick("failure_kind", FAILURE_KINDS);
  if (status) qs.set("status", status);
  if (kind) qs.set("failure_kind", kind);
  if (UUID.test(one("org_id"))) qs.set("org_id", one("org_id"));
  return qs;
}

/** Whole seconds between two times, or null while it has not started or finished. */
export function secondsBetween(start: string | null | undefined, end: string | null | undefined): number | null {
  if (!start || !end) return null;
  return Math.max(0, Math.round((Date.parse(end) - Date.parse(start)) / 1000));
}

/** Message key for what an AI call was for ("executive.plan", "finance.work", ...). */
export function purposeKey(purpose: string): "plan" | "consolidate" | "work" {
  if (purpose.endsWith(".plan")) return "plan";
  return purpose.endsWith(".consolidate") ? "consolidate" : "work";
}
