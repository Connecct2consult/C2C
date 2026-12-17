import { describe, expect, it } from "vitest";
import { appBreadcrumbs, orgNav, uiPermissions, visibleNav } from "../navigation";
import { REPORT_LISTS, finishedShare, itemHref, periodProblem, presetPeriod } from "../reports";

describe("report periods", () => {
  it("ready-made periods count back from today, across month and year ends", () => {
    expect(presetPeriod("last30", "2026-12-17")).toEqual({ start: "2026-11-18", end: "2026-12-17" });
    expect(presetPeriod("thisMonth", "2026-12-17")).toEqual({ start: "2026-12-01", end: "2026-12-17" });
    expect(presetPeriod("lastMonth", "2026-12-17")).toEqual({ start: "2026-11-01", end: "2026-11-30" });
    expect(presetPeriod("lastMonth", "2026-01-05")).toEqual({ start: "2025-12-01", end: "2025-12-31" });
    expect(presetPeriod("lastMonth", "2028-03-01")).toEqual({ start: "2028-02-01", end: "2028-02-29" });
  });

  it("checks the same rules as the API", () => {
    const today = "2026-12-17";
    expect(periodProblem("2026-12-01", "2026-12-17", today)).toBeNull();
    expect(periodProblem("2026-12-01", "2027-01-31", today)).toBeNull(); // may end in the future
    expect(periodProblem("2025-12-01", "2026-12-02", today)).toBeNull(); // 366 days
    expect(periodProblem("2025-12-01", "2026-12-03", today)).toBe("tooLong");
    expect(periodProblem("2026-12-10", "2026-12-09", today)).toBe("order");
    expect(periodProblem("2026-12-18", "2026-12-20", today)).toBe("future");
    expect(periodProblem("1999-12-31", "2000-01-01", today)).toBe("tooEarly");
    expect(periodProblem("", "2026-12-01", today)).toBe("missing");
    expect(periodProblem("2026-13-01", "2026-12-01", today)).toBe("missing");
  });
});

describe("report contents", () => {
  it("each record behind a number opens its own page", () => {
    expect(itemHref("o1", { kind: "request", id: "r1" })).toBe("/app/orgs/o1/requests/r1");
    expect(itemHref("o1", { kind: "client", id: "c1" })).toBe("/app/orgs/o1/clients/c1");
    expect(itemHref("o1", { kind: "project", id: "p1" })).toBe("/app/orgs/o1/projects/p1");
    expect(itemHref("o1", { kind: "deliverable", id: "d1" })).toBe("/app/orgs/o1/deliverables/d1");
  });

  it("finished share is a whole percentage, and absent when nothing was due", () => {
    expect(finishedShare(1, 3)).toBe(33);
    expect(finishedShare(2, 2)).toBe(100);
    expect(finishedShare(0, 0)).toBeNull();
  });

  it("every list points at a catalogue entry for reports", () => {
    for (const l of REPORT_LISTS) expect(l.metric.startsWith("reports.")).toBe(true);
    expect(new Set(REPORT_LISTS.map((l) => l.name)).size).toBe(REPORT_LISTS.length);
  });
});

describe("reports in the menu and trail", () => {
  it("every role that can read records sees Reports", () => {
    for (const role of ["org_owner", "standard_employee", "read_only_viewer"])
      expect(visibleNav(orgNav("o1"), uiPermissions(role)).map((i) => i.href)).toContain("/app/orgs/o1/reports");
    expect(visibleNav(orgNav("o1"), uiPermissions("nope")).map((i) => i.label)).not.toContain("navReports");
  });

  it("trail: company, Reports, then New or Details; and the metrics page", () => {
    expect(appBreadcrumbs("/app/orgs/o1/reports/r9", { o1: "Acme" })).toEqual([
      { label: "navHome", href: "/app" },
      { text: "Acme", href: "/app/orgs/o1" },
      { label: "navReports", href: "/app/orgs/o1/reports" },
      { label: "navDetails" },
    ]);
    expect(appBreadcrumbs("/app/orgs/o1/reports", { o1: "Acme" }).at(-1)).toEqual({ label: "navReports" });
    expect(appBreadcrumbs("/app/metrics", {})).toEqual([{ label: "navHome", href: "/app" }, { label: "navMetrics" }]);
  });
});
