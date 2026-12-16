import type { ApiSchemas } from "./types";

/** Business records of an organisation (Phase 3, backlog E9-6). One description per kind drives the
 *  list, filters, forms and validation; labels live in messages/<locale>.json under "business". */

export type Client = ApiSchemas["ClientOut"];
export type Project = ApiSchemas["ProjectOut"];
export type ServiceRequest = ApiSchemas["RequestOut"];
export type Deliverable = ApiSchemas["DeliverableOut"];
export type AnyRecord = Client | Project | ServiceRequest | Deliverable;
export type RecordPage = { items: AnyRecord[]; total: number };

export const CLIENT_STATUSES = ["lead", "active", "inactive"] as const;
export const PROJECT_STATUSES = ["planned", "active", "on_hold", "completed", "cancelled"] as const;
export const REQUEST_STATUSES = ["submitted", "in_review", "in_progress", "completed", "closed"] as const;
export const REQUEST_CATEGORIES = ["advisory", "ai", "solutions", "other"] as const;
export const REQUEST_PRIORITIES = ["low", "normal", "high", "urgent"] as const;
export const DELIVERABLE_STATUSES = ["not_started", "in_progress", "delivered", "accepted"] as const;

export type FieldDef = {
  name: string;
  type: "text" | "email" | "tel" | "textarea" | "select" | "date" | "link";
  required?: boolean;
  max?: number;
  /** select: allowed values (labels under business.options.<name>.<value>) */
  options?: readonly string[];
  /** link: which kind the value points at */
  link?: "clients" | "projects";
  /** select: value for a new record */
  initial?: string;
};

export type KindDef = {
  /** API path under /v1/orgs/{orgId} */
  api: string;
  /** field shown as the row's title */
  titleField: "name" | "title";
  fields: readonly FieldDef[];
  /** extra columns in the list after the title */
  columns: readonly string[];
  /** select filters offered on the list (field names with options) */
  filters: readonly string[];
  /** link filter offered on the list */
  linkFilter?: { name: string; link: "clients" | "projects" };
};

export const KINDS = {
  clients: {
    api: "clients",
    titleField: "name",
    fields: [
      { name: "name", type: "text", required: true, max: 200 },
      { name: "email", type: "email", max: 254 },
      { name: "phone", type: "tel", max: 40 },
      { name: "status", type: "select", options: CLIENT_STATUSES, initial: "active", required: true },
      { name: "notes", type: "textarea", max: 4000 },
    ],
    columns: ["status", "email", "phone"],
    filters: ["status"],
  },
  projects: {
    api: "projects",
    titleField: "name",
    fields: [
      { name: "name", type: "text", required: true, max: 200 },
      { name: "client_id", type: "link", link: "clients" },
      { name: "status", type: "select", options: PROJECT_STATUSES, initial: "planned", required: true },
      { name: "start_date", type: "date" },
      { name: "due_date", type: "date" },
      { name: "description", type: "textarea", max: 4000 },
    ],
    columns: ["status", "client_id", "due_date"],
    filters: ["status"],
    linkFilter: { name: "client_id", link: "clients" },
  },
  requests: {
    api: "service-requests",
    titleField: "title",
    fields: [
      { name: "title", type: "text", required: true, max: 200 },
      { name: "category", type: "select", options: REQUEST_CATEGORIES, initial: "other", required: true },
      { name: "priority", type: "select", options: REQUEST_PRIORITIES, initial: "normal", required: true },
      { name: "status", type: "select", options: REQUEST_STATUSES, initial: "submitted", required: true },
      { name: "project_id", type: "link", link: "projects" },
      { name: "description", type: "textarea", max: 4000 },
    ],
    columns: ["status", "priority", "category", "project_id"],
    filters: ["status", "priority", "category"],
    linkFilter: { name: "project_id", link: "projects" },
  },
  deliverables: {
    api: "deliverables",
    titleField: "title",
    fields: [
      { name: "title", type: "text", required: true, max: 200 },
      { name: "project_id", type: "link", link: "projects", required: true },
      { name: "status", type: "select", options: DELIVERABLE_STATUSES, initial: "not_started", required: true },
      { name: "due_date", type: "date" },
      { name: "description", type: "textarea", max: 4000 },
    ],
    columns: ["status", "project_id", "due_date"],
    filters: ["status"],
    linkFilter: { name: "project_id", link: "projects" },
  },
} as const satisfies Record<string, KindDef>;

