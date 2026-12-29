import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AgentBot } from "@/components/app/agent-bot";
import { LoadingText } from "@/components/loading";
import { ApiError, apiRead } from "@/lib/api";
import {
  APPROVAL_FILTERS,
  type Approval,
  type ApprovalPolicy,
  approvalTone,
  isApprovalFilter,
} from "@/lib/approvals";
import { isUuid } from "@/lib/business";
import { formatDateTime } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { fullName } from "@/lib/tasks";
import type { Me } from "@/lib/types";
import { PolicyToggle } from "./policy-toggle";

type Props = PageProps<"/app/orgs/[orgId]/approvals">;

export async function generateMetadata() {
  return { title: (await getTranslations("approvals"))("title") };
}

async function Approvals({ params, searchParams }: Props) {
  const { orgId } = await params;
  const raw = (await searchParams).status;
  const filter = isApprovalFilter(raw) ? raw : "pending";
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("tasks.read")) notFound();

  let items: Approval[];
  let policies: ApprovalPolicy[];
  try {
    [items, policies] = await Promise.all([
      apiRead<Approval[]>(`/v1/orgs/${orgId}/approvals?status=${filter}&limit=100`),
      apiRead<ApprovalPolicy[]>(`/v1/orgs/${orgId}/approvals/policies`),
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("approvals");
  const base = `/app/orgs/${orgId}/approvals`;
  const decider = perms.has("approvals.decide");

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 text-sm text-text-muted">{decider ? t("introDecider") : t("introRequester")}</p>
      </div>

      <nav aria-label={t("filterLabel")} className="flex flex-wrap gap-2">
        {APPROVAL_FILTERS.map((f) => (
          <Link
            key={f}
            href={`${base}?status=${f}`}
            aria-current={f === filter ? "page" : undefined}
            className={`rounded-full px-3 py-1 text-sm transition-colors ${
              f === filter ? "bg-navy text-bg" : "border border-border-strong text-text-muted hover:border-navy"
            }`}
          >
            {t(`status.${f}`)}
          </Link>
        ))}
      </nav>

      {items.length === 0 ? (
        <p className="text-sm text-text-muted">{t(`empty.${filter}`)}</p>
      ) : (
        <ul className="divide-y divide-border rounded-2xl glass-card">
          {items.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              {a.agent_face ? <AgentBot face={a.agent_face} className="size-8" /> : null}
              <div className="min-w-0 flex-1">
                <Link href={`${base}/${a.id}`} className="font-medium break-words text-navy hover:underline">
                  {a.summary}
                </Link>
                <p className="mt-1 text-xs text-text-muted">
                  {t("askedBy", {
                    agent: a.agent_name && a.agent_title ? fullName({ name: a.agent_name, title: a.agent_title }) : t("unknownAgent"),
                    person: a.requested_by_me ? t("you") : (a.requested_by_name ?? t("someone")),
                  })}
                  {" · "}
                  {formatDateTime(a.created_at)}
                </p>
              </div>
              <span className="flex items-center gap-2">
                {a.can_decide ? (
                  <Link href={`${base}/${a.id}`} className="text-sm font-medium text-navy hover:underline">
                    {t("review")}
                  </Link>
                ) : null}
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${approvalTone(a.status)}`}>
                  {t(`status.${a.status}`)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}

      <section aria-labelledby="levels-title" className="rounded-2xl glass-card p-5 text-sm">
        <h2 id="levels-title" className="font-medium text-navy">
          {t("levels.title")}
        </h2>
        <ul className="mt-2 flex list-disc flex-col gap-1 pl-5 text-text-muted">
          <li>{t("levels.one")}</li>
          <li>{t("levels.two")}</li>
          <li>{t("levels.three")}</li>
        </ul>
      </section>

      <section aria-labelledby="policies-title" className="flex flex-col gap-2">
        <h2 id="policies-title" className="text-lg font-medium text-navy">
          {t("policies.title")}
        </h2>
        <p className="text-xs text-text-muted">{t("policies.intro")}</p>
        <ul className="divide-y divide-border rounded-2xl glass-card">
          {policies.map((p) => (
            <li key={p.action_type} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="text-sm font-medium">{p.label}</p>
                <p className="text-xs text-text-muted">
                  {p.level === 3
                    ? t("policies.restricted")
                    : p.allow_self_approval
                      ? t("policies.selfAllowed")
                      : t("policies.selfNotAllowed")}
                </p>
              </div>
              {p.level === 2 && p.can_change ? (
                <PolicyToggle orgId={orgId} actionType={p.action_type} allowed={p.allow_self_approval} />
              ) : null}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export default function ApprovalsPage({ params, searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="approvals" k="loading" />}>
      <Approvals params={params} searchParams={searchParams} />
    </Suspense>
  );
}
