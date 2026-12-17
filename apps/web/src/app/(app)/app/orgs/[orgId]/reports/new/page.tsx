import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { uiPermissions } from "@/lib/navigation";
import { isoDay } from "@/lib/reports";
import type { Me } from "@/lib/types";
import { ReportForm } from "./report-form";

type Props = PageProps<"/app/orgs/[orgId]/reports/new">;

export async function generateMetadata() {
  return { title: (await getTranslations("reports"))("newTitle") };
}

async function NewReport({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership || !uiPermissions(membership.role).has("business.write")) notFound();
  const t = await getTranslations("reports");
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("newTitle")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("newIntro")}</p>
      </div>
      <section className="rounded-lg border border-border bg-surface p-6">
        <ReportForm orgId={orgId} today={isoDay(new Date())} />
      </section>
    </div>
  );
}

export default function NewReportPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="reports" k="loading" />}>
      <NewReport params={params} />
    </Suspense>
  );
}
