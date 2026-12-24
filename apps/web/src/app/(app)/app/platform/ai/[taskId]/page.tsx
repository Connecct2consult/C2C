import Link from "next/link";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { type AIRunDetail, purposeKey, secondsBetween } from "@/lib/ai-runs";
import { ApiError, api } from "@/lib/api";
import { formatDateTime, formatNumber, formatTime } from "@/lib/format";
import { statusKey, statusTone } from "@/lib/tasks";
import { StaffMfaNotice, requireStaff } from "../../staff";

type Props = PageProps<"/app/platform/ai/[taskId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("aiWork"))("detailTitle") };
}

async function load(taskId: string): Promise<AIRunDetail> {
  try {
    return await api<AIRunDetail>(`/v1/platform/ai/runs/${encodeURIComponent(taskId)}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
}

async function Run({ params }: Pick<Props, "params">) {
  const me = await requireStaff("platform.audit.read");
  const t = await getTranslations("aiWork");
  const command = await getTranslations("command");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("detailTitle")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const run = await load((await params).taskId);
  const agent = (key: string) => (t.has(`agent.${key}`) ? t(`agent.${key}`) : key);
  const took = (a: string | null, b: string | null) => {
    const s = secondsBetween(a, b);
    return s === null ? "–" : t("seconds", { n: formatNumber(s) });
  };
  // Message keys cannot contain dots (next-intl reads them as nesting).
  const eventLabel = (type: string) => {
    const key = `event.${type.replaceAll(".", "_")}`;
    return t.has(key) ? t(key) : type;
  };
  const facts: [string, string][] = [
    [t("colAsked"), `${formatDateTime(run.created_at)} UTC`],
    [t("colTook"), took(run.started_at, run.finished_at)],
    [t("attempts"), formatNumber(run.attempts)],
    [t("colCalls"), run.calls === 0 && run.units > 0 ? t("notRecorded") : formatNumber(run.calls)],
    [t("colUnits"), formatNumber(Math.round(run.units))],
    [t("colCredits"), formatNumber(run.credits)],
  ];
  const head = "bg-surface-muted text-text-muted";
  const columns = (keys: string[]) =>
    keys.map((k) => (
      <th key={k} scope="col" className="whitespace-nowrap px-4 py-2 text-start font-medium">
        {t(k)}
      </th>
    ));

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("detailTitle")}</h1>
        <p className="mt-1 text-sm text-text-muted">{run.org_name}</p>
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${statusTone(run.status)}`}>
            {t(`status.${statusKey(run.status)}`)}
          </span>
          {run.failure_kind ? (
            <span>{t.has(`reason.${run.failure_kind}`) ? t(`reason.${run.failure_kind}`) : run.failure_kind}</span>
          ) : null}
          {run.stalled ? <span className="text-danger">{t("stalled")}</span> : null}
          {run.simulated ? <span className="text-text-muted">{t("simulated")}</span> : null}
        </p>
        {run.error ? <p className="mt-2 max-w-2xl text-sm">{t("shown", { message: run.error })}</p> : null}
      </div>

      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {facts.map(([label, value]) => (
          <div key={label} className="rounded-lg border border-border bg-surface p-3">
            <dt className="text-xs text-text-muted">{label}</dt>
            <dd className="mt-1 text-sm font-medium tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>

      <section aria-labelledby="run-steps">
        <h2 id="run-steps" className="mb-3 text-lg font-medium">
          {t("stepsTitle")}
        </h2>
        {run.step_list.length === 0 ? (
          <p className="text-sm text-text-muted">{t("noSteps")}</p>
        ) : (
          <div className="relative overflow-x-auto rounded-2xl glass-card">
            <table className="w-full text-sm">
              <caption className="sr-only">{t("stepsTitle")}</caption>
              <thead className={head}>
                <tr>{columns(["colStep", "colStatus", "colTook", "colTokens", "colTools", "colUnits"])}</tr>
              </thead>
              <tbody>
                {run.step_list.map((s) => (
                  <tr key={s.position} className="border-t border-border align-top">
                    <th scope="row" className="px-4 py-2 text-start font-medium">
                      {t(`purpose.${s.kind === "specialist" ? "work" : s.kind === "plan" ? "plan" : "consolidate"}`, {
                        name: agent(s.agent_key),
                      })}
                      {s.model ? <span className="block text-xs font-normal text-text-muted">{s.model}</span> : null}
                    </th>
                    <td className="px-4 py-2">
                      {command.has(`stepStatus.${s.status}`) ? command(`stepStatus.${s.status}`) : s.status}
                      {s.error ? <span className="mt-1 block max-w-sm text-xs text-danger">{s.error}</span> : null}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 tabular-nums">{took(s.started_at, s.finished_at)}</td>
                    <td className="whitespace-nowrap px-4 py-2 tabular-nums">
                      {t("tokens", { input: formatNumber(s.input_tokens), output: formatNumber(s.output_tokens) })}
                    </td>
                    <td className="px-4 py-2 tabular-nums">{formatNumber(s.tool_calls)}</td>
                    <td className="px-4 py-2 tabular-nums">{formatNumber(Math.round(s.units))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="run-calls">
        <h2 id="run-calls" className="mb-3 text-lg font-medium">
          {t("callsTitle")}
        </h2>
        {run.ai_calls.length === 0 ? (
          <p className="text-sm text-text-muted">{run.units > 0 ? t("notRecorded") : t("noCalls")}</p>
        ) : (
          <div className="relative overflow-x-auto rounded-2xl glass-card">
            <table className="w-full text-sm">
              <caption className="sr-only">{t("callsTitle")}</caption>
              <thead className={head}>
                <tr>{columns(["colWhen", "colFor", "colModel", "colResult", "colTook", "colUnits"])}</tr>
              </thead>
              <tbody>
                {run.ai_calls.map((c) => (
                  <tr key={c.id} className="border-t border-border align-top">
                    <td className="whitespace-nowrap px-4 py-2 tabular-nums">{formatTime(c.at)}</td>
                    <td className="px-4 py-2">{t(`purpose.${purposeKey(c.purpose)}`, { name: agent(c.agent_key) })}</td>
                    <td className="px-4 py-2">{c.model}</td>
                    <td className={`px-4 py-2 ${c.outcome === "ok" ? "" : "text-danger"}`}>
                      {t.has(`outcome.${c.outcome}`) ? t(`outcome.${c.outcome}`) : c.outcome}
                      {c.error_kind ? <span className="block text-xs">{c.error_kind}</span> : null}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 tabular-nums">
                      {t("seconds", { n: formatNumber(Math.round(c.latency_ms / 100) / 10) })}
                    </td>
                    <td className="px-4 py-2 tabular-nums">{formatNumber(Math.round(c.units))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="run-timeline">
        <h2 id="run-timeline" className="mb-3 text-lg font-medium">
          {t("timelineTitle")}
        </h2>
        <ol className="flex flex-col gap-1.5 text-sm">
          {run.events.map((e) => (
            <li key={e.id} className="flex gap-3">
              <span className="shrink-0 tabular-nums text-text-muted">{formatTime(e.at)}</span>
              <span>
                {eventLabel(e.type)}
                {e.tool ? <span className="text-text-muted"> ({e.tool === "other" ? t("otherTool") : e.tool})</span> : null}
                {e.limit ? (
                  <span className="text-text-muted"> ({t.has(`limitKind.${e.limit}`) ? t(`limitKind.${e.limit}`) : e.limit})</span>
                ) : null}
              </span>
            </li>
          ))}
        </ol>
      </section>

      <Link href="/app/platform/ai" className="text-sm text-navy hover:underline">
        ← {t("back")}
      </Link>
    </div>
  );
}

export default function StaffAIRunPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="staff" k="loading" />}>
      <Run params={params} />
    </Suspense>
  );
}
