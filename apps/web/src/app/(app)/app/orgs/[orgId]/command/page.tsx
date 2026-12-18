import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDateTime } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { type Agent, type TaskSummary, statusKey, statusTone } from "@/lib/tasks";
import type { Me } from "@/lib/types";
import { AskForm } from "./ask-form";

type Props = PageProps<"/app/orgs/[orgId]/command">;

export async function generateMetadata() {
  return { title: (await getTranslations("command"))("title") };
}

async function CommandCenter({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("tasks.read")) notFound();

  let tasks: TaskSummary[];
  let agents: Agent[];
  try {
    [tasks, agents] = await Promise.all([
      api<TaskSummary[]>(`/v1/orgs/${orgId}/tasks`),
      api<Agent[]>(`/v1/orgs/${orgId}/agents`),
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("command");
  const base = `/app/orgs/${orgId}/command`;
  const canCreate = perms.has("tasks.create");

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <div className="flex min-w-0 flex-col gap-6">
          {canCreate ? (
            <section className="rounded-lg border border-border bg-surface p-6" aria-labelledby="ask-title">
              <h2 id="ask-title" className="text-lg font-semibold">
                {t("askTitle")}
              </h2>
              <p className="mt-1 mb-4 text-sm text-text-muted">{t("askIntro")}</p>
              <AskForm orgId={orgId} />
            </section>
          ) : (
            <p className="text-sm">{t("readOnly")}</p>
          )}

          <section aria-labelledby="recent-title" className="flex flex-col gap-3">
            <h2 id="recent-title" className="text-lg font-semibold">
              {t("recentTitle")}
            </h2>
            {tasks.length === 0 ? (
              <p className="text-sm text-text-muted">{t("empty")}</p>
            ) : (
              <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
                {tasks.map((task) => (
                  <li key={task.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <Link href={`${base}/${task.id}`} className="min-w-0 font-medium break-words text-navy hover:underline">
                      {task.title}
                    </Link>
                    <span className="flex items-center gap-3 text-xs text-text-muted">
                      <span className={`rounded-full px-2 py-0.5 font-medium ${statusTone(task.status)}`}>
                        {t(`status.${statusKey(task.status)}`)}
                      </span>
                      <span className="whitespace-nowrap">{formatDateTime(task.created_at)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-xs text-text-muted">{t("privacy")}</p>
          </section>
        </div>

        <aside aria-labelledby="team-title" className="flex flex-col gap-3">
          <h2 id="team-title" className="text-lg font-semibold">
            {t("teamTitle")}
          </h2>
          <ul className="flex flex-col gap-3">
            {agents.map((a) => (
              <li key={a.key} className="rounded-lg border border-border bg-surface p-4">
                <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
                  <span>{a.name}</span>
                  {a.kind === "executive" ? (
                    <span className="rounded-full bg-surface-muted px-2 py-0.5 text-xs text-text-muted">
                      {t("lead")}
                    </span>
                  ) : null}
                </p>
                <p className="mt-1 text-xs text-text-muted">{a.description}</p>
              </li>
            ))}
          </ul>
          <p className="text-xs text-text-muted">{t("modelsNote")}</p>
        </aside>
      </div>
    </div>
  );
}

export default function CommandPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="command" k="loading" />}>
      <CommandCenter params={params} />
    </Suspense>
  );
}
