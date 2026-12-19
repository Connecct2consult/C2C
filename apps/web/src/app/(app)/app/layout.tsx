import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { AppBreadcrumbs, AppFrame, NavGroups, type ShellNavGroup } from "@/components/app/app-shell";
import { HeaderSearch, NotificationBell } from "@/components/app/header-tools";
import { LoadingText } from "@/components/loading";
import { ThemeIconButton, ThemeToggle } from "@/components/theme";
import { Wordmark } from "@/components/wordmark";
import { api } from "@/lib/api";
import { type NavLabel, orgNav, platformNav, uiPermissions, visibleNav } from "@/lib/navigation";
import type { Me } from "@/lib/types";
import { signOut } from "../../(auth)/actions";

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
  navCommand: true,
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
  for (const m of me.memberships)
    groups.push({
      title: m.org_name,
      label: t("orgMenu", { name: m.org_name }),
      items: visibleNav(orgNav(m.org_id), uiPermissions(m.role)).map((i) => ({
        href: i.href,
        icon: i.icon,
        text: t(i.label),
      })),
    });

  return (
    <>
      <div className="flex flex-col gap-5">
        {me.memberships.length === 0 ? <p className="px-2 text-sm text-text-muted">{t("noOrg")}</p> : null}
        <NavGroups groups={groups} />
      </div>
      <div className="mt-auto flex flex-col gap-1 border-t border-border pt-4 text-sm">
        <span className="truncate px-2 pb-1 text-text-muted" title={me.email}>
          {me.email}
        </span>
        <Link href="/app/security" className="rounded-md px-2 py-1.5 text-text-muted hover:bg-surface-muted hover:text-text">
          {t("navSecurity")}
        </Link>
        <form action={signOut}>
          <button
            type="submit"
            className="w-full rounded-md px-2 py-1.5 text-start text-text-muted hover:bg-surface-muted hover:text-text"
          >
            {c("logOut")}
          </button>
        </form>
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
      <AppFrame
        labels={{ openMenu: t("openMenu"), closeMenu: t("closeMenu") }}
        sidebar={
          <>
            <Wordmark href="/app" />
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
