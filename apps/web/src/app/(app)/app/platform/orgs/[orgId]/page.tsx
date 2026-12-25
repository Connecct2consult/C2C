import Link from "next/link";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDate, formatNumber } from "@/lib/format";
import type { Plan } from "@/lib/plans";
import type { ApiSchemas } from "@/lib/types";
import { StaffMfaNotice, requireStaff } from "../../staff";
import { PlanForms } from "./plan-forms";

type Props = PageProps<"/app/platform/orgs/[orgId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("plans"))("companyPlan") };
}

/** One company's plan: what it is on, and start, change or end it. */
async function CompanyPlan({ params }: Props) {
  const { orgId } = await params;
  const me = await requireStaff("platform.config.manage");
  if (!isUuid(orgId) || !me.platform_permissions.includes("platform.orgs.read")) notFound();
  if (!me.mfa_verified) return <StaffMfaNotice />;
  const [orgs, plans] = await Promise.all([
    api<ApiSchemas["OrgDirectoryEntry"][]>("/v1/platform/orgs"),
    api<Plan[]>("/v1/platform/plans"),
  ]);
  const org = orgs.find((o) => o.id === orgId);
  if (!org || org.deleted_at) notFound();
  const t = await getTranslations("plans");
  const credit = (n: number) => formatNumber(Math.round(n * 1000) / 1000);
  return (
    <div className="flex flex-col gap-6">
      <h1 className="font-display text-3xl text-navy">{org.name}</h1>
      <section aria-labelledby="company-plan" className="rounded-2xl glass-card p-5">
        <h2 id="company-plan" className="text-lg font-medium">
          {t("companyPlan")}: {org.plan_name ?? t("noPlan")}
        </h2>
        {org.plan_name && org.plan_credits != null && org.plan_next_credits_at ? (
          <p className="mt-1 text-sm">{t("nextShort", { n: credit(org.plan_credits), date: formatDate(org.plan_next_credits_at) })}</p>
        ) : null}
        <p className="mt-1 text-sm text-text-muted">{t("balanceNow", { n: credit(org.credits_balance ?? 0) })}</p>
        <div className="mt-4">
          <PlanForms
            orgId={org.id}
            idempotencyKey={crypto.randomUUID()}
            plans={plans.filter((p) => p.available).map(({ key, name }) => ({ key, name }))}
            current={org.plan_name ?? null}
            features={org.plan_features ?? null}
          />
        </div>
      </section>
      <Link href="/app/platform/orgs" className="text-sm text-navy hover:underline">
        ← {t("backToList")}
      </Link>
    </div>
  );
}

export default function CompanyPlanPage(props: Props) {
  return (
    <Suspense fallback={<LoadingText ns="plans" k="loading" />}>
      <CompanyPlan {...props} />
    </Suspense>
  );
}
