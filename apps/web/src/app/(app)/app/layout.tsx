import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { AppBreadcrumbs, AppFrame, NavGroups, type ShellNavGroup } from "@/components/app/app-shell";
import { ErrorListener } from "@/components/app/error-listener";
import { HeaderSearch, NotificationBell } from "@/components/app/header-tools";
import { LoadingText } from "@/components/loading";
import { Icon } from "@/components/site/icons";
import { ThemeIconButton, ThemeToggle } from "@/components/theme";
import { Wordmark } from "@/components/wordmark";
import { api } from "@/lib/api";
import { type NavLabel, orgNav, platformNav, uiPermissions, visibleNav } from "@/lib/navigation";
import type { Me } from "@/lib/types";

/** Every menu and breadcrumb label, translated once here. A Record, so TypeScript fails the build
 *  when a label is added to NavLabel but not here (the breadcrumb would show an empty step). */
const NAV_LABEL_KEYS: Record<NavLabel, true> = {
  navHome: true,
  navOverview: true,
  navMembers: true,
  navClients: true,
  navProjects: true,
  navRequests: true,
  navDeliverables: true,
  navReports: true,
  navFiles: true,
  navFinance: true,
  navCredits: true,
  navCommand: true,
  navTeam: true,
  navApprovals: true,
  navMetrics: true,
  navNew: true,
  navNotes: true,
  navDetails: true,
  navSettings: true,
  navSecurity: true,
  navStaffHome: true,
  navStaffOrgs: true,
  navStaffEnquiries: true,
  navStaffSales: true,
  navStaffSupport: true,
  navStaffAdmin: true,
  navSupport: true,
  navStaffAudit: true,
  navStaffAI: true,
  navStaffAgents: true,
  navStaffPlans: true,
  navNotifications: true,
  navSearch: true,
};
const NAV_LABELS = Object.keys(NAV_LABEL_KEYS) as NavLabel[];

async function Sidebar() {
  const me = await api<Me>("/v1/me");
  const t = await getTranslations("app");
  const c = await getTranslations("common");

  // Display only: every screen and API call checks permissions again.
  const groups: ShellNavGroup[] = [];
  if (me.platform_role)
    groups.push({
      title: t("staffNav"),
      label: t("staffNav"),
      items: visibleNav(platformNav(), new Set(me.platform_permissions)).map((i) => ({
        href: i.href,
        icon: i.icon,
        text: t(i.label),
      })),
    });
  const sections = { records: t("sectionRecords"), company: t("sectionCompany") };
  for (const m of me.memberships) {
    const perms = uiPermissions(m.role);
    groups.push({
      title: m.org_name,
      label: t("orgMenu", { name: m.org_name }),
      newTask: perms.has("tasks.create") ? `/app/orgs/${m.org_id}/command` : undefined,
      items: visibleNav(orgNav(m.org_id), perms).map((i) => ({
        href: i.href,
        icon: i.icon,
        text: t(i.label),
        section: i.section && sections[i.section],
      })),
    });
  }
  const name = me.display_name || me.email;
  const quiet =
    "flex flex-1 items-center justify-center gap-2 rounded-xl px-2 py-2 text-text-muted transition-colors hover:bg-navy/10 hover:text-navy";

  return (
    <>
      <div className="-mx-1 flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-1 pb-2 [scrollbar-color:var(--c2c-border-strong)_transparent] [scrollbar-width:thin]">
        {me.memberships.length === 0 ? <p className="px-2 text-sm text-text-muted">{t("noOrg")}</p> : null}
        <NavGroups groups={groups} newTask={t("newTask")} />
      </div>
      {/* Always in view, however long the menu is. */}
      <div className="shrink-0 rounded-2xl border border-border bg-navy/5 p-2 text-sm">
        <div className="flex items-center gap-2.5 px-1 pt-1 pb-2">
          <span
            aria-hidden
            className="inline-grid size-9 shrink-0 place-items-center rounded-xl bg-navy font-display text-sm text-bg uppercase"
          >
            {name.slice(0, 1)}
          </span>
          <span className="min-w-0">
            {me.display_name ? <span className="block truncate font-medium text-navy">{me.display_name}</span> : null}
            <span className="block truncate text-xs text-text-muted" title={me.email}>
              {me.email}
            </span>
          </span>
        </div>
        <div className="flex gap-1 border-t border-border pt-1">
          <Link href="/app/security" className={quiet}>
            <Icon name="shield" className="size-4" />
            {t("navSecurity")}
          </Link>
          <form action="/auth/signout" method="post" className="flex flex-1">
            <button type="submit" className={quiet}>
              <Icon name="logOut" className="size-4" />
              {c("logOut")}
            </button>
          </form>
        </div>
      </div>
    </>
  );
}

async function Trail() {
  const me = await api<Me>("/v1/me");
  const t = await getTranslations("app");
  const labels = Object.fromEntries(NAV_LABELS.map((k) => [k, t(k)])) as Record<NavLabel, string>;
  const orgNames = Object.fromEntries(me.memberships.map((m) => [m.org_id, m.org_name]));
  return <AppBreadcrumbs labels={labels} orgNames={orgNames} navLabel={t("breadcrumb")} />;
}

/** Frame for every signed-in page: side menu (slide-in on phones), top bar, breadcrumb trail. */
export default async function AppLayout({ children }: LayoutProps<"/app">) {
  const t = await getTranslations("app");
  return (
    <>
      <a
        href="#main"
        className="sr-only z-[60] rounded-md bg-navy px-4 py-2 text-sm text-bg focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        {t("skip")}
      </a>
      <ErrorListener />
      <AppFrame
        labels={{ openMenu: t("openMenu"), closeMenu: t("closeMenu") }}
        sidebar={
          <>
            <div className="shrink-0 px-2 pt-1">
              <Wordmark href="/app" />
            </div>
            <Suspense fallback={<LoadingText />}>
              <Sidebar />
            </Suspense>
          </>
        }
        topBar={
          <>
            <div className="lg:hidden">
              <Wordmark href="/app" compact />
            </div>
            <div className="ms-auto flex items-center gap-2">
              <HeaderSearch />
              <Suspense fallback={null}>
                <NotificationBell />
              </Suspense>
              <div className="sm:hidden">
                <ThemeIconButton label={t("toggleTheme")} />
              </div>
              <div className="max-sm:hidden">
                <ThemeToggle />
              </div>
            </div>
          </>
        }
        breadcrumbs={
          <Suspense fallback={null}>
            <Trail />
          </Suspense>
        }
      >
        {children}
      </AppFrame>
    </>
  );
}
