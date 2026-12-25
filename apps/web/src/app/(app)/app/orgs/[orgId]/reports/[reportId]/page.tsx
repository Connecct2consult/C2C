import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDate, formatNumber } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import {
  REPORT_LISTS,
  type Report,
  finishedShare,
  itemHref,
} from "@/lib/reports";
import type { Me } from "@/lib/types";
import { DeleteReportForm } from "./delete-form";

type Props = PageProps<"/app/orgs/[orgId]/reports/[reportId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("reports"))("title") };
}

const box = "rounded-2xl glass-card p-5";
const CREATED = [
  ["requests", "requests_created"],
  ["projects", "projects_created"],
  ["deliverables", "deliverables_created"],
  ["clients", "clients_created"],
] as const;
const STATUS_KINDS = [
  "clients",
  "projects",
  "service_requests",
  "deliverables",
] as const;

function Counts({
  counts,
  label,
}: {
  counts: Record<string, number>;
  label: (k: string) => string;
}) {
  const entries = Object.entries(counts).sort(
    (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
  );
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {entries.map(([k, n]) => (
        <li key={k}>
          {label(k)}{" "}
          <span className="font-semibold tabular-nums">{formatNumber(n)}</span>
        </li>
      ))}
    </ul>
  );
}

async function ReportView({ params }: Pick<Props, "params">) {
  const { orgId, reportId } = await params;
  if (!isUuid(orgId) || !isUuid(reportId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  let report: Report;
  try {
    report = await api<Report>(`/v1/orgs/${orgId}/reports/${reportId}`);
  } catch (e) {
    if (e instanceof ApiError && [403, 404, 422].includes(e.status)) notFound();
    throw e;
  }

  const t = await getTranslations("reports");
  const b = await getTranslations("business");
  const app = await getTranslations("app");
  const { metrics: m, lists, truncated, generated_on } = report.content;
  const status = (k: string) =>
    b.has(`options.status.${k}`) ? b(`options.status.${k}`) : k;
  const how = (id: string) => (
    <Link
      href={`/app/metrics#${id}`}
      className="text-xs text-navy hover:underline"
    >
      {app("howCalculated")}
    </Link>
  );
  const due = (
    label: string,
    finished: number,
    total: number,
    onTime?: number | null,
    late?: number | null,
  ) => {
    const share = finishedShare(finished, total);
    return (
      <div>
        <p className="text-sm text-text-muted">{label}</p>
        <p className="font-display text-3xl text-navy tabular-nums">
          {formatNumber(total)}
        </p>
        <p className="text-xs text-text-muted">
          {share === null
            ? t("finishedNone")
            : t("finishedOf", { finished, due: total, share })}
        </p>
        {onTime != null && late != null && finished > 0 ? (
          <p className="text-xs text-text-muted">
            {t("onTimeLate", { onTime, late })}
          </p>
        ) : null}
      </div>
    );
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy break-words">
          {report.title}
        </h1>
        <p className="mt-1 text-sm">
          {t("period", {
            start: formatDate(report.period_start),
            end: formatDate(report.period_end),
          })}
        </p>
        <p className="text-sm text-text-muted">
          {t("madeOn", { date: formatDate(generated_on) })}
        </p>
      </div>

      <section aria-labelledby="rep-numbers" className="flex flex-col gap-4">
        <h2 id="rep-numbers" className="text-lg font-medium">
          {t("numbersTitle")}
        </h2>
        <div className={box}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="font-medium">{t("created")}</h3>
            {how("reports.created")}
          </div>
          <ul className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {CREATED.map(([kind, key]) => (
              <li key={kind}>
                <p className="text-sm text-text-muted">
                  {t(`createdKinds.${kind}`)}
                </p>
                <p className="font-display text-3xl text-navy tabular-nums">
                  {formatNumber(m[key])}
                </p>
              </li>
            ))}
          </ul>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div>
              <p className="mb-1 text-sm text-text-muted">{t("byCategory")}</p>
              {Object.keys(m.requests_by_category).length ? (
                <Counts
                  counts={m.requests_by_category}
                  label={(k) => b(`options.category.${k}`)}
                />
              ) : (
                <p className="text-sm">{t("noneInPeriod")}</p>
              )}
            </div>
            <div>
              <p className="mb-1 text-sm text-text-muted">{t("byPriority")}</p>
              {Object.keys(m.requests_by_priority).length ? (
                <Counts
                  counts={m.requests_by_priority}
                  label={(k) => b(`options.priority.${k}`)}
                />
              ) : (
                <p className="text-sm">{t("noneInPeriod")}</p>
              )}
            </div>
          </div>
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          <div className={box}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-medium">{t("dueTitle")}</h3>
              {how("reports.due")}
            </div>
            <div className="mt-3 grid grid-cols-2 gap-3">
              {due(
                t("dueProjects"),
                m.projects_due_finished,
                m.projects_due,
                m.projects_due_on_time,
                m.projects_due_late,
              )}
              {due(
                t("dueDeliverables"),
                m.deliverables_due_finished,
                m.deliverables_due,
                m.deliverables_due_on_time,
                m.deliverables_due_late,
              )}
            </div>
            {m.projects_due_on_time == null ? (
              <p className="mt-3 text-xs text-text-muted">
                {t("onTimeNotKept")}
              </p>
            ) : m.due_finished_day_unknown ? (
              <p className="mt-3 text-xs text-text-muted">
                {t("onTimeUnknown", { n: m.due_finished_day_unknown })}
              </p>
            ) : null}
          </div>
          <div className={box}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-medium">{t("overdueTitle")}</h3>
              {how("reports.overdue")}
            </div>
            <p
              className={`mt-3 font-display text-3xl text-navy tabular-nums ${m.overdue_open > 0 ? "text-danger" : ""}`}
            >
              {formatNumber(m.overdue_open)}
            </p>
            <p className="text-xs text-text-muted">{t("overdueHint")}</p>
          </div>
        </div>

        <div className={box}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="font-medium">{t("statusTitle")}</h3>
            {how("reports.status_now")}
          </div>
          <p className="text-xs text-text-muted">{t("statusHint")}</p>
          <dl className="mt-3 grid gap-3 sm:grid-cols-2">
            {STATUS_KINDS.map((k) => (
              <div key={k}>
                <dt className="text-sm text-text-muted">
                  {t(`kindsStatus.${k}`)}
                </dt>
                <dd>
                  {Object.keys(m.status_now[k]).length ? (
                    <Counts counts={m.status_now[k]} label={status} />
                  ) : (
                    <span className="text-sm">{t("listEmpty")}</span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section aria-labelledby="rep-lists" className="flex flex-col gap-4">
        <div>
          <h2 id="rep-lists" className="text-lg font-medium">
            {t("listsTitle")}
          </h2>
          <p className="text-sm text-text-muted">{t("listsIntro")}</p>
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          {REPORT_LISTS.map(({ name }) => {
            const items = lists[name];
            const dated = name === "due_in_period" || name === "overdue_open";
            return (
              <div key={name} className={box}>
                <h3 className="font-medium">
                  {t(`lists.${name}`)}{" "}
                  <span className="text-text-muted tabular-nums">
                    ({formatNumber(items.length)})
                  </span>
                </h3>
                {items.length === 0 ? (
                  <p className="mt-2 text-sm">{t("listEmpty")}</p>
                ) : (
                  <ul className="mt-2 divide-y divide-border">
                    {items.map((item) => (
                      <li key={`${item.kind}-${item.id}`} className="py-2">
                        <Link
                          href={itemHref(orgId, item)}
                          className="break-words text-navy hover:underline"
                        >
                          {item.title}
                        </Link>
                        <p className="text-xs text-text-muted">
                          {t(`kinds.${item.kind}`)} · {status(item.status)} ·{" "}
                          {dated
                            ? t("dueOn", { date: formatDate(item.date) })
                            : t("addedOn", { date: formatDate(item.date) })}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
                {truncated.includes(name) ? (
                  <p className="mt-2 text-xs text-text-muted">
                    {t("truncated")}
                  </p>
                ) : null}
              </div>
            );
          })}
        </div>
      </section>

      {perms.has("business.delete") ? (
        <section
          aria-labelledby="rep-delete"
          className={`${box} border-danger/40`}
        >
          <h2 id="rep-delete" className="mb-3 text-lg font-medium">
            {t("deleteTitle")}
          </h2>
          <DeleteReportForm orgId={orgId} reportId={report.id} />
        </section>
      ) : null}
    </div>
  );
}

export default function ReportPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="reports" k="loading" />}>
      <ReportView params={params} />
    </Suspense>
  );
}
