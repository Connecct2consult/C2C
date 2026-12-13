import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { LoadingText } from "@/components/loading";
import type { Me } from "@/lib/types";
import { CreateOrgForm } from "./create-org-form";

export async function generateMetadata() {
  return { title: (await getTranslations("app"))("navOverview") };
}

async function Overview() {
  const me = await api<Me>("/v1/me");
  const t = await getTranslations("app");
  const roles = await getTranslations("roles");
  return (
    <div className="flex flex-col gap-8">
      <section>
        <h1 className="text-2xl font-semibold">{me.display_name ? t("welcomeName", { name: me.display_name }) : t("welcome")}</h1>
        <p className="text-text-muted">{t("signedInAs", { email: me.email })}</p>
      </section>
      {!me.mfa_verified && (me.platform_role || me.memberships.some((m) => m.role === "org_owner")) ? (
        <section role="note" className="rounded-lg border border-accent/50 bg-surface p-4 text-sm">
          <p className="font-medium">{t("mfaPrompt")}</p>
          <Link href="/app/security" className="mt-1 inline-block text-accent">
            {t("mfaPromptLink")}
          </Link>
        </section>
      ) : null}
      {me.memberships.length > 0 ? (
        <section aria-labelledby="orgs">
          <h2 id="orgs" className="mb-3 text-lg font-medium">
            {t("yourOrgs")}
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {me.memberships.map((m) => (
              <li key={m.org_id} className="rounded-lg border border-border bg-surface p-4">
                <p className="font-medium">{m.org_name}</p>
                <p className="text-sm text-text-muted">{roles.has(m.role) ? roles(m.role) : m.role}</p>
                <Link href={`/app/orgs/${m.org_id}/members`} className="mt-2 inline-block text-sm text-accent">
                  {t("membersLink")}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section aria-labelledby="create" className="rounded-lg border border-border bg-surface p-6">
        <h2 id="create" className="mb-1 text-lg font-medium">
          {me.memberships.length ? t("createAnother") : t("createFirst")}
        </h2>
        <p className="mb-4 text-sm text-text-muted">{t("createHint")}</p>
        <CreateOrgForm />
      </section>
    </div>
  );
}

export default function AppHome() {
  return (
    <Suspense fallback={<LoadingText ns="app" k="loadingWorkspace" />}>
      <Overview />
    </Suspense>
  );
}
