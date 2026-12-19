import { describe, expect, it } from "vitest";
import { COMMENT_MAX, approvalTone, commentProblem, isApprovalFilter } from "../approvals";
import { orgNav, uiPermissions, visibleNav } from "../navigation";

describe("approvals helpers", () => {
  it("accepts only known filters", () => {
    expect(isApprovalFilter("pending")).toBe(true);
    expect(isApprovalFilter("restricted")).toBe(true);
    expect(isApprovalFilter("approved")).toBe(false);
    expect(isApprovalFilter("pending'; drop")).toBe(false);
    expect(isApprovalFilter(undefined)).toBe(false);
    expect(isApprovalFilter(["pending"])).toBe(false);
  });

  it("colours statuses by meaning", () => {
    expect(approvalTone("executed")).toContain("success");
    expect(approvalTone("restricted")).toContain("danger");
    expect(approvalTone("failed")).toContain("danger");
    expect(approvalTone("pending")).toContain("accent");
  });

  it("asks for a comment when changes are requested", () => {
    expect(commentProblem("changes_requested", "  ")).toBe("needed");
    expect(commentProblem("changes_requested", "Use the July figures")).toBeNull();
    expect(commentProblem("approved", "")).toBeNull();
    expect(commentProblem("rejected", "x".repeat(COMMENT_MAX + 1))).toBe("long");
  });

  it("shows Approvals to people who send requests, and approval rights to the roles the API gives them", () => {
    for (const r of ["org_owner", "org_admin", "finance_manager", "department_manager", "standard_employee"])
      expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).toContain("navApprovals");
    expect(visibleNav(orgNav("o1"), uiPermissions("read_only_viewer")).map((i) => i.label)).not.toContain("navApprovals");
    for (const r of ["org_owner", "org_admin", "finance_manager", "department_manager"])
      expect(uiPermissions(r).has("approvals.decide")).toBe(true);
    for (const r of ["standard_employee", "read_only_viewer"]) expect(uiPermissions(r).has("approvals.decide")).toBe(false);
  });
});
