/** `label` is a message key under "app" (messages/<locale>.json). */
export type NavItem = {
  label: "navOverview" | "navMembers" | "navSettings" | "navStaffHome" | "navStaffOrgs" | "navStaffAudit";
  href: string;
  requires?: string;
};

/** Only screens that actually exist are listed (spec Part 4.3: no decorative navigation).
 *  Later phases add Command Center, Tasks, Approvals, Knowledge, Billing, etc. */
export function orgNav(orgId: string): NavItem[] {
  return [
    { label: "navOverview", href: "/app" },
    { label: "navMembers", href: `/app/orgs/${orgId}/members`, requires: "members.read" },
    { label: "navSettings", href: `/app/orgs/${orgId}/settings`, requires: "org.update" },
  ];
}

/** C2C staff area. Shown only to people holding a platform role; the API checks every request. */
export function platformNav(): NavItem[] {
  return [
    { label: "navStaffHome", href: "/app/platform" },
    { label: "navStaffOrgs", href: "/app/platform/orgs", requires: "platform.orgs.read" },
    { label: "navStaffAudit", href: "/app/platform/audit", requires: "platform.audit.read" },
  ];
}

/** Hides items the role cannot use. Display only — the API enforces permissions regardless. */
export function visibleNav(items: NavItem[], permissions: ReadonlySet<string>): NavItem[] {
  return items.filter((i) => !i.requires || permissions.has(i.requires));
}

/** Read permissions by role, for showing/hiding UI only (mirrors the backend seed). */
const ROLE_UI_PERMISSIONS: Record<string, string[]> = {
  org_owner: ["members.read", "members.invite", "members.manage_roles", "members.remove", "org.update", "org.delete"],
  org_admin: ["members.read", "members.invite", "members.manage_roles", "members.remove", "org.update"],
  finance_manager: ["members.read"],
  department_manager: ["members.read"],
  standard_employee: ["members.read"],
  read_only_viewer: ["members.read"],
};

export function uiPermissions(role: string): ReadonlySet<string> {
  return new Set(ROLE_UI_PERMISSIONS[role] ?? []);
}
