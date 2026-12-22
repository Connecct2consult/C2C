import { describe, expect, it } from "vitest";
import { appBreadcrumbs, orgNav, uiPermissions, visibleNav } from "../navigation";

describe("Credits & usage in the menu and trail", () => {
  it("only roles that may see billing get it (as on the server: owner, admin, finance manager)", () => {
    const sees = (role: string) => visibleNav(orgNav("o1"), uiPermissions(role)).some((i) => i.label === "navCredits");
    for (const role of ["org_owner", "org_admin", "finance_manager"]) expect(sees(role)).toBe(true);
    for (const role of ["department_manager", "standard_employee", "read_only_viewer", "nope"])
      expect(sees(role)).toBe(false);
  });

  it("trail: company, then Credits & usage", () => {
    expect(appBreadcrumbs("/app/orgs/o1/credits", { o1: "Acme" })).toEqual([
      { label: "navHome", href: "/app" },
      { text: "Acme", href: "/app/orgs/o1" },
      { label: "navCredits" },
    ]);
  });
});
