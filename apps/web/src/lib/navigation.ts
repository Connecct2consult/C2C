import type { IconName } from "@/components/site/icons";

/** Message keys under "app" (messages/<locale>.json) used by the menu and the breadcrumb trail. */
export type NavLabel =
  | "navHome"
  | "navOverview"
  | "navMembers"
  | "navSettings"
  | "navSecurity"
  | "navStaffHome"
  | "navStaffOrgs"
  | "navStaffEnquiries"
  | "navStaffAudit";

export type NavItem = {
  label: NavLabel;
  href: string;
  icon: IconName;
  requires?: string;
};

/** Only screens that actually exist are listed (spec Part 4.3: no decorative navigation).
 *  Later phases add Command Center, Tasks, Approvals, Knowledge, Billing, etc. */
export function orgNav(orgId: string): NavItem[] {
  return [
    { label: "navOverview", href: "/app", icon: "layers" },
    { label: "navMembers", href: `/app/orgs/${orgId}/members`, icon: "users", requires: "members.read" },
    { label: "navSettings", href: `/app/orgs/${orgId}/settings`, icon: "key", requires: "org.update" },
  ];
}

/** C2C staff area. Shown only to people holding a platform role; the API checks every request. */
export function platformNav(): NavItem[] {
  return [
    { label: "navStaffHome", href: "/app/platform", icon: "shield" },
    { label: "navStaffOrgs", href: "/app/platform/orgs", icon: "building", requires: "platform.orgs.read" },
    { label: "navStaffEnquiries", href: "/app/platform/enquiries", icon: "mail", requires: "platform.enquiries.read" },
    { label: "navStaffAudit", href: "/app/platform/audit", icon: "clipboard", requires: "platform.audit.read" },
  ];
}

/** Hides items the role cannot use. Display only — the API enforces permissions regardless. */
export function visibleNav(items: NavItem[], permissions: ReadonlySet<string>): NavItem[] {
  return items.filter((i) => !i.requires || permissions.has(i.requires));
}

/** The menu item to highlight: the longest item address that the current page sits under. */
export function activeHref(pathname: string, hrefs: readonly string[]): string | undefined {
  const matches = hrefs.filter((h) => pathname === h || pathname.startsWith(`${h}/`));
  return matches.sort((a, b) => b.length - a.length)[0];
}

/** One step of the "Home › Company › Page" trail: a message key or a plain name (an organisation's). */
export type Crumb = { href?: string } & ({ label: NavLabel } | { text: string });

const STAFF_PAGES: Record<string, NavLabel> = {
  orgs: "navStaffOrgs",
  enquiries: "navStaffEnquiries",
  audit: "navStaffAudit",
};
const ORG_PAGES: Record<string, NavLabel> = { members: "navMembers", settings: "navSettings" };

/** Trail for an /app address. The last step has no link (it is the page you are on).
 *  `orgNames` maps organisation ids the person belongs to onto their names. */
export function appBreadcrumbs(pathname: string, orgNames: Readonly<Record<string, string>>): Crumb[] {
  const parts = pathname.replace(/\/+$/, "").split("/").filter(Boolean); // ["app", ...]
  const trail: Crumb[] = [{ label: "navHome", href: "/app" }];
  const [, section, id, page] = parts;

  if (section === "security") trail.push({ label: "navSecurity" });
  else if (section === "platform") {
    trail.push({ label: "navStaffHome", href: "/app/platform" });
    if (id && STAFF_PAGES[id]) trail.push({ label: STAFF_PAGES[id] });
  } else if (section === "orgs" && id && page && ORG_PAGES[page]) {
    if (orgNames[id]) trail.push({ text: orgNames[id] });
    trail.push({ label: ORG_PAGES[page] });
  }

  const last = trail[trail.length - 1];
  trail[trail.length - 1] = "label" in last ? { label: last.label } : { text: last.text };
  return trail;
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
