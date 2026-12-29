import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { AgentBot } from "@/components/app/agent-bot";
import { ApiError, apiRead } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatCredits, formatDateTime } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import type { Approval } from "@/lib/approvals";
import { ATTACH_LIST, type FilePage, attachable } from "@/lib/files";
import { type Agent, type Credits, type TaskSummary, fullName, statusKey, statusTone } from "@/lib/tasks";
import type { Me } from "@/lib/types";
import { AskForm } from "./ask-form";

type Props = PageProps<"/app/orgs/[orgId]/command">;

export async function generateMetadata() {
  return { title: (await getTranslations("command"))("title") };
}

async function CommandCenter({ params, searchParams }: Props) {
  const { orgId } = await params;
  const ask = (await searchParams).ask;
  const prefill = typeof ask === "string" ? ask.slice(0, 4000) : "";
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("tasks.read")) notFound();

  let tasks: TaskSummary[];
  let agents: Agent[];
  let credits: Credits;
  let waiting: Approval[];
  let files: FilePage | null;
  try {
    [tasks, agents, credits, waiting, files] = await Promise.all([
      apiRead<TaskSummary[]>(`/v1/orgs/${orgId}/tasks`),
      apiRead<Agent[]>(`/v1/orgs/${orgId}/agents`),
      apiRead<Credits>(`/v1/orgs/${orgId}/credits`),
      apiRead<Approval[]>(`/v1/orgs/${orgId}/approvals?status=pending&limit=200`),
      perms.has("tasks.create") && perms.has("knowledge.read")
        ? apiRead<FilePage>(`/v1/orgs/${orgId}/files?limit=${ATTACH_LIST}`)
        : null,
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("command");
  const lead = agents.find((a) => a.kind === "executive");
  const base = `/app/orgs/${orgId}/command`;
  const canCreate = perms.has("tasks.create");
  const credit = (n: number) => formatCredits(n);
  const outOfCredits = credits.available <= 0;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">
          {t("intro", { lead: lead ? fullName(lead) : t("teamTitle") })}
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <div className="flex min-w-0 flex-col gap-6">
          {canCreate ? (
            <section className="rounded-2xl glass-card p-6" aria-labelledby="ask-title">
              <h2 id="ask-title" className="text-lg font-medium text-navy">
                {t("askTitle")}
              </h2>
              <p className="mt-1 mb-4 text-sm text-text-muted">{t("askIntro")}</p>
              {outOfCredits ? (
                <p role="note" className="mb-4 rounded-xl border border-danger/40 p-3 text-sm text-danger">
                  {t("creditsOut")}
                </p>
              ) : null}
              <AskForm
                key={tasks[0]?.id ?? "none"} // after a send, a fresh form: no files left chosen
                orgId={orgId}
                initial={prefill}
                files={files ? attachable(files) : []}
                listLimit={files && files.total > ATTACH_LIST ? ATTACH_LIST : undefined}
              />
            </section>
          ) : (
            <p className="text-sm">{t("readOnly")}</p>
          )}

          <section aria-labelledby="recent-title" className="flex flex-col gap-3">
            <h2 id="recent-title" className="text-lg font-medium text-navy">
              {t("recentTitle")}
            </h2>
            {tasks.length === 0 ? (
              <p className="text-sm text-text-muted">{t("empty")}</p>
            ) : (
              <ul className="divide-y divide-border rounded-2xl glass-card">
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
          <section aria-labelledby="credits-title" className="rounded-2xl glass-card p-4">
            <h2 id="credits-title" className="text-sm font-medium text-text-muted">
              {t("creditsTitle")}
            </h2>
            <p className={`mt-1 font-display text-2xl tabular-nums ${outOfCredits ? "text-danger" : "text-navy"}`}>
              {t("creditsAvailable", { n: credit(credits.available) })}
            </p>
            {credits.reserved > 0 ? (
              <p className="mt-1 text-xs text-text-muted">{t("creditsReserved", { n: credit(credits.reserved) })}</p>
            ) : null}
            <p className="mt-2 text-xs text-text-muted">{t("creditsHow")}</p>
          </section>
          <section aria-labelledby="waiting-title" className="rounded-2xl glass-card p-4">
            <h2 id="waiting-title" className="text-sm font-medium text-text-muted">
              {t("approvalsCardTitle")}
            </h2>
            <p className="mt-1 text-sm">
              {perms.has("approvals.decide")
                ? t("approvalsWaitingDecider", { n: waiting.filter((a) => a.can_decide).length })
                : t("approvalsWaitingMine", { n: waiting.length })}
            </p>
            <Link href={`/app/orgs/${orgId}/approvals`} className="mt-2 inline-block text-sm font-medium text-navy hover:underline">
              {t("approvalsOpen")}
            </Link>
          </section>
          <h2 id="team-title" className="text-lg font-medium text-navy">
            {t("teamTitle")}
          </h2>
          <ul className="flex flex-col gap-3">
            {agents.map((a) => (
              <li key={a.key} className="flex gap-3 rounded-2xl glass-card p-4">
                <AgentBot face={a.face} />
                <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-navy">
                  <span>{a.name}</span>
                  {a.kind === "executive" ? (
                    <span className="rounded-full bg-surface-muted px-2 py-0.5 text-xs text-text-muted">
                      {t("lead")}
                    </span>
                  ) : null}
                </p>
                <p className="text-xs text-text-muted">{a.title}</p>
                <p className="mt-1 text-xs text-text-muted">{a.description}</p>
                </div>
              </li>
            ))}
          </ul>
          <p className="text-xs text-text-muted">{t("modelsNote")}</p>
          <section className="rounded-2xl glass-card p-4">
            <Link href={`${base}/notes`} className="text-sm font-medium text-navy hover:underline">
              {t("notes.link")}
            </Link>
            <p className="mt-1 text-xs text-text-muted">{t("notes.linkHint")}</p>
          </section>
        </aside>
      </div>
    </div>
  );
}

export default function CommandPage({ params, searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="command" k="loading" />}>
      <CommandCenter params={params} searchParams={searchParams} />
    </Suspense>
  );
}