export type Kind = keyof typeof KINDS;

export function isKind(value: string): value is Kind {
  return Object.hasOwn(KINDS, value);
}

export function kindDef(kind: Kind): KindDef {
  return KINDS[kind];
}

export const PAGE_SIZE = 25;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function isUuid(value: string): boolean {
  return UUID.test(value);
}

/** Query string for the API list call from the page's search parameters (only known filters pass). */
export function listQuery(kind: Kind, params: Record<string, string | string[] | undefined>): URLSearchParams {
  const def = kindDef(kind);
  const one = (k: string) => {
    const v = params[k];
    return (Array.isArray(v) ? v[0] : v)?.trim() ?? "";
  };
  const qs = new URLSearchParams({ limit: String(PAGE_SIZE) });
  const q = one("q").slice(0, 100);
  if (q) qs.set("q", q);
  for (const f of def.filters) {
    const value = one(f);
    const options = def.fields.find((x) => x.name === f)?.options ?? [];
    if (options.includes(value)) qs.set(f, value);
  }
  if (def.linkFilter) {
    const value = one(def.linkFilter.name);
    if (UUID.test(value)) qs.set(def.linkFilter.name, value);
  }
  const page = Number.parseInt(one("page"), 10);
  if (Number.isFinite(page) && page > 1) qs.set("offset", String(Math.min(page - 1, 4000) * PAGE_SIZE));
  return qs;
}

/** Validation result: error codes are message keys under "business.errors". */
export type Parsed = { payload: Record<string, string | null>; fieldErrors: Record<string, string> };

/**
 * Turns a submitted form into the API body. New records leave out empty fields; edits send them as
 * null (clears the value). Checks what the API checks so the person sees problems next to each field;
 * the API stays the authority.
 */
export function parseRecordForm(kind: Kind, form: FormData, mode: "create" | "update"): Parsed {
  const payload: Record<string, string | null> = {};
  const fieldErrors: Record<string, string> = {};
  for (const f of kindDef(kind).fields) {
    const raw = String(form.get(f.name) ?? "").trim();
    if (!raw) {
      if (f.required) fieldErrors[f.name] = "required";
      else if (mode === "update") payload[f.name] = null;
      continue;
    }
    if (f.type === "text" && f.required && raw.length < 2) fieldErrors[f.name] = "tooShort";
    else if (f.max && raw.length > f.max) fieldErrors[f.name] = "tooLong";
    else if (f.type === "email" && !EMAIL.test(raw)) fieldErrors[f.name] = "email";
    else if (f.type === "date" && !DATE.test(raw)) fieldErrors[f.name] = "date";
    else if (f.type === "link" && !UUID.test(raw)) fieldErrors[f.name] = "required";
    else if (f.type === "select" && !f.options?.includes(raw)) fieldErrors[f.name] = "required";
    else payload[f.name] = raw;
  }
  const start = payload.start_date;
  const due = payload.due_date;
  if (start && due && due < start) fieldErrors.due_date = "dueBeforeStart";
  return { payload, fieldErrors };
}

/** A record's field as text, or null when empty. */
export function fieldValue(record: AnyRecord, name: string): string | null {
  const value = (record as Record<string, unknown>)[name];
  return value === null || value === undefined ? null : String(value);
}

/** Name of the linked record, which the API returns next to the link id. */
export function linkName(record: AnyRecord, field: string): string | null {
  const key = field === "client_id" ? "client_name" : field === "project_id" ? "project_name" : "";
  return key ? fieldValue(record, key) : null;
}

/** Display title of a record. */
export function recordTitle(kind: Kind, record: AnyRecord): string {
  return fieldValue(record, kindDef(kind).titleField) ?? "";
}
