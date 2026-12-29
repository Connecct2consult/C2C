import type { IconName } from "@/components/site/icons";

/** Message keys under "app" (messages/<locale>.json) used by the menu and the breadcrumb trail. */
export type NavLabel =
  | "navHome"
  | "navOverview"
  | "navMembers"
  | "navClients"
  | "navProjects"
  | "navRequests"
  | "navDeliverables"
  | "navReports"
  | "navFiles"
  | "navFinance"
  | "navCredits"
  | "navCommand"
  | "navTeam"
  | "navApprovals"
  | "navMetrics"
  | "navNew"
  | "navDetails"
  | "navNotes"
  | "navSettings"
  | "navSupport"
  | "navSecurity"
  | "navStaffHome"
  | "navStaffOrgs"
  | "navStaffEnquiries"
  | "navStaffSales"
  | "navStaffSupport"
  | "navStaffAdmin"
  | "navStaffAudit"
  | "navStaffAI"
  | "navStaffAgents"
  | "navStaffPlans"
  | "navNotifications"
  | "navSearch";

export type NavItem = {
  label: NavLabel;
  href: string;
  icon: IconName;
  requires?: string;
  /** Company menu only: the small heading this screen sits under (none: the top of the menu). */
  section?: NavSection;
};

export type NavSection = "records" | "company";

/** Only screens that actually exist are listed (spec Part 4.3: no decorative navigation).
 *  Later phases add Approvals, Knowledge, Billing, etc. */
export function orgNav(orgId: string): NavItem[] {
  return [
    { label: "navOverview", href: `/app/orgs/${orgId}`, icon: "layers" },
    { label: "navCommand", href: `/app/orgs/${orgId}/command`, icon: "spark", requires: "tasks.read" },
    { label: "navTeam", href: `/app/orgs/${orgId}/team`, icon: "users", requires: "tasks.read" },
    { label: "navApprovals", href: `/app/orgs/${orgId}/approvals`, icon: "clipboard", requires: "tasks.create" },
    { label: "navClients", href: `/app/orgs/${orgId}/clients`, icon: "handshake", requires: "business.read", section: "records" },
    { label: "navProjects", href: `/app/orgs/${orgId}/projects`, icon: "briefcase", requires: "business.read", section: "records" },
    { label: "navRequests", href: `/app/orgs/${orgId}/requests`, icon: "message", requires: "business.read", section: "records" },
    { label: "navDeliverables", href: `/app/orgs/${orgId}/deliverables`, icon: "check", requires: "business.read", section: "records" },
    { label: "navReports", href: `/app/orgs/${orgId}/reports`, icon: "chart", requires: "business.read", section: "records" },
    { label: "navFiles", href: `/app/orgs/${orgId}/files`, icon: "file", requires: "knowledge.read", section: "records" },
    { label: "navFinance", href: `/app/orgs/${orgId}/finance`, icon: "calculator", requires: "finance.records.read", section: "records" },
    { label: "navCredits", href: `/app/orgs/${orgId}/credits`, icon: "coins", requires: "billing.read", section: "company" },
    { label: "navMembers", href: `/app/orgs/${orgId}/members`, icon: "users", requires: "members.read", section: "company" },
    { label: "navSupport", href: `/app/orgs/${orgId}/support`, icon: "eye", requires: "support.manage", section: "company" },
    { label: "navSettings", href: `/app/orgs/${orgId}/settings`, icon: "sliders", requires: "org.update", section: "company" },
  ];
}

