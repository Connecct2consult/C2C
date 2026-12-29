import { describe, expect, it } from "vitest";
import { activeHref, appBreadcrumbs, orgNav, platformNav, uiPermissions, visibleNav } from "../navigation";

describe("activeHref", () => {
  const hrefs = ["/app", "/app/orgs/o1/members", "/app/platform", "/app/platform/orgs"];
  it("picks the most specific item the page sits under", () => {
    expect(activeHref("/app", hrefs)).toBe("/app");
    expect(activeHref("/app/orgs/o1/members", hrefs)).toBe("/app/orgs/o1/members");
    expect(activeHref("/app/platform/orgs", hrefs)).toBe("/app/platform/orgs");
    expect(activeHref("/app/platform/orgs/x", hrefs)).toBe("/app/platform/orgs");
  });
  it("does not match on a shared prefix that is not a path step", () => {
    expect(activeHref("/app/platformx", ["/app/platform"])).toBeUndefined();
  });
});

describe("appBreadcrumbs", () => {
  const names = { o1: "Acme Ltd" };
  it("home alone on the overview", () => {
    expect(appBreadcrumbs("/app", names)).toEqual([{ label: "navHome" }]);
  });
  it("company overview: Home, then the company's name", () => {
    expect(appBreadcrumbs("/app/orgs/o1", names)).toEqual([{ label: "navHome", href: "/app" }, { text: "Acme Ltd" }]);
  });
  it("organisation pages show the organisation's name, linking to its overview", () => {
    expect(appBreadcrumbs("/app/orgs/o1/members", names)).toEqual([
      { label: "navHome", href: "/app" },
      { text: "Acme Ltd", href: "/app/orgs/o1" },
      { label: "navMembers" },
    ]);
  });
  it("leaves out names of organisations the person does not belong to", () => {
    expect(appBreadcrumbs("/app/orgs/zz/settings", names)).toEqual([
      { label: "navHome", href: "/app" },
      { label: "navSettings" },
    ]);
  });
  it("staff pages sit under staff home", () => {
    expect(appBreadcrumbs("/app/platform/enquiries/", names)).toEqual([
      { label: "navHome", href: "/app" },
      { label: "navStaffHome", href: "/app/platform" },
      { label: "navStaffEnquiries" },
    ]);
    expect(appBreadcrumbs("/app/platform", names)).toEqual([{ label: "navHome", href: "/app" }, { label: "navStaffHome" }]);
  });
  it("a lead sits under the sales pipeline", () => {
    const lead = "/app/platform/sales/3f2b8a9e-1c4d-4e5f-9a6b-7c8d9e0f1a2b";
    expect(appBreadcrumbs(lead, names)).toEqual([
      { label: "navHome", href: "/app" },
      { label: "navStaffHome", href: "/app/platform" },
      { label: "navStaffSales", href: "/app/platform/sales" },
      { label: "navDetails" },
    ]);
    expect(appBreadcrumbs("/app/platform/sales/new", names).at(-1)).toEqual({ label: "navNew" });
  });
  it("a request in the Command Center", () => {
    const task = "/app/orgs/o1/command/3f2b8a9e-1c4d-4e5f-9a6b-7c8d9e0f1a2b";
    expect(appBreadcrumbs(task, names).slice(-2)).toEqual([
      { label: "navCommand", href: "/app/orgs/o1/command" },
      { label: "navDetails" },
    ]);
  });
  it("security page", () => {
    expect(appBreadcrumbs("/app/security", names)).toEqual([{ label: "navHome", href: "/app" }, { label: "navSecurity" }]);
  });
});

describe("navigation", () => {
  it("shows members to roles that can read members", () => {
    const items = visibleNav(orgNav("o1"), uiPermissions("read_only_viewer"));
    expect(items.map((i) => i.label)).toEqual([
      "navOverview",
      "navCommand",
      "navTeam",
      "navClients",
      "navProjects",
      "navRequests",
      "navDeliverables",
      "navReports",
      "navFiles",
      "navMembers",
    ]);
  });
  it("shows settings to owners and admins only", () => {
    for (const r of ["org_owner", "org_admin"])
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).toContain("navSettings");
    for (const r of ["finance_manager", "standard_employee", "read_only_viewer"])
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).not.toContain("navSettings");
    expect(uiPermissions("org_admin").has("org.delete")).toBe(false);
  });
  it("Command Center: every role sees it, the read-only viewer cannot send requests", () => {
    for (const r of ["org_owner", "org_admin", "finance_manager", "department_manager", "standard_employee"]) {
      expect(uiPermissions(r).has("tasks.create")).toBe(true);
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).toContain("navCommand");
    }
    expect(uiPermissions("read_only_viewer").has("tasks.read")).toBe(true);
    expect(uiPermissions("read_only_viewer").has("tasks.create")).toBe(false);
  });
  it("shows support access to owners and admins only", () => {
    for (const r of ["org_owner", "org_admin"])
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.href)).toContain("/app/orgs/o1/support");
    for (const r of ["finance_manager", "department_manager", "standard_employee", "read_only_viewer"])
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).not.toContain("navSupport");
  });
  it("names the notifications and search pages in the trail", () => {
    expect(appBreadcrumbs("/app/notifications", {})).toEqual([{ label: "navHome", href: "/app" }, { label: "navNotifications" }]);
    expect(appBreadcrumbs("/app/search", {})).toEqual([{ label: "navHome", href: "/app" }, { label: "navSearch" }]);
  });
  it("hides permissioned items for unknown roles", () => {
    expect(visibleNav(orgNav("o1"), uiPermissions("nope")).map((i) => i.label)).toEqual(["navOverview"]);
  });
  it("only owners and admins get invite UI", () => {
    for (const r of ["org_owner", "org_admin"]) expect(uiPermissions(r).has("members.invite")).toBe(true);
    for (const r of ["finance_manager", "standard_employee", "read_only_viewer"])
      expect(uiPermissions(r).has("members.invite")).toBe(false);
  });
});

describe("platformNav", () => {
  it("shows staff screens only for the permissions held", () => {
    const employee = visibleNav(platformNav(), new Set(["platform.orgs.read", "platform.support_access"]));
    expect(employee.map((i) => i.href)).toEqual(["/app/platform", "/app/platform/orgs", "/app/platform/support"]);
    const admin2 = visibleNav(platformNav(), new Set(["platform.users.manage"]));
    expect(admin2.map((i) => i.href)).toEqual(["/app/platform", "/app/platform/admin"]);
    const withEnquiries = visibleNav(platformNav(), new Set(["platform.enquiries.read"]));
    expect(withEnquiries.map((i) => i.href)).toContain("/app/platform/enquiries");
    const admin = visibleNav(platformNav(), new Set(["platform.orgs.read", "platform.audit.read"]));
    expect(admin.map((i) => i.href)).toContain("/app/platform/audit");
    expect(admin.map((i) => i.href)).toContain("/app/platform/ai");
    expect(admin.map((i) => i.href)).not.toContain("/app/platform/agents");
    const engineer = visibleNav(platformNav(), new Set(["platform.agents.manage"]));
    expect(engineer.map((i) => i.href)).toEqual(["/app/platform", "/app/platform/agents"]);
    expect(employee.map((i) => i.href)).not.toContain("/app/platform/sales");
    const sales = visibleNav(platformNav(), new Set(["platform.sales.read"]));
    expect(sales.map((i) => i.href)).toEqual(["/app/platform", "/app/platform/sales"]);
  });
});
