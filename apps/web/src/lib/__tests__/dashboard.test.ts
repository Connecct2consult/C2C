import { describe, expect, it } from "vitest";
import en from "../../../messages/en.json";
import { DASHBOARD_CARDS, cardCount, daysUntil, dueHref, dueState } from "../dashboard";
import { activeHref, orgNav } from "../navigation";

const summary = {
  clients: { active: 3, lead: 2, inactive: 1 },
  projects: { planned: 1, active: 2, on_hold: 1, completed: 5, cancelled: 1 },
  service_requests: { submitted: 1, in_review: 1, in_progress: 1, completed: 4, closed: 2 },
  deliverables: { not_started: 2, in_progress: 1, delivered: 3, accepted: 1 },
};

describe("dashboard counts", () => {
  it("add up only the open statuses, and are zero when there are no records", () => {
    const counts = Object.fromEntries(DASHBOARD_CARDS.map((c) => [c.key, cardCount(summary, c)]));
    expect(counts).toEqual({ activeClients: 3, openProjects: 4, openRequests: 3, openDeliverables: 3 });
    const none = { clients: {}, projects: {}, service_requests: {}, deliverables: {} };
    expect(DASHBOARD_CARDS.map((c) => cardCount(none, c))).toEqual([0, 0, 0, 0]);
  });
  it("every card has wording", () => {
    for (const c of DASHBOARD_CARDS) expect(en.dashboard.cards[c.key].label).toBeTruthy();
  });
});

describe("due dates", () => {
  it("counts whole days in UTC, across month ends", () => {
    expect(daysUntil("2027-01-02", "2026-12-31")).toBe(2);
    expect(daysUntil("2026-12-30", "2026-12-31")).toBe(-1);
  });
  it("says overdue, today or soon", () => {
    expect(dueState("2026-12-13", "2026-12-16")).toEqual({ state: "overdue", days: 3 });
    expect(dueState("2026-12-16", "2026-12-16")).toEqual({ state: "today", days: 0 });
    expect(dueState("2026-12-17", "2026-12-16")).toEqual({ state: "soon", days: 1 });
  });
  it("opens the item's own page", () => {
    const item = { kind: "deliverable" as const, id: "d1", title: "Pack", status: "in_progress", due_date: "2026-12-20" };
    expect(dueHref("o1", item)).toBe("/app/orgs/o1/deliverables/d1");
    expect(dueHref("o1", { ...item, kind: "project" })).toBe("/app/orgs/o1/projects/d1");
  });
});

describe("overview in the menu", () => {
  it("links to the company overview, highlighted only there", () => {
    const hrefs = orgNav("o1").map((i) => i.href);
    expect(hrefs[0]).toBe("/app/orgs/o1");
    expect(activeHref("/app/orgs/o1", hrefs)).toBe("/app/orgs/o1");
    expect(activeHref("/app/orgs/o1/clients/new", hrefs)).toBe("/app/orgs/o1/clients");
  });
});
