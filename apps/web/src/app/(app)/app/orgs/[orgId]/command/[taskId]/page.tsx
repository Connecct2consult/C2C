import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { AgentBot } from "@/components/app/agent-bot";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { Markdown } from "@/components/markdown";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatCredits, formatDateTime, formatNumber } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { type Approval, approvalTone } from "@/lib/approvals";
import { ATTACH_LIST, type FilePage, attachable } from "@/lib/files";
import {
  type Agent,
  type Credits,
  type Task,
  type TaskSummary,
  agentName,
  fullName,
  EXPORT_FORMATS,
  canRetry,
  isFinished,
  statusKey,
  statusTone,
} from "@/lib/tasks";
import type { Me } from "@/lib/types";
import { AskForm } from "../ask-form";
import { AnswerForm } from "./answer-form";
import { LiveTimeline } from "./live";
import { RetryButton } from "./retry-button";

type Props = PageProps<"/app/orgs/[orgId]/command/[taskId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("command"))("taskTitle") };
}

async function TaskView({ params }: Pick<Props, "params">) {
  const { orgId, taskId } = await params;
  if (!isUuid(orgId) || !isUuid(taskId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("tasks.read")) notFound();

  let task: Task;
  let agents: Agent[];
  let tasks: TaskSummary[];
  let credits: Credits;
  let approvals: Approval[];
  let files: FilePage | null;
  try {
    [task, agents, tasks, credits, approvals, files] = await Promise.all([
      api<Task>(`/v1/orgs/${orgId}/tasks/${taskId}`),
      api<Agent[]>(`/v1/orgs/${orgId}/agents`),
      api<TaskSummary[]>(`/v1/orgs/${orgId}/tasks`),
      api<Credits>(`/v1/orgs/${orgId}/credits`),
      api<Approval[]>(`/v1/orgs/${orgId}/approvals?task_id=${taskId}`),
      perms.has("tasks.create") && perms.has("knowledge.read")
        ? api<FilePage>(`/v1/orgs/${orgId}/files?limit=${ATTACH_LIST}`)
        : null,
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("command");
  const lead = agents.find((a) => a.kind === "executive");
  const ta = await getTranslations("approvals");
  const base = `/app/orgs/${orgId}/command`;
  const credit = (n: number) => formatCredits(n);
  const finished = isFinished(task.status);
  // Work may be shared between several specialists (E4-1): show each one's work.
  const works = task.steps.filter((s) => s.kind === "specialist" && s.output);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h1 className="font-display text-3xl text-navy break-words">{task.title}</h1>
        <p className="flex flex-wrap items-center gap-3 text-sm text-text-muted">
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${statusTone(task.status)}`}>
            {t(`status.${statusKey(task.status)}`)}
          </span>
          <span>{t("askedOn", { date: formatDateTime(task.created_at) })}</span>
        </p>
      </div>

      {task.simulated ? (
        <p role="note" className="rounded-md border border-border bg-surface-muted px-4 py-3 text-sm">
          {t("simulatedNote")}
        </p>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem] xl:grid-cols-[14rem_minmax(0,1fr)_20rem]">
        <nav aria-labelledby="others-title" className="hidden flex-col gap-3 xl:flex">
          <Link
            href={base}
            className="rounded-md border border-border bg-surface px-3 py-2 text-center text-sm font-medium hover:bg-surface-muted"
          >
            {t("newRequest")}
          </Link>
          <h2 id="others-title" className="text-sm font-medium text-text-muted">
            {t("recentTitle")}
          </h2>
          <ul className="flex flex-col gap-1">
            {tasks.map((other) => (
              <li key={other.id}>
                <Link
                  href={`${base}/${other.id}`}
                  aria-current={other.id === task.id ? "page" : undefined}
                  className={`block rounded-md px-3 py-2 text-sm break-words hover:bg-surface-muted ${
                    other.id === task.id ? "bg-surface-muted font-medium text-navy" : ""
                  }`}
                >
                  <span className="line-clamp-2">{other.title}</span>
                  <span className="mt-0.5 block text-xs text-text-muted">
                    {t(`status.${statusKey(other.status)}`)} · {formatDateTime(other.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="flex min-w-0 flex-col gap-6">
          <Link href={base} className="text-sm text-text-muted hover:underline xl:hidden">
            {t("allRequests")}
          </Link>
          {task.earlier.length ? (
            <nav aria-labelledby="earlier-title" className="rounded-2xl glass-card p-4">
              <h2 id="earlier-title" className="text-sm font-medium text-text-muted">
                {t("earlierTitle")}
              </h2>
              <ol className="mt-2 flex flex-col gap-1 text-sm">
                {task.earlier.map((e) => (
                  <li key={e.id}>
                    <Link href={`${base}/${e.id}`} className="break-words hover:underline">
                      {e.title}
                    </Link>
                  </li>
                ))}
              </ol>
            </nav>
          ) : null}

          <section aria-labelledby="request-title" className="rounded-2xl glass-card p-6">
            <h2 id="request-title" className="text-sm font-medium text-text-muted">
              {t("yourRequest")}
            </h2>
            <p className="mt-2 text-sm whitespace-pre-wrap break-words">{task.request}</p>
            {task.attachments?.length ? (
              <div className="mt-3 border-t border-border pt-3">
                <h3 className="text-xs font-medium text-text-muted">{t("attach.title")}</h3>
                <ul className="mt-1 flex flex-wrap gap-2">
                  {task.attachments.map((a) => (
                    <li key={a.document_id}>
                      <Link
                        href={`/app/orgs/${orgId}/files/${a.document_id}`}
                        className="inline-block max-w-[18rem] truncate rounded-full border border-border bg-surface px-3 py-1 text-xs hover:bg-surface-muted"
                      >
                        {a.name}
                      </Link>
                    </li>
                  ))}
                </ul>
                {task.attachments_cut ? <p className="mt-2 text-xs text-text-muted">{t("attach.cut")}</p> : null}
              </div>
            ) : null}
          </section>

          <section aria-labelledby="answer-title" className="rounded-2xl glass-card p-6">
            <h2 id="answer-title" className="mb-3 text-lg font-medium text-navy">
              {task.status === "needs_input" ? t("questionTitle", { lead: lead ? fullName(lead) : ta("unknownAgent") }) : t("answerTitle")}
            </h2>
            {task.status === "completed" && task.result ? (
              <>
                <Markdown text={task.result} />
                <Sources orgId={orgId} sources={task.sources ?? []} title={t("sourcesTitle")} lookedAt={t("sourcesLookedAt")} />
                <p className="mt-4 border-t border-border pt-3 text-xs text-text-muted">{t("checkNote")}</p>
                <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-text-muted">{t("download")}</span>
                  {EXPORT_FORMATS.map((f) => (
                    <a
                      key={f}
                      href={`${base}/${task.id}/export?format=${f}`}
                      download
                      className="rounded-md border border-border bg-surface px-3 py-1 font-medium hover:bg-surface-muted"
                    >
                      {t(`downloadAs.${f}`)}
                    </a>
                  ))}
                </div>
              </>
            ) : task.status === "needs_input" && task.result ? (
              <>
                <p className="text-sm">{task.result}</p>
                {perms.has("tasks.create") ? (
                  <AnswerForm orgId={orgId} taskId={task.id} />
                ) : (
                  <p className="mt-3 text-xs text-text-muted">{t("needsInputHint")}</p>
                )}
              </>
            ) : task.status === "failed" ? (
              <div className="flex flex-col gap-3">
                <p role="alert" className="text-sm text-danger">
                  {task.error ?? t("failedGeneric")}
                </p>
                {perms.has("tasks.create") && canRetry(task) ? <RetryButton orgId={orgId} taskId={task.id} /> : null}
                {!canRetry(task) ? <p className="text-xs text-text-muted">{t("failedNoRetry")}</p> : null}
              </div>
            ) : (
              <p className="text-sm text-text-muted">{t("inProgress")}</p>
            )}
          </section>

          {works.map((work) => (
            <details key={work.position} className="rounded-2xl glass-card p-6">
              <summary className="cursor-pointer text-sm font-medium">
                {t("workTitle", { name: agentName(agents, work.agent_key) })}
              </summary>
              <div className="mt-4">
                <Markdown text={work.output ?? ""} />
              </div>
            </details>
          ))}

          {task.follow_ups.length ? (
            <nav aria-labelledby="follow-ups-title" className="rounded-2xl glass-card p-4">
              <h2 id="follow-ups-title" className="text-sm font-medium text-text-muted">
                {t("followUpsTitle")}
              </h2>
              <ol className="mt-2 flex flex-col gap-1 text-sm">
                {task.follow_ups.map((f) => (
                  <li key={f.id}>
                    <Link href={`${base}/${f.id}`} className="break-words hover:underline">
                      {f.title}
                    </Link>
                  </li>
                ))}
              </ol>
            </nav>
          ) : null}

          {task.status === "completed" && perms.has("tasks.create") ? (
            <section aria-labelledby="follow-up-title" className="rounded-2xl glass-card p-6">
              <h2 id="follow-up-title" className="text-lg font-medium text-navy">
                {t("followUpTitle")}
              </h2>
              <p className="mt-1 mb-4 text-sm text-text-muted">{t("followUpIntro")}</p>
              <AskForm
                key={task.follow_ups.at(-1)?.id ?? "none"} // after a send, a fresh form: no files left chosen
                orgId={orgId}
                follows={task.id}
                files={files ? attachable(files) : []}
                listLimit={files && files.total > ATTACH_LIST ? ATTACH_LIST : undefined}
              />
            </section>
          ) : null}

          <LiveTimeline
            key={`${task.status}-${task.attempts}`}
            orgId={orgId}
            taskId={task.id}
            initial={task.events}
            running={!finished}
          />
        </div>

        <aside aria-label={t("detailsTitle")} className="flex flex-col gap-6">
          <section aria-labelledby="task-approvals-title" className="rounded-2xl glass-card p-4">
            <h2 id="task-approvals-title" className="text-sm font-medium text-text-muted">
              {t("approvalsTitle")}
            </h2>
            {approvals.length === 0 ? (
              <p className="mt-2 text-sm text-text-muted">{t("approvalsNone")}</p>
            ) : (
              <ul className="mt-2 flex flex-col gap-2">
                {approvals.map((a) => (
                  <li key={a.id} className="text-sm">
                    <Link href={`/app/orgs/${orgId}/approvals/${a.id}`} className="break-words hover:underline">
                      {a.summary}
                    </Link>
                    <span className={`ml-2 rounded-full px-2 py-0.5 text-xs font-medium ${approvalTone(a.status)}`}>
                      {ta(`status.${a.status}`)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="task-credits-title" className="rounded-2xl glass-card p-4">
            <h2 id="task-credits-title" className="text-sm font-medium text-text-muted">
              {t("creditsTitle")}
            </h2>
            <p className="mt-1 text-sm">{t("creditsUsedHere", { n: formatNumber(task.credits) })}</p>
            <p className="mt-1 text-xs text-text-muted">{t("creditsAvailable", { n: credit(credits.available) })}</p>
          </section>

          {task.steps.length ? (
            <section aria-labelledby="steps-title" className="flex flex-col gap-3">
              <h2 id="steps-title" className="text-lg font-medium text-navy">
                {t("stepsTitle")}
              </h2>
              <ol className="flex flex-col gap-2">
                {task.steps.map((s) => {
                  const who = agents.find((a) => a.key === s.agent_key);
                  return (
                  <li key={s.position} className="rounded-2xl glass-card p-3 text-sm">
                    <p className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-2.5">
                      {who ? <AgentBot face={who.face} className="size-8" /> : null}
                      <span className="font-medium">
                        {who?.name ?? s.agent_key}
                        <span className="block text-xs font-normal text-text-muted">
                          {t(`kind.${s.kind === "plan" || s.kind === "consolidate" ? s.kind : "specialist"}`, {
                            title: who?.title ?? s.agent_key,
                          })}
                        </span>
                      </span>
                      </span>
                      <span className={`rounded-full px-2 py-0.5 text-xs ${statusTone(s.status === "completed" ? "completed" : s.status)}`}>
                        {t(`stepStatus.${s.status === "completed" || s.status === "failed" || s.status === "running" ? s.status : "pending"}`)}
                      </span>
                    </p>
                    {s.model ? (
                      <p className="mt-1 text-xs text-text-muted break-words">
                        {t("stepUsage", {
                          model: s.model,
                          tokens: formatNumber(s.input_tokens + s.output_tokens),
                          units: formatNumber(Math.round(s.units * 10) / 10),
                        })}
                        {s.tool_calls ? ` · ${t("toolCalls", { n: s.tool_calls })}` : ""}
                      </p>
                    ) : null}
                  </li>
                  );
                })}
              </ol>
              <p className="text-xs text-text-muted">
                {t("totalUsage", {
                  tokens: formatNumber(task.input_tokens + task.output_tokens),
                  units: formatNumber(Math.round(task.units * 10) / 10),
                })}{" "}
                {t("creditsUsed", { credits: formatNumber(task.credits) })}
              </p>
            </section>
          ) : null}
        </aside>
      </div>
    </div>
  );
}

export default function TaskPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="command" k="loading" />}>
      <TaskView params={params} />
    </Suspense>
  );
}

type Source = { document_id: string; name: string; label: string; cited: boolean };

/** The company files the answer came from (E7-6): the ones it cites, or else the ones looked at. */
function Sources({ orgId, sources, title, lookedAt }: { orgId: string; sources: Source[]; title: string; lookedAt: string }) {
  const cited = sources.filter((s) => s.cited);
  const shown = cited.length ? cited : sources;
  if (!shown.length) return null;
  return (
    <div className="mt-4 border-t border-border pt-3">
      <h3 className="text-sm font-semibold">{cited.length ? title : lookedAt}</h3>
      <ul className="mt-1 flex flex-col gap-1 text-sm">
        {shown.map((s) => (
          <li key={`${s.document_id}-${s.label}`}>
            <Link href={`/app/orgs/${orgId}/files/${s.document_id}`} className="font-medium underline-offset-2 hover:underline">
              {s.name}
            </Link>
            {s.label ? <span className="text-text-muted">, {s.label}</span> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
