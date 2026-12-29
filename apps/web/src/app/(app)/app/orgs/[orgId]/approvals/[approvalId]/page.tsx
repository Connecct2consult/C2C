import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AgentBot } from "@/components/app/agent-bot";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { type ApprovalDetail, approvalTone } from "@/lib/approvals";
import { isUuid } from "@/lib/business";
import { formatDateTime } from "@/lib/format";
import { fullName } from "@/lib/tasks";
import { DecideForm } from "./decide-form";

type Props = PageProps<"/app/orgs/[orgId]/approvals/[approvalId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("approvals"))("detailTitle") };
}

/** Details shown to people, in this order; anything else is left out. */
const DETAIL_KEYS = ["record_name", "from_status", "to_status", "reason", "details"] as const;

async function Approval({ params }: Props) {
  const { orgId, approvalId } = await params;
  if (!isUuid(orgId) || !isUuid(approvalId)) notFound();
  let a: ApprovalDetail;
  try {
    a = await api<ApprovalDetail>(`/v1/orgs/${orgId}/approvals/${approvalId}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("approvals");
  const details = a.details as Record<string, unknown>;
  const rows = DETAIL_KEYS.filter((k) => typeof details[k] === "string" && details[k] !== "");

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <div>
        <p className="text-sm text-text-muted">{a.action_label}</p>
        <h1 className="font-display text-2xl break-words text-navy">{a.summary}</h1>
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${approvalTone(a.status)}`}>
            {t(`status.${a.status}`)}
          </span>
          {a.agent_face ? <AgentBot face={a.agent_face} className="size-8" /> : null}
          <span className="text-text-muted">
            {t("askedBy", {
              agent: a.agent_name && a.agent_title ? fullName({ name: a.agent_name, title: a.agent_title }) : t("unknownAgent"),
              person: a.requested_by_me ? t("you") : (a.requested_by_name ?? t("someone")),
            })}
            {" · "}
            {formatDateTime(a.created_at)}
          </span>
        </p>
      </div>

      {a.level === 3 ? (
        <p role="note" className="rounded-xl border border-danger/40 p-4 text-sm text-danger">
          {t("restrictedNote")}
        </p>
      ) : null}

      {rows.length > 0 ? (
        <section aria-labelledby="details-title" className="rounded-2xl glass-card p-5">
          <h2 id="details-title" className="mb-3 font-medium text-navy">
            {t("detailsTitle")}
          </h2>
          <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[10rem_minmax(0,1fr)]">
            {rows.map((k) => (
              <div key={k} className="contents">
                <dt className="text-text-muted">{t(`field.${k}`)}</dt>
                <dd className="break-words whitespace-pre-line">{String(details[k])}</dd>
              </div>
            ))}
          </dl>
          {a.task_id && a.requested_by_me ? (
            <Link href={`/app/orgs/${orgId}/command/${a.task_id}`} className="mt-4 inline-block text-sm text-navy hover:underline">
              {t("openRequest")}
            </Link>
          ) : null}
        </section>
      ) : null}

      {a.execution_result ? (
        <section aria-labelledby="result-title" className="rounded-2xl glass-card p-5 text-sm">
          <h2 id="result-title" className="mb-1 font-medium text-navy">
            {t("resultTitle")}
          </h2>
          <p>{a.execution_result}</p>
        </section>
      ) : null}

      {a.can_decide ? (
        <section aria-labelledby="decide-title" className="rounded-2xl glass-card p-6">
          <h2 id="decide-title" className="mb-4 text-lg font-medium text-navy">
            {t("decideTitle")}
          </h2>
          <DecideForm orgId={orgId} approvalId={a.id} />
        </section>
      ) : a.status === "pending" ? (
        <p className="text-sm text-text-muted">{a.requested_by_me ? t("waitingOwn") : t("waitingOther")}</p>
      ) : null}

      <section aria-labelledby="history-title" className="flex flex-col gap-2">
        <h2 id="history-title" className="text-lg font-medium text-navy">
          {t("historyTitle")}
        </h2>
        {a.decisions.length === 0 ? (
          <p className="text-sm text-text-muted">{t("noDecisions")}</p>
        ) : (
          <ol className="divide-y divide-border rounded-2xl glass-card">
            {a.decisions.map((d, i) => (
              <li key={i} className="px-4 py-3 text-sm">
                <p>
                  <span className="font-medium">{t(`decided.${d.decision as "approved"}`)}</span>
                  {" · "}
                  {d.decided_by_name ?? t("someone")}
                  {" · "}
                  <span className="text-text-muted">{formatDateTime(d.at)}</span>
                </p>
                {d.comment ? <p className="mt-1 break-words whitespace-pre-line text-text-muted">{d.comment}</p> : null}
              </li>
            ))}
          </ol>
        )}
      </section>

      <Link href={`/app/orgs/${orgId}/approvals`} className="text-sm text-navy hover:underline">
        ← {t("title")}
      </Link>
    </div>
  );
}

export default function ApprovalPage({ params, searchParams }: Props) {
  void searchParams;
  return (
    <Suspense fallback={<LoadingText ns="approvals" k="loading" />}>
      <Approval params={params} searchParams={searchParams} />
    </Suspense>
  );
}
