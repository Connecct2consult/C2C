import type { components } from "./api-types";

type ApiSchemas = components["schemas"];

export type Approval = ApiSchemas["ApprovalOut"];
export type ApprovalDetail = ApiSchemas["ApprovalDetail"];
export type ApprovalPolicy = ApiSchemas["PolicyOut"];
export type ApprovalStatus = Approval["status"];

/** The statuses people can filter the list by, in the order shown. */
export const APPROVAL_FILTERS = ["pending", "executed", "failed", "rejected", "changes_requested", "restricted"] as const;
export type ApprovalFilter = (typeof APPROVAL_FILTERS)[number];

export function isApprovalFilter(value: unknown): value is ApprovalFilter {
  return typeof value === "string" && (APPROVAL_FILTERS as readonly string[]).includes(value);
}

/** Colour of a status badge (success, problem, waiting, neutral). */
export function approvalTone(status: ApprovalStatus): string {
  switch (status) {
    case "executed":
    case "approved":
      return "bg-success/10 text-success";
    case "failed":
    case "rejected":
    case "restricted":
      return "bg-danger/10 text-danger";
    case "pending":
    case "changes_requested":
      return "bg-accent/10 text-accent";
    default:
      return "bg-surface-muted text-text-muted";
  }
}

export const COMMENT_MAX = 1000;

/** Problem with a decision comment, or null. Asking for changes needs a comment saying what to change. */
export function commentProblem(decision: string, comment: string): "needed" | "long" | null {
  if (comment.length > COMMENT_MAX) return "long";
  if (decision === "changes_requested" && comment.trim().length < 3) return "needed";
  return null;
}
