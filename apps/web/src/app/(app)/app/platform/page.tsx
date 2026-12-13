import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { STAFF_SCREENS, StaffMfaNotice, requireStaff } from "./staff";

export async function generateMetadata() {
  return { title: (await getTranslations("staff"))("homeTitle") };
}

async function StaffHome() {
  const me = await requireStaff();
  const t = await getTranslations("staff");
  const roles = await getTranslations("roles");
  const role = me.platform_role ?? "";
  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-semibold">{t("homeTitle")}</h1>
        <p className="text-text-muted">{t("yourRole", { role: roles.has(role) ? roles(role) : role })}</p>
      </div>
      {me.mfa_verified ? null : <StaffMfaNotice />}
      <p className="max-w-2xl text-sm">{t("rule")}</p>
      <section aria-labelledby="can" className="rounded-lg border border-border bg-surface p-6">
        <h2 id="can" className="mb-3 text-lg font-medium">
          {t("canTitle")}
        </h2>
        <ul className="flex list-disc flex-col gap-1 ps-5 text-sm">
          {me.platform_permissions.map((p) => {
            const key = `perm_${p.replaceAll(".", "_")}`; // message keys cannot contain dots
            const label = t.has(key) ? t(key) : p;
            const href = STAFF_SCREENS[p];
            return (
              <li key={p}>
                {href ? (
                  <Link href={href} className="text-accent">
                    {label}
                  </Link>
                ) : (
                  <>
                    {label} <span className="text-text-muted">{t("notBuilt")}</span>
                  </>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}

export default function StaffHomePage() {
  return (
    <Suspense fallback={<LoadingText ns="staff" k="loading" />}>
      <StaffHome />
    </Suspense>
  );
}
