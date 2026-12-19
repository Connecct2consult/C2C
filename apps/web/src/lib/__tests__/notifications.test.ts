import { describe, expect, it } from "vitest";
import { NOTIFICATION_KINDS, badge, kindKey, notificationHref, safeAppPath } from "../notifications";

const ORG = "11111111-1111-4111-8111-111111111111";
const ID = "22222222-2222-4222-8222-222222222222";

describe("notifications", () => {
  it("links each kind to the page it is about", () => {
    const href = (kind: (typeof NOTIFICATION_KINDS)[number], org: string | null = ORG) =>
      notificationHref({ kind, org_id: org, entity_id: ID });
    expect(href("request.created")).toBe(`/app/orgs/${ORG}/requests/${ID}`);
    expect(href("request.status")).toBe(`/app/orgs/${ORG}/requests/${ID}`);
    expect(href("deliverable.delivered")).toBe(`/app/orgs/${ORG}/deliverables/${ID}`);
    expect(href("member.role")).toBe(`/app/orgs/${ORG}`);
    for (const k of ["approval.requested", "approval.decided"] as const)
      expect(href(k)).toBe(`/app/orgs/${ORG}/approvals/${ID}`);
    for (const k of ["support.granted", "support.ended", "support.viewed"] as const)
      expect(href(k)).toBe(`/app/orgs/${ORG}/support`);
    expect(href("staff.enquiry", null)).toBe("/app/platform/enquiries");
    expect(href("staff.lead_assigned", null)).toBe(`/app/platform/sales/${ID}`);
    expect(notificationHref({ kind: "staff.lead_assigned", org_id: null, entity_id: null })).toBe("/app/platform/sales");
  });
  it("every link stays inside the app", () => {
    for (const kind of NOTIFICATION_KINDS)
      for (const org of [ORG, null]) {
        const h = notificationHref({ kind, org_id: org, entity_id: ID });
        expect(safeAppPath(h)).toBe(h);
      }
  });
  it("refuses addresses outside the app", () => {
    for (const bad of ["https://evil.example", "//evil.example", "/app//evil", "/login", "/app?next=x", "/app/../x"])
      expect(safeAppPath(bad)).toBe("/app/notifications");
  });
  it("names message keys and badges", () => {
    expect(kindKey("support.viewed")).toBe("support_viewed");
    expect(badge(0)).toBe("0");
    expect(badge(99)).toBe("99");
    expect(badge(100)).toBe("99+");
  });
});
