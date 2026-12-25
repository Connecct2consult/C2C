import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDate, formatDateTime, formatNumber } from "@/lib/format";
import type { ApiSchemas } from "@/lib/types";
import { StaffMfaNotice, requireStaff } from "../staff";

type Health = ApiSchemas["SystemHealth"];
type Switches = ApiSchemas["Switches"];
type Jobs = ApiSchemas["JobsSummary"];
type Job = ApiSchemas["Job"];
type UserPage = ApiSchemas["UserPage"];
type Props = PageProps<"/app/platform/admin">;
const PAGE = 50;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";

const TOTALS = ["users", "organisations", "active_support_grants", "audit_entries_24h"] as const;
const LATER = ["credits", "integrations"] as const;
const QUEUE = ["queued", "running", "needs_input"] as const;

export async function generateMetadata() {
  return { title: (await getTranslations("admin"))("title") };
}

async function Admin({ searchParams }: Pick<Props, "searchParams">) {
  const me = await requireStaff("platform.users.manage");
  const t = await getTranslations("admin");
  const app = await getTranslations("app");
  const roles = await getTranslations("roles");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const sp = await searchParams;
  const q = one(sp.q).trim().slice(0, 100);
  const staffOnly = one(sp.staff) === "1";
  const page = Math.max(1, Math.min(10_000, Number.parseInt(one(sp.page), 10) || 1));
  const qs = new URLSearchParams({ limit: String(PAGE), offset: String((page - 1) * PAGE) });
  if (q) qs.set("q", q);
  if (staffOnly) qs.set("staff_only", "true");
  const canHealth = me.platform_permissions.includes("platform.audit.read");
  const [health, result, switches, jobs] = await Promise.all([
    canHealth ? api<Health>("/v1/platform/admin/health") : Promise.resolve(null),
    api<UserPage>(`/v1/platform/admin/users?${qs}`),
    canHealth ? api<Switches>("/v1/platform/admin/switches") : Promise.resolve(null),
    canHealth ? api<Jobs>("/v1/platform/admin/jobs") : Promise.resolve(null),
  ]);
  const aiWork = await getTranslations("aiWork");
  // A failure kind this page has no wording for yet is shown as the system names it.
  const reason = (k: string) => (aiWork.has(`reason.${k}`) ? aiWork(`reason.${k}`) : k);
  // A list that reached the most the AI log returns is counted as "at least".
  const count = (k: string, n: number) => (jobs?.at_least.includes(k) ? t("atLeast", { count: formatNumber(n) }) : formatNumber(n));
  const jobRow = (j: Job) => (
    <li key={j.task_id} className="flex flex-wrap items-baseline gap-x-3 text-sm">
      <Link href={`/app/platform/ai/${j.task_id}`} className="font-mono text-xs text-navy hover:underline">
        {j.task_id.slice(0, 8)}
      </Link>
      <span>{j.org_name}</span>
      <span className="text-text-muted">{formatDateTime(j.started_at ?? j.created_at)} UTC</span>
      {j.failure_kind ? <span className="text-danger">{reason(j.failure_kind)}</span> : null}
    </li>
  );
  const users = result.items;
  const pages = Math.max(1, Math.ceil(result.total / PAGE));
  const pageHref = (n: number) => {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (staffOnly) p.set("staff", "1");
    if (n > 1) p.set("page", String(n));
    const s = p.toString();
    return `/app/platform/admin${s ? `?${s}` : ""}#adm-users`;
  };

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
        {health ? (
          <Link href="/app/metrics#admin" className="mt-1 inline-block text-sm text-navy hover:underline">
            {app("howCalculated")} →
          </Link>
        ) : null}
      </div>

      {health ? (
        <section aria-labelledby="adm-health">
          <h2 id="adm-health" className="text-lg font-medium">
            {t("healthTitle")}
          </h2>
          <p className="mb-3 text-sm text-text-muted">
            {t("checkedAt", { date: formatDateTime(health.checked_at), env: health.environment })}
          </p>
          <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {health.checks.map((c) => (
              <div
                key={c.name}
                className={`rounded-lg border bg-surface p-4 ${c.status === "ok" ? "border-border" : "border-danger/60"}`}
              >
                <dt className="text-sm text-text-muted">{t(`check.${c.name}`)}</dt>
                <dd className={`mt-1 text-lg font-medium text-navy ${c.status === "ok" ? "" : "text-danger"}`}>{t(`status.${c.status}`)}</dd>
                {c.ms !== null && c.ms !== undefined ? (
                  <dd className="text-xs text-text-muted">{t("ms", { ms: c.ms })}</dd>
                ) : null}
              </div>
            ))}
            <div className="rounded-2xl glass-card p-4">
              <dt className="text-sm text-text-muted">{t("schema")}</dt>
              <dd className="mt-1 font-mono text-sm break-all">{health.schema_version ?? "—"}</dd>
            </div>
            {TOTALS.map((k) => (
              <div key={k} className="rounded-2xl glass-card p-4">
                <dt className="text-sm text-text-muted">{t(`totals.${k}`)}</dt>
                <dd className="mt-1 text-xl font-semibold tabular-nums">{formatNumber(health[k])}</dd>
              </div>
            ))}
          </dl>
          {health.credit_mismatches.length > 0 ? (
            <ul role="alert" className="mt-3 flex flex-col gap-1 text-sm text-danger">
              {health.credit_mismatches.map((m) => (
                <li key={m.org_id}>
                  {t("creditMismatch", {
                    name: m.org_name,
                    balance: formatNumber(m.balance),
                    reserved: formatNumber(m.reserved),
                    ledgerBalance: formatNumber(m.ledger_balance),
                    ledgerReserved: formatNumber(m.ledger_reserved),
                  })}
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}

      {switches ? (
        <section aria-labelledby="adm-switches">
          <h2 id="adm-switches" className="text-lg font-medium">
            {t("switchesTitle")}
          </h2>
          <p className="mb-3 max-w-2xl text-sm text-text-muted">{t("switchesNote", { env: switches.environment })}</p>
          <ul className="grid gap-2 sm:grid-cols-2">
            {switches.items.map((s) => (
              <li key={s.key} className="flex items-baseline justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-2 text-sm">
                <span>{s.name}</span>
                <span className={`shrink-0 font-medium ${s.on ? "text-navy" : "text-text-muted"}`}>
                  {s.on ? t("on") : t("off")}
                  {s.detail ? <span className="ml-2 font-normal text-text-muted">{s.detail}</span> : null}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {jobs ? (
        <section aria-labelledby="adm-jobs">
          <h2 id="adm-jobs" className="text-lg font-medium">
            {t("jobsTitle")}
          </h2>
          <p className="mb-3 max-w-2xl text-sm text-text-muted">{t("jobsNote")}</p>
          <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {QUEUE.map((k) => (
              <div key={k} className="rounded-2xl glass-card p-4">
                <dt className="text-sm text-text-muted">{t(`queue.${k}`)}</dt>
                <dd className="mt-1 text-xl font-semibold tabular-nums">{count(k, jobs.counts[k] ?? 0)}</dd>
              </div>
            ))}
            <div className={`rounded-lg border bg-surface p-4 ${jobs.stuck.length ? "border-danger/60" : "border-border"}`}>
              <dt className="text-sm text-text-muted">{t("stuck", { minutes: Math.round(jobs.stuck_after_seconds / 60) })}</dt>
              <dd className={`mt-1 text-xl font-semibold tabular-nums ${jobs.stuck.length ? "text-danger" : ""}`}>{count("running", jobs.stuck.length)}</dd>
            </div>
          </dl>
          {jobs.oldest_queued_at ? (
            <p className="mt-2 text-sm text-text-muted">{t("oldestQueued", { date: formatDateTime(jobs.oldest_queued_at) })}</p>
          ) : jobs.at_least.includes("queued") ? (
            <p className="mt-2 text-sm text-text-muted">{t("oldestUnknown")}</p>
          ) : null}
          {jobs.stuck.length ? (
            <div role="alert" className="mt-3">
              <h3 className="text-sm font-medium text-danger">{t("stuckTitle")}</h3>
              <ul className="mt-1 flex flex-col gap-1">{jobs.stuck.map(jobRow)}</ul>
            </div>
          ) : null}
          {jobs.waiting.length ? (
            <div className="mt-3">
              <h3 className="text-sm font-medium">{t("waitingTitle")}</h3>
              <ul className="mt-1 flex flex-col gap-1">{jobs.waiting.map(jobRow)}</ul>
            </div>
          ) : null}
          <div className="mt-3">
            <h3 className="text-sm font-medium">{t("failedTitle")}</h3>
            {Object.keys(jobs.failed_24h).length ? (
              <>
                <p className="mt-1 text-sm">
                  {Object.entries(jobs.failed_24h)
                    .map(([k, n]) => `${reason(k)}: ${count("failed", n)}`)
                    .join(" · ")}
                </p>
                <ul className="mt-1 flex flex-col gap-1">{jobs.recent_failures.map(jobRow)}</ul>
              </>
            ) : (
              <p className="mt-1 text-sm text-text-muted">{t("noFailures")}</p>
            )}
          </div>
          <Link href="/app/platform/ai" className="mt-3 inline-block text-sm text-navy hover:underline">
            {t("allRuns")} →
          </Link>
        </section>
      ) : null}

      <section aria-labelledby="adm-users">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="adm-users" className="text-lg font-medium">
            {t("usersTitle")}
          </h2>
          <p role="status" className="text-sm text-text-muted">
            {t("usersCount", { count: result.total })}
          </p>
        </div>
        <p className="mb-3 text-sm text-text-muted">{t("usersNote")}</p>
        <form key={`${q}-${staffOnly}`} method="get" action="/app/platform/admin" role="search" className="mb-4 flex flex-wrap items-end gap-3">
          <div className="flex min-w-0 flex-1 basis-56 flex-col gap-1">
            <label htmlFor="adm-q" className="text-sm font-medium">
              {t("search")}
            </label>
            <input
              id="adm-q"
              name="q"
              type="search"
              defaultValue={q}
              maxLength={100}
              className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
            />
          </div>
          <label className="flex items-center gap-2 py-2 text-sm">
            <input type="checkbox" name="staff" value="1" defaultChecked={staffOnly} />
            {t("staffOnly")}
          </label>
          <button type="submit" className="rounded-full border border-border-strong bg-surface px-5 py-2 text-sm font-medium text-navy transition-colors hover:bg-surface-muted active:scale-[0.98]">
            {t("apply")}
          </button>
          {q || staffOnly ? (
            <Link href="/app/platform/admin#adm-users" className="py-2 text-sm text-text-muted hover:text-text">
              {t("clear")}
            </Link>
          ) : null}
        </form>
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("usersTitle")}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["email", "name", "created", "lastSignIn", "mfa", "role", "orgs"].map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium whitespace-nowrap">
                    {t(`cols.${k}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-t border-border align-top">
                  <th scope="row" className="px-4 py-2 text-start font-medium break-all">
                    {u.email}
                    {u.deleted_at ? <span className="ms-2 text-xs font-normal text-danger">{t("deleted")}</span> : null}
                  </th>
                  <td className="px-4 py-2">{u.display_name ?? t("none")}</td>
                  <td className="px-4 py-2 whitespace-nowrap">{formatDate(u.created_at)}</td>
                  <td className="px-4 py-2 whitespace-nowrap">{u.last_sign_in_at ? formatDateTime(u.last_sign_in_at) : t("none")}</td>
                  <td className="px-4 py-2">{u.mfa_enabled ? t("yes") : t("no")}</td>
                  <td className="px-4 py-2 whitespace-nowrap">
                    {u.platform_role ? (roles.has(u.platform_role) ? roles(u.platform_role) : u.platform_role) : t("none")}
                  </td>
                  <td className="px-4 py-2 tabular-nums">{formatNumber(u.org_count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {users.length === 0 ? <p className="mt-3 text-sm">{t("noUsers")}</p> : null}
        {pages > 1 ? (
          <nav aria-label={t("pages")} className="mt-3 flex flex-wrap items-center gap-3 text-sm">
            {page > 1 ? (
              <Link href={pageHref(page - 1)} className="text-navy hover:underline">
                ← {t("previous")}
              </Link>
            ) : null}
            <span className="text-text-muted">{t("pageOf", { page, pages })}</span>
            {page < pages ? (
              <Link href={pageHref(page + 1)} className="text-navy hover:underline">
                {t("next")} →
              </Link>
            ) : null}
          </nav>
        ) : null}
      </section>

      <section aria-labelledby="adm-later" className="rounded-2xl border border-dashed border-border-strong p-6">
        <h2 id="adm-later" className="text-lg font-medium">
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

export default function AdminPage({ searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="admin" k="loading" />}>
      <Admin searchParams={searchParams} />
    </Suspense>
  );
}
