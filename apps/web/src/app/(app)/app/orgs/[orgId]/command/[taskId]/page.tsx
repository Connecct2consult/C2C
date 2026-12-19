import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { Markdown } from "@/components/markdown";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDateTime, formatNumber } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { type Agent, type Task, agentName, canRetry, isFinished, statusKey, statusTone } from "@/lib/tasks";
import type { Me } from "@/lib/types";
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
  try {
    [task, agents] = await Promise.all([
      api<Task>(`/v1/orgs/${orgId}/tasks/${taskId}`),
      api<Agent[]>(`/v1/orgs/${orgId}/agents`),
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("command");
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

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <section aria-labelledby="request-title" className="rounded-2xl glass-card p-6">
            <h2 id="request-title" className="text-sm font-medium text-text-muted">
              {t("yourRequest")}
            </h2>
            <p className="mt-2 text-sm whitespace-pre-wrap break-words">{task.request}</p>
          </section>

          <section aria-labelledby="answer-title" className="rounded-2xl glass-card p-6">
            <h2 id="answer-title" className="mb-3 text-lg font-medium text-navy">
              {task.status === "needs_input" ? t("questionTitle") : t("answerTitle")}
            </h2>
            {task.status === "completed" && task.result ? (
              <>
                <Markdown text={task.result} />
                <p className="mt-4 border-t border-border pt-3 text-xs text-text-muted">{t("checkNote")}</p>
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
        </div>

        <div className="flex flex-col gap-6">
          <LiveTimeline
            key={`${task.status}-${task.attempts}`}
            orgId={orgId}
            taskId={task.id}
            initial={task.events}
            running={!finished}
          />

          {task.steps.length ? (
            <section aria-labelledby="steps-title" className="flex flex-col gap-3">
              <h2 id="steps-title" className="text-lg font-medium text-navy">
                {t("stepsTitle")}
              </h2>
              <ol className="flex flex-col gap-2">
                {task.steps.map((s) => (
                  <li key={s.position} className="rounded-2xl glass-card p-3 text-sm">
                    <p className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium">
                        {t(`kind.${s.kind === "plan" || s.kind === "consolidate" ? s.kind : "specialist"}`, {
                          name: agentName(agents, s.agent_key),
                        })}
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
                ))}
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
        </div>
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
