import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, apiRead } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDate, formatDateTime } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { REPORTS_PAGE_SIZE, type ReportPage } from "@/lib/reports";
import type { Me } from "@/lib/types";

type Props = PageProps<"/app/orgs/[orgId]/reports">;

export async function generateMetadata() {
  return { title: (await getTranslations("reports"))("title") };
}

async function Reports({ params, searchParams }: Props) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("business.read")) notFound();

  const sp = await searchParams;
  const raw = Array.isArray(sp.page) ? sp.page[0] : sp.page;
  const page = Math.max(1, Math.min(1000, Number.parseInt(raw ?? "", 10) || 1));
  let data: ReportPage;
  try {
    data = await apiRead<ReportPage>(
      `/v1/orgs/${orgId}/reports?limit=${REPORTS_PAGE_SIZE}&offset=${(page - 1) * REPORTS_PAGE_SIZE}`,
    );
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }

  const t = await getTranslations("reports");
  const app = await getTranslations("app");
  const base = `/app/orgs/${orgId}/reports`;
  const canWrite = perms.has("business.write");
  const pages = Math.max(1, Math.ceil(data.total / REPORTS_PAGE_SIZE));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
          <Link href="/app/metrics#reports" className="mt-1 inline-block text-sm text-navy hover:underline">
            {app("howCalculated")} →
          </Link>
        </div>
        {canWrite ? (
          <Link
            href={`${base}/new`}
            className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]"
          >
            {t("newReport")}
          </Link>
        ) : null}
      </div>

      {data.total === 0 ? (
        <p className="text-sm">{canWrite ? t("emptyWrite") : t("empty")}</p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("table")}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {(["colTitle", "colPeriod", "colMade"] as const).map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.items.map((r) => (
                <tr key={r.id} className="border-t border-border">
                  <td className="px-4 py-2">
                    <Link href={`${base}/${r.id}`} className="font-medium break-words text-navy hover:underline">
                      {r.title}
                    </Link>
                  </td>
                  <td className="px-4 py-2 whitespace-nowrap">
                    {t("period", { start: formatDate(r.period_start), end: formatDate(r.period_end) })}
                  </td>
                  <td className="px-4 py-2 whitespace-nowrap text-text-muted">{formatDateTime(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 ? (
        <nav className="flex items-center gap-4 text-sm" aria-label={t("table")}>
          {page > 1 ? (
            <Link href={`${base}?page=${page - 1}`} className="text-navy hover:underline">
              ← {t("previous")}
            </Link>
          ) : null}
          <span className="text-text-muted">{t("pageOf", { page, pages })}</span>
          {page < pages ? (
            <Link href={`${base}?page=${page + 1}`} className="text-navy hover:underline">
              {t("next")} →
            </Link>
          ) : null}
        </nav>
      ) : null}
    </div>
  );
}

export default function ReportsPage(props: Props) {
  return (
    <Suspense fallback={<LoadingText ns="reports" k="loading" />}>
      <Reports {...props} />
    </Suspense>
  );
}
