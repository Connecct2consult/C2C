import type { ApiSchemas } from "./types";

/** Company overview (Phase 3 step 3, spec Part 10). Every number shown here is a count of the
 *  organisation's own records from GET /v1/orgs/{id}/business/dashboard — nothing is estimated. */

export type BusinessDashboard = ApiSchemas["BusinessDashboard"];
export type DueItem = ApiSchemas["DueItem"];
type Summary = ApiSchemas["BusinessSummary"];

/** The four headline counts, which statuses each adds up, and the list it links to. */
export const DASHBOARD_CARDS = [
  { key: "activeClients", kind: "clients", from: "clients", statuses: ["active"], filter: "active" },
  { key: "openProjects", kind: "projects", from: "projects", statuses: ["planned", "active", "on_hold"] },
  {
    key: "openRequests",
    kind: "requests",
    from: "service_requests",
    statuses: ["submitted", "in_review", "in_progress"],
  },
  { key: "openDeliverables", kind: "deliverables", from: "deliverables", statuses: ["not_started", "in_progress"] },
] as const satisfies readonly {
  key: string;
  kind: string;
  from: keyof Summary;
  statuses: readonly string[];
  filter?: string;
}[];

export type DashboardCard = (typeof DASHBOARD_CARDS)[number];

export function cardCount(summary: Summary, card: DashboardCard): number {
  const counts = summary[card.from];
  return card.statuses.reduce((n, s) => n + (counts[s] ?? 0), 0);
}

/** Whole days from `today` to `due` (both YYYY-MM-DD, compared as UTC dates). */
export function daysUntil(due: string, today: string): number {
  return Math.round((Date.parse(`${due}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86_400_000);
}

export type DueState = { state: "overdue" | "today" | "soon"; days: number };

export function dueState(due: string, today: string): DueState {
  const days = daysUntil(due, today);
  if (days < 0) return { state: "overdue", days: -days };
  if (days === 0) return { state: "today", days: 0 };
  return { state: "soon", days };
}

/** Where a due item opens: its own record page. */
export function dueHref(orgId: string, item: DueItem): string {
  return `/app/orgs/${orgId}/${item.kind === "project" ? "projects" : "deliverables"}/${item.id}`;
}
