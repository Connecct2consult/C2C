import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { formatDateTime, formatMoney, formatNumber } from "@/lib/format";
import { type FounderOverview, STAGES, percent } from "@/lib/sales";
import { STAFF_SCREENS, StaffMfaNotice, requireStaff } from "./staff";

export async function generateMetadata() {
  return { title: (await getTranslations("staff"))("homeTitle") };
}

const OVERVIEW_PERMS = ["platform.orgs.read", "platform.enquiries.read", "platform.sales.read", "platform.audit.read"];
const LATER = ["revenue", "costs", "churn"] as const;

/** One figure and the rule that produced it (spec: every metric has a defined calculation). */
function Stat({ label, value, hint, href }: { label: string; value: string; hint: string; href?: string }) {
  const body = (
    <>
      <dt className="text-sm text-text-muted">{label}</dt>
      <dd className="mt-1 text-xl font-semibold break-words tabular-nums sm:text-2xl">{value}</dd>
      <dd className="mt-1 text-xs text-text-muted">{hint}</dd>
    </>
  );
  return (
    <div className="rounded-2xl glass-card">
      {href ? (
        <Link href={href} className="block h-full rounded-lg p-4 hover:bg-surface-muted">
          {body}
        </Link>
      ) : (
        <div className="p-4">{body}</div>
      )}
    </div>
  );
}

