export type Membership = { org_id: string; org_name: string; org_slug: string; role: string };
export type Me = { id: string; email: string; display_name: string | null; locale: string; memberships: Membership[] };
export type Member = { id: string; user_id: string; email: string; display_name: string | null; role: string; status: string };
export type Invite = { id: string; email: string; role: string; expires_at: string; accept_url: string | null; delivery: string };

/** Organisation roles a member can hold (mirrors the backend seed; display only — the API decides). */
export const ORG_ROLES: { key: string; label: string }[] = [
  { key: "org_owner", label: "Organization Owner" },
  { key: "org_admin", label: "Organization Administrator" },
  { key: "finance_manager", label: "Finance Manager" },
  { key: "department_manager", label: "Department Manager" },
  { key: "standard_employee", label: "Standard Employee" },
  { key: "read_only_viewer", label: "Read-only Viewer" },
];

export function roleLabel(key: string): string {
  return ORG_ROLES.find((r) => r.key === key)?.label ?? key;
}