/** C2C staff area. Shown only to people holding a platform role; the API checks every request. */
export function platformNav(): NavItem[] {
  return [
    { label: "navStaffHome", href: "/app/platform", icon: "shield" },
    { label: "navStaffOrgs", href: "/app/platform/orgs", icon: "building", requires: "platform.orgs.read" },
    { label: "navStaffSales", href: "/app/platform/sales", icon: "target", requires: "platform.sales.read" },
    { label: "navStaffEnquiries", href: "/app/platform/enquiries", icon: "mail", requires: "platform.enquiries.read" },
    { label: "navStaffSupport", href: "/app/platform/support", icon: "eye", requires: "platform.support_access" },
    { label: "navStaffAI", href: "/app/platform/ai", icon: "spark", requires: "platform.audit.read" },
    { label: "navStaffAgents", href: "/app/platform/agents", icon: "users", requires: "platform.agents.manage" },
    { label: "navStaffPlans", href: "/app/platform/plans", icon: "coins", requires: "platform.config.manage" },
    { label: "navStaffAdmin", href: "/app/platform/admin", icon: "cpu", requires: "platform.users.manage" },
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
  sales: "navStaffSales",
  support: "navStaffSupport",
  admin: "navStaffAdmin",
  audit: "navStaffAudit",
  ai: "navStaffAI",
  agents: "navStaffAgents",
  plans: "navStaffPlans",
};
const ORG_PAGES: Record<string, NavLabel> = {
  members: "navMembers",
  settings: "navSettings",
  support: "navSupport",
  clients: "navClients",
  projects: "navProjects",
  requests: "navRequests",
  deliverables: "navDeliverables",
  reports: "navReports",
  files: "navFiles",
  finance: "navFinance",
  credits: "navCredits",
  command: "navCommand",
  team: "navTeam",
  approvals: "navApprovals",
};

/** Trail for an /app address. The last step has no link (it is the page you are on).
 *  `orgNames` maps organisation ids the person belongs to onto their names. */
export function appBreadcrumbs(pathname: string, orgNames: Readonly<Record<string, string>>): Crumb[] {
  const parts = pathname.replace(/\/+$/, "").split("/").filter(Boolean); // ["app", ...]
  const trail: Crumb[] = [{ label: "navHome", href: "/app" }];
  const [, section, id, page, sub] = parts;

  if (section === "security") trail.push({ label: "navSecurity" });
  else if (section === "notifications") trail.push({ label: "navNotifications" });
  else if (section === "search") trail.push({ label: "navSearch" });
  else if (section === "metrics") trail.push({ label: "navMetrics" });
  else if (section === "platform") {
    trail.push({ label: "navStaffHome", href: "/app/platform" });
    if (id && STAFF_PAGES[id] && page) {
      // A record inside a staff list (e.g. a lead): the list links back, then "New" or "Details".
      trail.push({ label: STAFF_PAGES[id], href: `/app/platform/${id}` });
      trail.push({ label: page === "new" ? "navNew" : "navDetails" });
    } else if (id && STAFF_PAGES[id]) trail.push({ label: STAFF_PAGES[id] });
  } else if (section === "orgs" && id && !page) {
    if (orgNames[id]) trail.push({ text: orgNames[id] }); // the company overview
  } else if (section === "orgs" && id && page && ORG_PAGES[page]) {
    if (orgNames[id]) trail.push({ text: orgNames[id], href: `/app/orgs/${id}` });
    if (sub) {
      // A record inside a list: the list links back, then "New" or "Details".
      trail.push({ label: ORG_PAGES[page], href: `/app/orgs/${id}/${page}` });
      trail.push({ label: sub === "new" ? "navNew" : sub === "notes" ? "navNotes" : "navDetails" });
    } else trail.push({ label: ORG_PAGES[page] });
  }

  const last = trail[trail.length - 1];
  trail[trail.length - 1] = "label" in last ? { label: last.label } : { text: last.text };
  return trail;
}

/** Read permissions by role, for showing/hiding UI only (mirrors the backend seed). */
const BUSINESS_ALL = ["business.read", "business.write", "business.delete"];
const TASKS = ["tasks.read", "tasks.create"];
const FILES_ALL = ["knowledge.read", "knowledge.manage"];
const DECIDE = "approvals.decide";
const FINANCE_ALL = ["finance.records.read", "finance.records.write"];
const ROLE_UI_PERMISSIONS: Record<string, string[]> = {
  org_owner: [
    "members.read",
    "members.invite",
    "members.manage_roles",
    "members.remove",
    "org.update",
    "org.delete",
    "billing.read",
    "support.manage",
    "settings.manage",
    DECIDE,
    ...FILES_ALL,
    ...BUSINESS_ALL,
    ...FINANCE_ALL,
    ...TASKS,
  ],
  org_admin: [
    "members.read",
    "members.invite",
    "members.manage_roles",
    "members.remove",
    "org.update",
    "billing.read",
    "support.manage",
    "settings.manage",
    DECIDE,
    ...FILES_ALL,
    ...BUSINESS_ALL,
    ...FINANCE_ALL,
    ...TASKS,
  ],
  finance_manager: [
    "members.read",
    "billing.read",
    "business.read",
    "business.write",
    "knowledge.read",
    DECIDE,
    ...FINANCE_ALL,
    ...TASKS,
  ],
  department_manager: ["members.read", ...BUSINESS_ALL, ...FILES_ALL, DECIDE, ...TASKS],
  standard_employee: ["members.read", "business.read", "business.write", "knowledge.read", ...TASKS],
  read_only_viewer: ["members.read", "business.read", "knowledge.read", "tasks.read"],
};

export function uiPermissions(role: string): ReadonlySet<string> {
  return new Set(ROLE_UI_PERMISSIONS[role] ?? []);
}
