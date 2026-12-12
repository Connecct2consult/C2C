import { describe, expect, it } from "vitest";
import { orgNav, uiPermissions, visibleNav } from "../navigation";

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