async function Overview({ data }: { data: FounderOverview }) {
  const t = await getTranslations("staff");
  const s = await getTranslations("sales");
  const { customers, enquiries, sales, ai, approvals } = data;
  const grid = "grid grid-cols-2 gap-3 lg:grid-cols-4";
  return (
    <div className="flex flex-col gap-8">
      {customers ? (
        <section aria-labelledby="ov-customers">
          <h2 id="ov-customers" className="mb-3 text-lg font-medium">
            {t("customersTitle")}
          </h2>
          <dl className={grid}>
            <Stat
              label={t("customersActive")}
              value={formatNumber(customers.active_organisations)}
              hint={t("customersActiveHint")}
              href="/app/platform/orgs"
            />
            <Stat label={t("customersMembers")} value={formatNumber(customers.active_members)} hint={t("customersMembersHint")} />
            <Stat
              label={t("customersNew")}
              value={formatNumber(customers.new_last_30_days)}
              hint={t("customersNewHint", { previous: customers.new_previous_30_days })}
            />
            <Stat label={t("customersClosed")} value={formatNumber(customers.closed_last_30_days)} hint={t("customersClosedHint")} />
          </dl>
        </section>
      ) : null}

      {enquiries ? (
        <section aria-labelledby="ov-enquiries">
          <h2 id="ov-enquiries" className="mb-3 text-lg font-medium">
            {t("enquiriesStatsTitle")}
          </h2>
          <dl className={grid}>
            <Stat
              label={t("enquiriesLast30")}
              value={formatNumber(enquiries.last_30_days)}
              hint={t("enquiriesLast30Hint", { previous: enquiries.previous_30_days })}
              href="/app/platform/enquiries"
            />
            <Stat
              label={t("enquiriesAwaiting")}
              value={formatNumber(enquiries.awaiting_reply)}
              hint={t("enquiriesAwaitingHint")}
              href="/app/platform/enquiries"
            />
          </dl>
        </section>
      ) : null}

      {sales ? (
        <section aria-labelledby="ov-sales">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="ov-sales" className="text-lg font-medium">
              {t("pipelineTitle")}
            </h2>
            <Link href="/app/platform/sales" className="text-sm text-navy hover:underline">
              {t("viewPipeline")}
            </Link>
          </div>
          <dl className={grid}>
            <Stat label={t("pipelineOpen")} value={formatNumber(sales.open_leads)} hint={t("pipelineOpenHint")} href="/app/platform/sales?open_only=true" />
            <Stat
              label={t("pipelineValue")}
              value={
                sales.open_value.length
                  ? sales.open_value.map((a) => formatMoney(a.amount, a.currency)).join(" · ")
                  : t("pipelineNoValue")
              }
              hint={t("pipelineValueHint")}
            />
            <Stat
              label={t("pipelineConversion")}
              value={percent(sales.conversion_last_90_days.rate) ?? t("pipelineConversionNone")}
              hint={t("pipelineConversionHint", {
                won: sales.conversion_last_90_days.won,
                lost: sales.conversion_last_90_days.lost,
              })}
            />
            <Stat
              label={t("pipelineFollowUps")}
              value={t("pipelineFollowUpsValue", { overdue: sales.follow_ups_overdue, soon: sales.follow_ups_next_7_days })}
              hint={t("pipelineFollowUpsHint")}
              href="/app/platform/sales?follow_up=overdue"
            />
            <Stat
              label={t("pipelineNew")}
              value={formatNumber(sales.new_last_30_days)}
              hint={t("pipelineNewHint", { previous: sales.new_previous_30_days })}
            />
          </dl>
          <h3 className="mt-5 mb-2 text-sm font-medium">{t("pipelineByStage")}</h3>
          <ul className="grid grid-cols-3 gap-2 sm:grid-cols-6">
            {STAGES.map((st) => (
              <li key={st}>
                <Link
                  href={`/app/platform/sales?stage=${st}`}
                  className="flex flex-col rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy hover:bg-surface-muted"
                >
                  <span className="text-text-muted">{s(`options.stage.${st}`)}</span>
                  <span className="text-lg font-medium text-navy tabular-nums">{formatNumber(sales.by_stage[st] ?? 0)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {ai ? (
        <section aria-labelledby="ov-ai">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="ov-ai" className="text-lg font-medium">
              {t("aiTitle")}
            </h2>
            <Link href="/app/platform/ai" className="text-sm text-navy hover:underline">
              {t("viewAiLog")}
            </Link>
          </div>
          <dl className={grid}>
            <Stat
              label={t("aiRequests")}
              value={formatNumber(ai.last_30_days.requests)}
              hint={t("aiRequestsHint", { previous: formatNumber(ai.previous_30_days.requests) })}
              href="/app/platform/ai?days=30"
            />
            <Stat
              label={t("aiSuccess")}
              value={percent(ai.success_rate) ?? t("aiNone")}
              hint={t("aiSuccessHint", { completed: formatNumber(ai.last_30_days.completed), failed: formatNumber(ai.last_30_days.failed) })}
              href="/app/platform/ai?status=failed&days=30"
            />
            <Stat label={t("aiCredits")} value={formatNumber(ai.last_30_days.credits)} hint={t("aiCreditsHint", { previous: formatNumber(ai.previous_30_days.credits) })} />
            <Stat
              label={t("aiPerTask")}
              value={ai.credits_per_completed === null || ai.credits_per_completed === undefined ? t("aiNone") : formatNumber(ai.credits_per_completed)}
              hint={t("aiPerTaskHint")}
            />
          </dl>
          {approvals ? (
            <dl className={`${grid} mt-3`}>
              <Stat
                label={t("approvalsPending")}
                value={formatNumber(approvals.pending)}
                hint={t("approvalsPendingHint", { companies: formatNumber(approvals.companies) })}
              />
              <Stat
                label={t("approvalsOld")}
                value={formatNumber(approvals.pending_over_2_days)}
                hint={approvals.oldest_pending_at ? t("approvalsOldHint", { date: formatDateTime(approvals.oldest_pending_at) }) : t("approvalsNoneHint")}
              />
            </dl>
          ) : null}
        </section>
      ) : null}

      <section aria-labelledby="ov-later" className="rounded-2xl border border-dashed border-border-strong p-6">
        <h2 id="ov-later" className="text-lg font-medium">
          {t("laterTitle")}
        </h2>
        <p className="mt-1 mb-3 max-w-2xl text-sm text-text-muted">{t("laterIntro")}</p>
        <ul className="flex flex-col gap-1 text-sm">
          {LATER.map((k) => (
            <li key={k} className="flex flex-wrap justify-between gap-x-4 border-t border-border py-2 first:border-t-0">
              <span>{t(`later.${k}.name`)}</span>
              <span className="text-text-muted">{t(`later.${k}.when`)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

async function StaffHome() {
  const me = await requireStaff();
  const t = await getTranslations("staff");
  const roles = await getTranslations("roles");
  const app = await getTranslations("app");
  const role = me.platform_role ?? "";
  const hasOverview = OVERVIEW_PERMS.some((p) => me.platform_permissions.includes(p));
  let data: FounderOverview | null = null;
  if (me.mfa_verified && hasOverview) {
    try {
      data = await api<FounderOverview>("/v1/platform/overview");
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 403)) throw e;
    }
  }
  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("overviewTitle")}</h1>
        <p className="text-text-muted">{t("yourRole", { role: roles.has(role) ? roles(role) : role })}</p>
        {data ? <p className="mt-1 text-sm text-text-muted">{t("overviewIntro")}</p> : null}
        {data ? (
          <Link href="/app/metrics#staff" className="mt-1 inline-block text-sm text-navy hover:underline">
            {app("howCalculated")} →
          </Link>
        ) : null}
      </div>
      {me.mfa_verified ? null : <StaffMfaNotice />}
      {data ? <Overview data={data} /> : me.mfa_verified && !hasOverview ? <p className="text-sm">{t("noSections")}</p> : null}
      <p className="max-w-2xl text-sm">{t("rule")}</p>
      <section aria-labelledby="can" className="rounded-2xl glass-card p-6">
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
