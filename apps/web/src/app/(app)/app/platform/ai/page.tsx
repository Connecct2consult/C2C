import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { FAILURE_KINDS, type AIRun, RUN_LIMIT, RUN_PERIODS, runListQuery, secondsBetween } from "@/lib/ai-runs";
import { api } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { TASK_STATUSES, statusKey, statusTone } from "@/lib/tasks";
import { StaffMfaNotice, requireStaff } from "../staff";

type Props = PageProps<"/app/platform/ai">;
const BASE = "/app/platform/ai";
const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

export async function generateMetadata() {
  return { title: (await getTranslations("aiWork"))("title") };
}

async function Runs({ searchParams }: Pick<Props, "searchParams">) {
  const me = await requireStaff("platform.audit.read");
  const t = await getTranslations("aiWork");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const qs = runListQuery(await searchParams);
  const runs = await api<AIRun[]>(`/v1/platform/ai/runs?${qs}`);
  const filtered = ["status", "failure_kind", "org_id"].some((k) => qs.has(k)) || qs.get("days") !== "7";
  const failed = runs.filter((r) => r.status === "failed").length;
  const units = runs.reduce((sum, r) => sum + r.units, 0);
  const companyHref = (id: string) => `${BASE}?${new URLSearchParams({ days: qs.get("days") ?? "7", org_id: id })}`;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>

      <form key={qs.toString()} method="get" action={BASE} aria-label={t("filters")} className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor="days" className="text-sm font-medium">
            {t("periodLabel")}
          </label>
          <select id="days" name="days" defaultValue={qs.get("days") ?? "7"} className={inputClass}>
            {RUN_PERIODS.map((p) => (
              <option key={p} value={p}>
                {t(`period.d${p}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="status" className="text-sm font-medium">
            {t("colStatus")}
          </label>
          <select id="status" name="status" defaultValue={qs.get("status") ?? ""} className={inputClass}>
            <option value="">{t("all")}</option>
            {TASK_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`status.${s}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="failure_kind" className="text-sm font-medium">
            {t("reasonLabel")}
          </label>
          <select id="failure_kind" name="failure_kind" defaultValue={qs.get("failure_kind") ?? ""} className={inputClass}>
            <option value="">{t("all")}</option>
            {FAILURE_KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`reason.${k}`)}
              </option>
            ))}
          </select>
        </div>
        {qs.has("org_id") ? <input type="hidden" name="org_id" value={qs.get("org_id") ?? ""} /> : null}
        <div className="flex items-center gap-3">
          <button
            type="submit"
            className="rounded-full border border-border-strong bg-surface px-5 py-2 text-sm font-medium text-navy transition-colors hover:bg-surface-muted active:scale-[0.98]"
          >
            {t("apply")}
          </button>
          {filtered ? (
            <Link href={BASE} className="text-sm text-text-muted hover:text-text">
              {t("clear")}
            </Link>
          ) : null}
        </div>
      </form>

      <p className="text-sm text-text-muted" role="status">
        {t("results", { count: runs.length, failed, units: formatNumber(Math.round(units)) })}
        {runs.length === RUN_LIMIT ? ` ${t("capped", { n: RUN_LIMIT })}` : null}
      </p>

      {runs.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-border-strong p-8 text-center text-sm text-text-muted">
          {filtered ? t("noMatch") : t("empty")}
        </p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("title")}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["colAsked", "colCompany", "colStatus", "colTook", "colCalls", "colUnits", "colCredits"].map((k) => (
                  <th key={k} scope="col" className="whitespace-nowrap px-4 py-2 text-start font-medium">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => {
                const took = secondsBetween(r.started_at, r.finished_at);
                return (
                  <tr key={r.task_id} className="border-t border-border align-top">
                    <th scope="row" className="whitespace-nowrap px-4 py-2 text-start font-medium">
                      <Link href={`${BASE}/${r.task_id}`} prefetch={false} className="text-navy hover:underline">
                        {formatDateTime(r.created_at)} UTC
                      </Link>
                      {r.simulated ? <span className="block text-xs font-normal text-text-muted">{t("simulated")}</span> : null}
                    </th>
                    <td className="px-4 py-2">
                      <Link href={companyHref(r.org_id)} prefetch={false} className="hover:underline">
                        {r.org_name}
                      </Link>
                    </td>
                    <td className="px-4 py-2">
                      <span className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${statusTone(r.status)}`}>
                        {t(`status.${statusKey(r.status)}`)}
                      </span>
                      {r.stalled ? <span className="mt-1 block text-xs text-danger">{t("stalled")}</span> : null}
                      {r.failure_kind ? (
                        <span className="mt-1 block text-xs text-text-muted">
                          {t.has(`reason.${r.failure_kind}`) ? t(`reason.${r.failure_kind}`) : r.failure_kind}
                        </span>
                      ) : null}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 tabular-nums">
                      {took === null ? "–" : t("seconds", { n: formatNumber(took) })}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 tabular-nums">
                      {/* Calls are recorded since 19 Dec 2026 (migration 0015); older requests only have totals. */}
                      {r.calls === 0 && r.units > 0 ? (
                        <span className="text-text-muted">{t("notRecorded")}</span>
                      ) : (
                        formatNumber(r.calls)
                      )}
                      {r.failed_calls > 0 ? (
                        <span className="block text-xs text-danger">{t("failedCalls", { count: r.failed_calls })}</span>
                      ) : null}
                    </td>
                    <td className="px-4 py-2 tabular-nums">{formatNumber(Math.round(r.units))}</td>
                    <td className="px-4 py-2 tabular-nums">{formatNumber(r.credits)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function StaffAIWorkPage({ searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="staff" k="loading" />}>
      <Runs searchParams={searchParams} />
    </Suspense>
  );
}
