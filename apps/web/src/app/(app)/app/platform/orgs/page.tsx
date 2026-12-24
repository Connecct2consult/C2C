import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDate, formatNumber } from "@/lib/format";
import { StaffMfaNotice, requireStaff } from "../staff";
import { CreditsForm } from "./credits-form";

type OrgEntry = {
  id: string;
  name: string;
  slug: string;
  created_at: string;
  deleted_at: string | null;
  member_count: number;
  credits_balance: number;
  credits_reserved: number;
  plan_name: string | null;
  plan_credits: number | null;
  plan_next_credits_at: string | null;
  ai_calls_30d: number;
  ai_units_30d: number;
};

export async function generateMetadata() {
  return { title: (await getTranslations("staff"))("orgsTitle") };
}

async function Directory() {
  const me = await requireStaff("platform.orgs.read");
  const t = await getTranslations("staff");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("orgsTitle")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const tp = await getTranslations("plans");
  const canAdjust = me.platform_permissions.includes("platform.config.manage");
  const orgs = await api<OrgEntry[]>("/v1/platform/orgs");
  const credit = (n: number) => formatNumber(Math.round(n * 1000) / 1000);
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("orgsTitle")}</h1>
        <p className="text-sm text-text-muted">{t("orgsNote")}</p>
      </div>
      {orgs.length === 0 ? (
        <p className="text-text-muted">{t("orgsEmpty")}</p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["colName", "colSlug", "colMembers", "colPlan", "colCredits", "colAiUse", "colCreated", "colStatus"].map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {orgs.map((o) => (
                <tr key={o.id} className="border-t border-border">
                  <td className="px-4 py-2">{o.name}</td>
                  <td className="px-4 py-2 font-mono text-text-muted">{o.slug}</td>
                  <td className="px-4 py-2">{formatNumber(o.member_count)}</td>
                  <td className="px-4 py-2 align-top">
                    {o.plan_name ?? <span className="text-text-muted">{tp("noPlan")}</span>}
                    {o.plan_name && o.plan_credits !== null && o.plan_next_credits_at ? (
                      <span className="block text-xs text-text-muted">
                        {tp("nextShort", { n: credit(o.plan_credits), date: formatDate(o.plan_next_credits_at) })}
                      </span>
                    ) : null}
                    {canAdjust && !o.deleted_at ? (
                      <Link href={`/app/platform/orgs/${o.id}`} prefetch={false} className="block text-xs text-accent">
                        {tp("manage")}
                      </Link>
                    ) : null}
                  </td>
                  <td className="px-4 py-2 align-top">
                    <span className={o.credits_balance <= 0 ? "text-danger" : ""}>{credit(o.credits_balance)}</span>
                    {o.credits_reserved > 0 ? (
                      <span className="block text-xs text-text-muted">
                        {t("creditsReservedShort", { n: credit(o.credits_reserved) })}
                      </span>
                    ) : null}
                    {canAdjust && !o.deleted_at ? <CreditsForm orgId={o.id} idempotencyKey={crypto.randomUUID()} /> : null}
                  </td>
                  <td className="px-4 py-2 align-top">
                    {o.ai_calls_30d > 0 ? (
                      <>
                        {t("aiCalls", { n: formatNumber(o.ai_calls_30d) })}
                        <span className="block text-xs text-text-muted">
                          {t("aiUnits", { n: formatNumber(Math.round(o.ai_units_30d)) })}
                        </span>
                      </>
                    ) : (
                      <span className="text-text-muted">{t("aiNone")}</span>
                    )}
                  </td>
                  <td className="px-4 py-2">{formatDate(o.created_at)}</td>
                  <td className={`px-4 py-2 ${o.deleted_at ? "text-danger" : "text-success"}`}>
                    {o.deleted_at ? t("deleted", { date: formatDate(o.deleted_at) }) : t("active")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function StaffOrgsPage() {
  return (
    <Suspense fallback={<LoadingText ns="staff" k="loading" />}>
      <Directory />
    </Suspense>
  );
}
