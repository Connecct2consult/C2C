import type { ApiSchemas } from "@/lib/types";

export type AppNotification = ApiSchemas["NotificationOut"];
export type NotificationKind = AppNotification["kind"];

/** Every kind, in the order the settings list shows them. Staff kinds are offered to staff only. */
export const NOTIFICATION_KINDS: readonly NotificationKind[] = [
  "request.created",
  "request.status",
  "deliverable.delivered",
  "member.role",
  "support.granted",
  "support.ended",
  "support.viewed",
  "approval.requested",
  "approval.decided",
  "staff.enquiry",
  "staff.lead_assigned",
];

export const NOTIFICATIONS_PAGE_SIZE = 30;

/** Message key under "notifications.kind" (the key uses "_" because next-intl treats "." as nesting). */
export function kindKey(kind: NotificationKind): string {
  return kind.replace(".", "_");
}

/** Where "Open" takes you. Pages check access again, so a stale link shows "not found", never data. */
export function notificationHref(n: Pick<AppNotification, "kind" | "org_id" | "entity_id">): string {
  const org = n.org_id ? `/app/orgs/${n.org_id}` : null;
  switch (n.kind) {
    case "request.created":
    case "request.status":
      return org && n.entity_id ? `${org}/requests/${n.entity_id}` : (org ?? "/app");
    case "deliverable.delivered":
      return org && n.entity_id ? `${org}/deliverables/${n.entity_id}` : (org ?? "/app");
    case "member.role":
      return org ?? "/app";
    case "support.granted":
    case "support.ended":
    case "support.viewed":
      return org ? `${org}/support` : "/app";
    case "approval.requested":
    case "approval.decided":
      return org && n.entity_id ? `${org}/approvals/${n.entity_id}` : (org ?? "/app");
    case "staff.enquiry":
      return "/app/platform/enquiries";
    case "staff.lead_assigned":
      return n.entity_id ? `/app/platform/sales/${n.entity_id}` : "/app/platform/sales";
  }
}

/** Only addresses inside the signed-in app may be opened from a notification (no open redirects). */
export function safeAppPath(path: string): string {
  return /^\/app(\/[A-Za-z0-9\-/]*)?$/.test(path) && !path.includes("//") ? path : "/app/notifications";
}

/** Badge text: exact up to 99. */
export function badge(count: number): string {
  return count > 99 ? "99+" : String(count);
}
