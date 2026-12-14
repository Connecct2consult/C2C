import type { components } from "./api-types";

/** API shapes, generated from the API's own OpenAPI description (`pnpm api:types` at the repo
 *  root regenerates `api-types.ts`; CI fails if it is out of date). Never edit them by hand. */
export type ApiSchemas = components["schemas"];
export type Membership = ApiSchemas["MembershipOut"];
export type Me = ApiSchemas["MeOut"];
export type Org = ApiSchemas["OrgOut"];
export type Member = ApiSchemas["MemberOut"];
export type Invite = ApiSchemas["InviteOut"];

/** Organisation roles a member can hold (mirrors the backend seed; display only — the API decides).
 *  Labels live in messages/<locale>.json under "roles". */
export const ORG_ROLES = [
  "org_owner",
  "org_admin",
  "finance_manager",
  "department_manager",
  "standard_employee",
  "read_only_viewer",
] as const;
export type OrgRole = (typeof ORG_ROLES)[number];

export function isOrgRole(key: string): key is OrgRole {
  return (ORG_ROLES as readonly string[]).includes(key);
}
