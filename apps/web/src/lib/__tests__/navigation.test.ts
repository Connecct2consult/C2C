import { describe, expect, it } from "vitest";
import { orgNav, platformNav, uiPermissions, visibleNav } from "../navigation";

describe("navigation", () => {
  it("shows members to roles that can read members", () => {
    const items = visibleNav(orgNav("o1"), uiPermissions("read_only_viewer"));
    expect(items.map((i) => i.label)).toEqual(["navOverview", "navMembers"]);
  });
  it("shows settings to owners and admins only", () => {
    for (const r of ["org_owner", "org_admin"])
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).toContain("navSettings");
    for (const r of ["finance_manager", "standard_employee", "read_only_viewer"])
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).not.toContain("navSettings");
    expect(uiPermissions("org_admin").has("org.delete")).toBe(false);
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
    expect(employee.map((i) => i.href)).toEqual(["/app/platform", "/app/platform/orgs"]);
    const admin = visibleNav(platformNav(), new Set(["platform.orgs.read", "platform.audit.read"]));
    expect(admin.map((i) => i.href)).toContain("/app/platform/audit");
  });
});
