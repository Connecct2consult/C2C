import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatCredits, formatDate, formatDateTime, formatMoney, formatNumber } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { FEATURES, type OrgPlan, centsText } from "@/lib/plans";
import { type Agent, type Credits, agentName, usageDays } from "@/lib/tasks";
import type { ApiSchemas, Me } from "@/lib/types";

type Props = PageProps<"/app/orgs/[orgId]/credits">;
type Usage = ApiSchemas["UsageOut"];

const USAGE_DAYS = 30;
const KINDS = ["grant", "adjust", "commit", "expire"] as const;

export async function generateMetadata() {
  return { title: (await getTranslations("credits"))("title") };
}

/** Credits to one decimal place, as on the Command Center. */
const credit = (n: number) => formatCredits(n);

async function CreditsAndUsage({ params }: Props) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership || !uiPermissions(membership.role).has("billing.read")) notFound();

  // Read fresh each time: credits change while requests run.
  let credits: Credits;
  let usage: Usage;
  let agents: Agent[];
  let plan: OrgPlan | null;
  try {
    [credits, usage, agents, plan] = await Promise.all([
      api<Credits>(`/v1/orgs/${orgId}/credits?changes_only=true`),
      api<Usage>(`/v1/orgs/${orgId}/usage?days=${USAGE_DAYS}`),
      api<Agent[]>(`/v1/orgs/${orgId}/agents`),
      api<OrgPlan | null>(`/v1/orgs/${orgId}/plan`),
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }

  const t = await getTranslations("credits");
  const tp = await getTranslations("plans");
  const base = `/app/orgs/${orgId}`;
  const days = usageDays(usage.by_day, usage.charged_by_day);
  const byAgent = [...usage.by_agent].sort((a, b) => b.calls - a.calls);
  const signed = (kind: string, amount: number) => {
    const change = kind === "commit" || kind === "expire" ? -amount : amount;
    return `${change > 0 ? "+" : change < 0 ? "−" : ""}${credit(Math.abs(change))}`;
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
        <Link href="/app/metrics#credits" className="mt-1 inline-block text-sm text-navy hover:underline">
          {t("howCounted")} →
        </Link>
      </div>

      <section aria-labelledby="plan-title" className="rounded-2xl glass-card p-5">
        <h2 id="plan-title" className="text-lg font-medium">
          {plan ? tp("yours", { name: plan.plan_name }) : tp("yoursNone")}
        </h2>
        {plan ? (
          <>
            <p className="mt-1 text-sm">
              {tp("yoursTerms", {
                price: formatMoney(centsText(plan.monthly_cents), "USD"),
                n: credit(plan.monthly_credits),
                date: formatDate(plan.next_credits_at),
              })}{" "}
              {plan.carry_over ? tp("yoursKeep") : tp("yoursExpire")}
            </p>
            <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
              {FEATURES.map((f) => (
                <li key={f} className={plan.features.includes(f) ? "" : "text-text-muted"}>
                  {plan.features.includes(f) ? tp("included", { what: tp(`feature.${f}`) }) : tp("notIncluded", { what: tp(`feature.${f}`) })}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-text-muted">{tp("yoursPay")}</p>
          </>
        ) : (
          <p className="mt-1 text-sm text-text-muted">{tp("yoursNoneHelp")}</p>
        )}
      </section>

      <dl className="grid gap-4 sm:grid-cols-3">
        {(
          [
            ["available", credits.available],
            ["balance", credits.balance],
            ["reserved", credits.reserved],
          ] as const
        ).map(([k, n]) => (
          <div key={k} className="rounded-2xl glass-card p-4">
            <dt className="text-sm text-text-muted">{t(k)}</dt>
            <dd className="mt-1 font-display text-3xl text-navy tabular-nums">{credit(n)}</dd>
            {k === "reserved" ? <dd className="mt-1 text-xs text-text-muted">{t("reservedHelp")}</dd> : null}
          </div>
        ))}
      </dl>

      <section aria-labelledby="usage-title" className="flex flex-col gap-3">
        <h2 id="usage-title" className="text-lg font-medium">
          {t("usageTitle", { days: USAGE_DAYS })}
        </h2>
        <p className="text-sm">
          {usage.totals.calls === 0
            ? t("usageNone")
            : t("usageTotals", {
                calls: usage.totals.calls,
                failed: usage.totals.failed_calls,
                credits: credit(usage.charged),
              })}
        </p>
        {usage.totals.calls > 0 ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <UsageTable
              caption={t("byAgent")}
              keyHeading={t("colAgent")}
              rows={byAgent.map((g) => ({ key: g.key, calls: g.calls, label: agentName(agents, g.key) }))}
              t={t}
            />
            <UsageTable
              caption={t("byDay")}
              keyHeading={t("colDay")}
              rows={days.map((g) => ({ ...g, label: g.key }))}
              t={t}
            />
          </div>
        ) : null}
      </section>

      <section aria-labelledby="history-title" className="flex flex-col gap-3">
        <div>
          <h2 id="history-title" className="text-lg font-medium">
            {t("historyTitle")}
          </h2>
          <p className="text-sm text-text-muted">{t("historyIntro")}</p>
        </div>
        {credits.transactions.length === 0 ? (
          <p className="text-sm">{t("historyEmpty")}</p>
        ) : (
          <div className="relative overflow-x-auto rounded-2xl glass-card">
            <table className="w-full text-sm">
              <caption className="sr-only">{t("historyTable")}</caption>
              <thead className="bg-surface-muted text-text-muted">
                <tr>
                  {(["colWhen", "colWhat", "colChange", "colAfter"] as const).map((k) => (
                    <th
                      key={k}
                      scope="col"
                      className={`px-4 py-2 font-medium ${k === "colChange" || k === "colAfter" ? "text-end" : "text-start"}`}
                    >
                      {t(k)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {credits.transactions.map((tx) => (
                  <tr key={tx.id} className="border-t border-border">
                    <td className="px-4 py-2 whitespace-nowrap text-text-muted">{formatDateTime(tx.at)}</td>
                    <td className="px-4 py-2">
                      {(KINDS as readonly string[]).includes(tx.kind)
                        ? t(`kind.${tx.kind as (typeof KINDS)[number]}`)
                        : tx.kind}
                      {tx.reason ? <span className="block text-xs text-text-muted">{tx.reason}</span> : null}
                      {tx.task_id ? (
                        <Link href={`${base}/command/${tx.task_id}`} className="block text-xs text-navy hover:underline">
                          {t("openRequest")} →
                        </Link>
                      ) : null}
                    </td>
                    <td className="px-4 py-2 text-end whitespace-nowrap tabular-nums">{signed(tx.kind, tx.amount)}</td>
                    <td className="px-4 py-2 text-end whitespace-nowrap tabular-nums">{credit(tx.balance_after)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

/** Without credits, the credits column is left out: charges are per request, not per AI employee. */
type Row = { key: string; label: string; calls: number; credits?: number };

function UsageTable({
  caption,
  keyHeading,
  rows,
  t,
}: {
  caption: string;
  keyHeading: string;
  rows: Row[];
  t: (key: "colCalls" | "colCredits") => string;
}) {
  const withCredits = rows.some((r) => r.credits !== undefined);
  return (
    <div className="relative overflow-x-auto rounded-2xl glass-card">
      <table className="w-full text-sm">
        <caption className="px-4 pt-3 text-start font-medium">{caption}</caption>
        <thead className="text-text-muted">
          <tr>
            <th scope="col" className="px-4 py-2 text-start font-medium">
              {keyHeading}
            </th>
            <th scope="col" className="px-4 py-2 text-end font-medium">
              {t("colCalls")}
            </th>
            {withCredits ? (
              <th scope="col" className="px-4 py-2 text-end font-medium">
                {t("colCredits")}
              </th>
            ) : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-t border-border">
              <td className="px-4 py-2">{r.label}</td>
              <td className="px-4 py-2 text-end tabular-nums">{formatNumber(r.calls)}</td>
              {withCredits ? (
                <td className="px-4 py-2 text-end tabular-nums">{credit(r.credits ?? 0)}</td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function CreditsPage(props: Props) {
  return (
    <Suspense fallback={<LoadingText ns="credits" k="loading" />}>
      <CreditsAndUsage {...props} />
    </Suspense>
  );
}
