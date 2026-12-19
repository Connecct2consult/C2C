import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { ApiSchemas } from "@/lib/types";
import { StaffMfaNotice, requireStaff } from "../staff";

type SupportOrg = ApiSchemas["SupportOrg"];

export async function generateMetadata() {
  return { title: (await getTranslations("staffSupport"))("title") };
}

async function SupportList() {
  const me = await requireStaff("platform.support_access");
  const t = await getTranslations("staffSupport");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const orgs = await api<SupportOrg[]>("/v1/platform/support/orgs");
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>
      {orgs.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-border-strong p-8 text-center text-sm text-text-muted">{t("empty")}</p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("title")}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["colOrg", "colReason", "colUntil", "colBy"].map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium whitespace-nowrap">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {orgs.map((o) => (
                <tr key={o.grant_id} className="border-t border-border align-top">
                  <th scope="row" className="px-4 py-2 text-start font-medium">
                    <Link href={`/app/platform/support/${o.org_id}`} className="text-navy hover:underline">
                      {o.org_name}
                    </Link>
                  </th>
                  <td className="max-w-md px-4 py-2 break-words">{o.reason}</td>
                  <td className="px-4 py-2 whitespace-nowrap">{formatDateTime(o.expires_at)}</td>
                  <td className="px-4 py-2">{o.granted_by ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function StaffSupportPage() {
  return (
    <Suspense fallback={<LoadingText ns="staffSupport" k="loading" />}>
      <SupportList />
    </Suspense>
  );
}
