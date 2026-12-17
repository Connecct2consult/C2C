import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDate, formatNumber } from "@/lib/format";
import { StaffMfaNotice, requireStaff } from "../staff";

type OrgEntry = { id: string; name: string; slug: string; created_at: string; deleted_at: string | null; member_count: number };

export async function generateMetadata() {
  return { title: (await getTranslations("staff"))("orgsTitle") };
}

async function Directory() {
  const me = await requireStaff("platform.orgs.read");
  const t = await getTranslations("staff");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">{t("orgsTitle")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const orgs = await api<OrgEntry[]>("/v1/platform/orgs");
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("orgsTitle")}</h1>
        <p className="text-sm text-text-muted">{t("orgsNote")}</p>
      </div>
      {orgs.length === 0 ? (
        <p className="text-text-muted">{t("orgsEmpty")}</p>
      ) : (
        <div className="relative overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["colName", "colSlug", "colMembers", "colCreated", "colStatus"].map((k) => (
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
