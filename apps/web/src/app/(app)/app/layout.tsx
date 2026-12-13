import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ThemeToggle } from "@/components/theme";
import { Wordmark } from "@/components/wordmark";
import { api } from "@/lib/api";
import { orgNav, platformNav, uiPermissions, visibleNav } from "@/lib/navigation";
import type { Me } from "@/lib/types";
import { signOut } from "../../(auth)/actions";

async function Sidebar() {
  const me = await api<Me>("/v1/me");
  const t = await getTranslations("app");
  const c = await getTranslations("common");
  return (
    <>
      {me.platform_role ? (
        <nav aria-label={t("staffNav")}>
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-text-muted">{t("staffNav")}</p>
          <ul className="flex flex-col">
            {visibleNav(platformNav(), new Set(me.platform_permissions)).map((item) => (
              <li key={item.href}>
                <Link href={item.href} className="block rounded-md px-2 py-1.5 text-sm hover:bg-surface-muted">
                  {t(item.label)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}
      <nav aria-label={t("orgsNav")} className="flex flex-col gap-4">
        {me.memberships.length === 0 ? (
          <p className="text-sm text-text-muted">{t("noOrg")}</p>
        ) : (
          me.memberships.map((m) => (
            <div key={m.org_id}>
              <p className="mb-1 truncate text-xs font-semibold uppercase tracking-wide text-text-muted">{m.org_name}</p>
              <ul className="flex flex-col">
                {visibleNav(orgNav(m.org_id), uiPermissions(m.role)).map((item) => (
                  <li key={item.href}>
                    <Link href={item.href} className="block rounded-md px-2 py-1.5 text-sm hover:bg-surface-muted">
                      {t(item.label)}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))
        )}
      </nav>
      <div className="mt-auto flex flex-col gap-2 border-t border-border pt-4 text-sm">
        <span className="truncate text-text-muted" title={me.email}>
          {me.email}
        </span>
        <Link href="/app/security" className="text-text-muted hover:text-text">
          {t("navSecurity")}
        </Link>
        <form action={signOut}>
          <button type="submit" className="text-start text-text-muted hover:text-text">
            {c("logOut")}
          </button>
        </form>
      </div>
    </>
  );
}

export default function AppLayout({ children }: LayoutProps<"/app">) {
  return (
    <div className="flex min-h-screen">
      <aside className="flex w-64 shrink-0 flex-col gap-6 border-e border-border bg-surface p-4">
        <Wordmark href="/app" />
        <Suspense fallback={<LoadingText />}>
          <Sidebar />
        </Suspense>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex justify-end border-b border-border px-6 py-3">
          <ThemeToggle />
        </header>
        <main className="flex-1 px-6 py-8">{children}</main>
      </div>
    </div>
  );
}
