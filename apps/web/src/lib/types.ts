export type Membership = { org_id: string; org_name: string; org_slug: string; role: string };
export type Me = {
  id: string;
  email: string;
  display_name: string | null;
  locale: string;
  memberships: Membership[];
  platform_role: string | null;
  platform_permissions: string[];
  /** This session passed two-factor sign-in. */
  mfa_verified: boolean;
};
export type Member = { id: string; user_id: string; email: string; display_name: string | null; role: string; status: string };
export type Invite = { id: string; email: string; role: string; expires_at: string; accept_url: string | null; delivery: string };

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
