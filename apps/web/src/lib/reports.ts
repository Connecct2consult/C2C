import type { ApiSchemas } from "./types";

/** Saved business reports (Phase 3 step 7, backlog E9-6). The API counts the organisation's own
 *  records when a report is made and stores the numbers with the records behind them; these
 *  helpers only shape what the pages show. Definitions: /app/metrics (area "reports"). */

export type Report = ApiSchemas["ReportOut"];
export type ReportSummary = ApiSchemas["ReportSummaryOut"];
export type ReportPage = ApiSchemas["ReportPage"];
export type ReportItem = ApiSchemas["ReportItem"];
export type ReportListName = keyof ApiSchemas["ReportLists"];

export const REPORTS_PAGE_SIZE = 25;
export const MAX_REPORT_DAYS = 366; // the API and the database check the same limit

/** The lists a report shows, in page order, and the metric each belongs to. */
export const REPORT_LISTS: readonly { name: ReportListName; metric: string }[] = [
  { name: "requests_created", metric: "reports.created" },
  { name: "projects_created", metric: "reports.created" },
  { name: "deliverables_created", metric: "reports.created" },
  { name: "clients_created", metric: "reports.created" },
  { name: "due_in_period", metric: "reports.due" },
  { name: "overdue_open", metric: "reports.overdue" },
];

const ITEM_PATH: Record<ReportItem["kind"], string> = {
  client: "clients",
  project: "projects",
  request: "requests",
  deliverable: "deliverables",
};

/** Where a record behind a number opens. It may have been deleted since the report was made. */
export function itemHref(orgId: string, item: Pick<ReportItem, "kind" | "id">): string {
  return `/app/orgs/${orgId}/${ITEM_PATH[item.kind]}/${item.id}`;
}

/** YYYY-MM-DD in UTC (the API counts UTC calendar days). */
export function isoDay(d: Date): string {
  return d.toISOString().slice(0, 10);
}

function addDays(day: string, n: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return isoDay(d);
}

export type Preset = "last30" | "thisMonth" | "lastMonth";
export const PRESETS: readonly Preset[] = ["last30", "thisMonth", "lastMonth"];

/** Start and end (both included) of a ready-made period, counted back from `today`. */
export function presetPeriod(preset: Preset, today: string): { start: string; end: string } {
  if (preset === "last30") return { start: addDays(today, -29), end: today };
  const firstThis = `${today.slice(0, 7)}-01`;
  if (preset === "thisMonth") return { start: firstThis, end: today };
  const end = addDays(firstThis, -1);
  return { start: `${end.slice(0, 7)}-01`, end };
}

export type PeriodProblem = "missing" | "order" | "tooLong" | "future" | "tooEarly";

/** The same rules as the API (it checks again): returns what is wrong, or null. */
export function periodProblem(start: string, end: string, today: string): PeriodProblem | null {
  const day = /^\d{4}-\d{2}-\d{2}$/;
  if (!day.test(start) || !day.test(end) || Number.isNaN(Date.parse(start)) || Number.isNaN(Date.parse(end)))
    return "missing";
  if (end < start) return "order";
  if (start < "2000-01-01") return "tooEarly";
  if (start > today) return "future";
  const days = (Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86_400_000;
  if (days > MAX_REPORT_DAYS) return "tooLong";
  return null;
}

/** Share of work due in the period that is finished now, as a whole percentage; null if none was due. */
export function finishedShare(finished: number, due: number): number | null {
  return due > 0 ? Math.round((finished / due) * 100) : null;
}
