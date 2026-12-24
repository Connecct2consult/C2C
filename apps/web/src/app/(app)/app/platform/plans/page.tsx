import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import type { Plan } from "@/lib/plans";
import { StaffMfaNotice, requireStaff } from "../staff";
import { PlanForm } from "./plan-form";

export async function generateMetadata() {
  return { title: (await getTranslations("plans"))("title") };
}

async function Plans() {
  const me = await requireStaff("platform.config.manage");
  const t = await getTranslations("plans");
  const plans = me.mfa_verified ? await api<Plan[]>("/v1/platform/plans") : null;
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-3xl text-sm text-text-muted">{t("intro")}</p>
      </div>
      {plans === null ? (
        <StaffMfaNotice />
      ) : (
        plans.map((p) => (
          <section key={p.key} aria-labelledby={`plan-${p.key}`} className="flex flex-col gap-4 rounded-2xl glass-card p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id={`plan-${p.key}`} className="text-lg font-medium">
                {p.name}
              </h2>
              <p className="text-sm text-text-muted">{t("companies", { n: p.companies })}</p>
            </div>
            {p.monthly_credits === null ? <p className="text-sm text-danger">{t("creditsMissing")}</p> : null}
            <PlanForm plan={p} />
          </section>
        ))
      )}
    </div>
  );
}

export default function PlansPage() {
  return (
    <Suspense fallback={<LoadingText ns="plans" k="loading" />}>
      <Plans />
    </Suspense>
  );
}
