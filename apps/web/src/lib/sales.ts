import { isUuid } from "./business";
import type { ApiSchemas } from "./types";

/** C2C's sales pipeline (Phase 3 step 4, spec Part 11 "Sales and Growth"). Staff only; the API and
 *  the database check platform.sales.* on every request. Labels live under "sales" in messages. */

export type Lead = ApiSchemas["LeadOut"];
export type LeadDetail = ApiSchemas["LeadDetail"];
export type LeadPage = ApiSchemas["LeadPage"];
export type Activity = ApiSchemas["ActivityOut"];
export type Staff = ApiSchemas["StaffOut"];
export type PipelineSummary = ApiSchemas["PipelineSummary"];
export type FounderOverview = ApiSchemas["FounderOverview"];

export const STAGES = ["new", "contacted", "meeting", "proposal", "won", "lost"] as const;
export const OPEN_STAGES = ["new", "contacted", "meeting", "proposal"] as const;
export const SOURCES = ["website_contact", "website_consultation", "referral", "event", "outbound", "other"] as const;
export const INTERESTS = ["advisory", "ai", "solutions", "other"] as const;
export const ACTIVITY_KINDS = ["note", "call", "email", "meeting", "proposal"] as const;
export const FOLLOW_UPS = ["overdue", "next_7_days"] as const;
export const SALES_PAGE_SIZE = 25;

const DATE = /^\d{4}-\d{2}-\d{2}$/;
const MONEY = /^\d{1,12}(\.\d{1,2})?$/;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function oneOf<T extends string>(list: readonly T[], v: string | undefined): T | undefined {
  return v && (list as readonly string[]).includes(v) ? (v as T) : undefined;
}

function validDate(v: string): boolean {
  if (!DATE.test(v)) return false;
  const d = new Date(`${v}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v;
}

/** Query string for GET /v1/platform/sales/leads from the page's address (unknown values dropped). */
export function leadListQuery(params: Record<string, string | string[] | undefined>): URLSearchParams {
  const get = (k: string) => {
    const v = params[k];
    return (Array.isArray(v) ? v[0] : v)?.trim() || undefined;
  };
  const qs = new URLSearchParams({ limit: String(SALES_PAGE_SIZE) });
  const q = get("q");
  if (q) qs.set("q", q.slice(0, 100));
  const stage = oneOf(STAGES, get("stage"));
  if (stage) qs.set("stage", stage);
  const source = oneOf(SOURCES, get("source"));
  if (source) qs.set("source", source);
  const owner = get("owner_id");
  if (owner && isUuid(owner)) qs.set("owner_id", owner);
  const follow = oneOf(FOLLOW_UPS, get("follow_up"));
  if (follow) qs.set("follow_up", follow);
  if (get("open_only") === "true") qs.set("open_only", "true");
  const page = Number.parseInt(get("page") ?? "1", 10);
  if (Number.isFinite(page) && page > 1 && page <= 4000) qs.set("offset", String((page - 1) * SALES_PAGE_SIZE));
  return qs;
}

export type LeadFieldError = "required" | "tooShort" | "tooLong" | "email" | "date" | "money" | "currency" | "currencyNeeded";

/** Checks the lead form like the API does, so people see problems next to the field.
 *  On "update" an emptied optional field is sent as null (clears it); on "create" it is left out. */
export function parseLeadForm(
  formData: FormData,
  mode: "create" | "update",
): { payload: Record<string, string | null>; fieldErrors: Record<string, LeadFieldError> } {
  const text = (k: string) => String(formData.get(k) ?? "").trim();
  const payload: Record<string, string | null> = {};
  const fieldErrors: Record<string, LeadFieldError> = {};
  const optional = (k: string, v: string) => {
    if (v) payload[k] = v;
    else if (mode === "update") payload[k] = null;
  };

  const name = text("name");
  if (!name) fieldErrors.name = "required";
  else if (name.length < 2) fieldErrors.name = "tooShort";
  else if (name.length > 120) fieldErrors.name = "tooLong";
  else payload.name = name;

  for (const [k, max] of [
    ["company", 160],
    ["phone", 40],
    ["notes", 4000],
  ] as const) {
    const v = text(k);
    if (v.length > max) fieldErrors[k] = "tooLong";
    else optional(k, v);
  }

  const email = text("email");
  if (email && (!EMAIL.test(email) || email.length > 254)) fieldErrors.email = "email";
  else optional("email", email);

  for (const [k, list] of [
    ["stage", STAGES],
    ["source", SOURCES],
    ["interest", INTERESTS],
  ] as const) {
    const v = oneOf(list as readonly string[], text(k));
    if (!v) fieldErrors[k] = "required";
    else payload[k] = v;
  }

  const value = text("estimated_value").replaceAll(",", "");
  const currency = text("currency").toUpperCase();
  if (value && !MONEY.test(value)) fieldErrors.estimated_value = "money";
  else optional("estimated_value", value);
  if (currency && !/^[A-Z]{3}$/.test(currency)) fieldErrors.currency = "currency";
  else if (value && !currency) fieldErrors.currency = "currencyNeeded";
  else optional("currency", value ? currency : "");

  const follow = text("next_follow_up");
  if (follow && !validDate(follow)) fieldErrors.next_follow_up = "date";
  else optional("next_follow_up", follow);

  const owner = text("owner_id");
  if (owner && !isUuid(owner)) fieldErrors.owner_id = "required";
  else if (owner) payload.owner_id = owner;
  else if (mode === "update") payload.owner_id = null;

  const reason = text("lost_reason");
  if (reason.length > 500) fieldErrors.lost_reason = "tooLong";
  else if (payload.stage === "lost") optional("lost_reason", reason);

  return { payload, fieldErrors };
}

/** Where a follow-up date stands against today (both YYYY-MM-DD, UTC). */
export function followUpState(date: string | null | undefined, today: string): "overdue" | "soon" | "later" | null {
  if (!date) return null;
  if (date < today) return "overdue";
  const days = (Date.parse(`${date}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86_400_000;
  return days <= 7 ? "soon" : "later";
}

export function isOpen(stage: string): boolean {
  return (OPEN_STAGES as readonly string[]).includes(stage);
}

/** Percentage text for a 0..1 rate; null when nothing has closed yet. */
export function percent(rate: number | null | undefined, locale = "en"): string | null {
  if (rate === null || rate === undefined) return null;
  return new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1 }).format(rate);
}

export function staffName(s: Pick<Staff, "display_name" | "email">): string {
  return s.display_name || s.email;
}
