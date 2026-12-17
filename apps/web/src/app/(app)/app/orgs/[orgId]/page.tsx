import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { DASHBOARD_CARDS, type BusinessDashboard, cardCount, dueHref, dueState } from "@/lib/dashboard";
import { formatDate, formatNumber } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import type { Me } from "@/lib/types";

type Props = PageProps<"/app/orgs/[orgId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("dashboard"))("title") };
}

const LATER = ["aiEmployees", "tasks", "knowledge", "billing", "finance"] as const;
const box = "rounded-lg border border-border bg-surface p-5";

async function Dashboard({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);

  let data: BusinessDashboard | null = null;
  let members: { status: string }[] | null = null;
  try {
    [data, members] = await Promise.all([
      perms.has("business.read") ? api<BusinessDashboard>(`/v1/orgs/${orgId}/business/dashboard`) : null,
      perms.has("members.read") ? api<{ status: string }[]>(`/v1/orgs/${orgId}/members`) : null,
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }

  const t = await getTranslations("dashboard");
  const b = await getTranslations("business");
  const app = await getTranslations("app");
  const roles = await getTranslations("roles");
  const base = `/app/orgs/${orgId}`;
  const canWrite = perms.has("business.write");
  const activeMembers = members?.filter((m) => m.status === "active").length;
  const empty = data !== null && DASHBOARD_CARDS.every((c) => cardCount(data.summary, c) === 0) && data.due.length === 0;

  return (
    <div className="flex flex-col gap-8">
      <section>
        <p className="text-sm text-text-muted">
          {me.display_name ? app("welcomeName", { name: me.display_name }) : app("welcome")}
        </p>
        <h1 className="text-2xl font-semibold break-words">{membership.org_name}</h1>
        <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-text-muted">
          <span>{t("yourRole", { role: roles.has(membership.role) ? roles(membership.role) : membership.role })}</span>
          {activeMembers !== undefined ? (
            <Link href={`${base}/members`} className="hover:text-text hover:underline">
              {t("team", { count: activeMembers })}
            </Link>
          ) : null}
        </p>
      </section>

      {data ? (
        <>
          <section aria-label={t("title")}>
            <ul className="grid grid-cols-2 gap-3 xl:grid-cols-4">
              {DASHBOARD_CARDS.map((card) => {
                const label = t(`cards.${card.key}.label`);
                const href = `${base}/${card.kind}${"filter" in card ? `?status=${card.filter}` : ""}`;
                return (
                  <li key={card.key} className="flex flex-col gap-1 rounded-lg border border-border bg-surface p-4 sm:p-5">
                    <p className="text-sm font-medium text-text-muted">{label}</p>
                    <p className="text-3xl font-semibold tabular-nums">{formatNumber(cardCount(data.summary, card))}</p>
                    <p className="text-xs text-text-muted">{t(`cards.${card.key}.hint`)}</p>
                    <Link href={href} className="mt-2 text-sm text-navy hover:underline">
                      {t("viewList", { name: b(`kinds.${card.kind}.title`).toLowerCase() })} →
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>

          {empty && canWrite ? (
            <section aria-labelledby="start" className={`${box} border-accent/50`}>
              <h2 id="start" className="text-lg font-medium">
                {t("startTitle")}
              </h2>
              <p className="mt-1 text-sm text-text-muted">{t("startText")}</p>
              <div className="mt-4 flex flex-wrap gap-3">
                <Link
                  href={`${base}/clients/new`}
                  className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-contrast"
                >
                  {t("startClient")}
                </Link>
                <Link
                  href={`${base}/projects/new`}
                  className="rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-surface-muted"
                >
                  {t("startProject")}
                </Link>
              </div>
            </section>
          ) : null}

          <div className="grid gap-6 lg:grid-cols-2">
            <section aria-labelledby="due" className={box}>
              <h2 id="due" className="text-lg font-medium">
                {t("dueTitle")}
              </h2>
              <p className="mt-1 text-sm text-text-muted">{t("dueIntro", { days: data.due_window_days })}</p>
              {data.due.length === 0 ? (
                <p className="mt-4 text-sm">{t("dueEmpty", { days: data.due_window_days })}</p>
              ) : (
                <ul className="mt-4 divide-y divide-border">
                  {data.due.map((item) => {
                    const d = dueState(item.due_date, data.today);
                    const when =
                      d.state === "overdue"
                        ? t("overdue", { days: d.days })
                        : d.state === "today"
                          ? t("dueToday")
                          : t("dueIn", { days: d.days });
                    const context = item.client_name
                      ? t("forClient", { name: item.client_name })
                      : item.project_name
                        ? t("inProject", { name: item.project_name })
                        : null;
                    return (
                      <li
                        key={`${item.kind}-${item.id}`}
                        className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3"
                      >
                        <div className="min-w-0">
                          <Link href={dueHref(orgId, item)} className="font-medium break-words text-navy hover:underline">
                            {item.title}
                          </Link>
                          <p className="text-xs text-text-muted">
                            {item.kind === "project" ? t("kindProject") : t("kindDeliverable")} ·{" "}
                            {b(`options.status.${item.status}`)}
                            {context ? ` · ${context}` : ""}
                          </p>
                        </div>
                        <p
                          className={`text-sm whitespace-nowrap ${d.state === "soon" ? "text-text-muted" : "font-medium text-danger"}`}
                        >
                          {when}
                          <span className="block text-xs font-normal text-text-muted">{formatDate(item.due_date)}</span>
                        </p>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>

            <section aria-labelledby="requests" className={box}>
              <h2 id="requests" className="text-lg font-medium">
                {t("requestsTitle")}
              </h2>
              <p className="mt-1 text-sm text-text-muted">{t("requestsIntro")}</p>
              {data.open_requests.length === 0 ? (
                <p className="mt-4 text-sm">{t("requestsEmpty")}</p>
              ) : (
                <ul className="mt-4 divide-y divide-border">
                  {data.open_requests.map((r) => (
                    <li key={r.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3">
                      <div className="min-w-0">
                        <Link
                          href={`${base}/requests/${r.id}`}
                          className="font-medium break-words text-navy hover:underline"
                        >
                          {r.title}
                        </Link>
                        <p className="text-xs text-text-muted">
                          {b(`options.category.${r.category}`)} · {b(`options.status.${r.status}`)}
                          {r.project_name ? ` · ${t("inProject", { name: r.project_name })}` : ""}
                        </p>
                      </div>
                      <p
                        className={`text-sm whitespace-nowrap ${r.priority === "urgent" || r.priority === "high" ? "font-medium text-danger" : "text-text-muted"}`}
                      >
                        {b(`options.priority.${r.priority}`)}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-4 flex flex-wrap gap-4 text-sm">
                <Link href={`${base}/requests`} className="text-navy hover:underline">
                  {t("allRequests")} →
                </Link>
                {canWrite ? (
                  <Link href={`${base}/requests/new`} className="text-navy hover:underline">
                    {b("kinds.requests.new")}
                  </Link>
                ) : null}
              </div>
            </section>
          </div>
          <p className="text-xs text-text-muted">
            {t("datesNote", { date: formatDate(data.today) })}{" "}
            <Link href="/app/metrics#company" className="text-navy hover:underline">
              {app("howCalculated")} →
            </Link>
          </p>
        </>
      ) : null}

      <section aria-labelledby="later" className="rounded-lg border border-dashed border-border p-5">
        <h2 id="later" className="text-lg font-medium">
          {t("laterTitle")}
        </h2>
        <p className="mt-1 text-sm text-text-muted">{t("laterIntro")}</p>
        <ul className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {LATER.map((k) => (
            <li key={k} className="flex items-center justify-between gap-3 rounded-md bg-surface-muted px-3 py-2 text-sm">
              <span>{t(`later.${k}.name`)}</span>
              <span className="text-xs whitespace-nowrap text-text-muted">{t(`later.${k}.when`)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export default function OrgDashboardPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="dashboard" k="loading" />}>
      <Dashboard params={params} />
    </Suspense>
  );
}
