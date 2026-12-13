import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import Link from "next/link";
import { ApiError, api } from "@/lib/api";
import type { Me } from "@/lib/types";
import { uiPermissions } from "@/lib/navigation";
import { DeleteForm } from "./delete-form";
import { RenameForm } from "./rename-form";

type Org = { id: string; name: string; slug: string; role: string };

export async function generateMetadata() {
  return { title: (await getTranslations("settings"))("title") };
}

async function Settings({ params }: { params: PageProps<"/app/orgs/[orgId]/settings">["params"] }) {
  const { orgId } = await params;
  let org: Org;
  try {
    org = await api<Org>(`/v1/orgs/${orgId}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const perms = uiPermissions(org.role);
  if (!perms.has("org.update")) notFound(); // hide the page; the API refuses changes anyway
  const t = await getTranslations("settings");
  const me = perms.has("org.delete") ? await api<Me>("/v1/me") : null;

  return (
    <div className="flex flex-col gap-8">
      <div>
        <nav aria-label="Breadcrumb" className="text-sm text-text-muted">
          {org.name} / {t("title")}
        </nav>
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
      </div>
      <section aria-labelledby="details" className="rounded-lg border border-border bg-surface p-6">
        <h2 id="details" className="mb-4 text-lg font-medium">
          {t("detailsTitle")}
        </h2>
        <RenameForm orgId={org.id} name={org.name} />
        <dl className="mt-6 text-sm">
          <dt className="font-medium">{t("slugLabel")}</dt>
          <dd className="font-mono text-text-muted">{org.slug}</dd>
          <dd className="text-xs text-text-muted">{t("slugHint")}</dd>
        </dl>
      </section>
      {perms.has("org.delete") ? (
        <section aria-labelledby="danger" className="rounded-lg border border-danger/40 bg-surface p-6">
          <h2 id="danger" className="mb-1 text-lg font-medium text-danger">
            {t("dangerTitle")}
          </h2>
          <p className="mb-4 max-w-2xl text-sm text-text-muted">{t("dangerBody")}</p>
          {me?.mfa_verified ? (
            <DeleteForm orgId={org.id} name={org.name} />
          ) : (
            // The API refuses deletion without a two-factor session (403 mfa_required).
            <p role="note" className="text-sm">
              {t("mfaNeeded")}{" "}
              <Link href="/app/security" className="text-accent">
                {t("mfaLink")}
              </Link>
            </p>
          )}
        </section>
      ) : null}
    </div>
  );
}

export default function SettingsPage({ params }: PageProps<"/app/orgs/[orgId]/settings">) {
  return (
    <Suspense fallback={<LoadingText ns="settings" k="loading" />}>
      <Settings params={params} />
    </Suspense>
  );
}
