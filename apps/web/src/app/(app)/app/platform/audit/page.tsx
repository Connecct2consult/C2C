import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { StaffMfaNotice, requireStaff } from "../staff";

type AuditEntry = {
  id: number;
  created_at: string;
  action: string;
  actor_email: string | null;
  target_type: string | null;
  target_email: string | null;
  metadata: Record<string, unknown>;
};

export async function generateMetadata() {
  return { title: (await getTranslations("staff"))("auditTitle") };
}

async function Activity() {
  const me = await requireStaff("platform.audit.read");
  const t = await getTranslations("staff");
  const roles = await getTranslations("roles");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">{t("auditTitle")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const entries = await api<AuditEntry[]>("/v1/platform/audit");

  // Message keys cannot contain dots (next-intl reads them as nesting).
  function actionLabel(action: string): string {
    const key = `act_${action.replaceAll(".", "_")}`;
    return t.has(key) ? t(key) : action;
  }

  function detail(e: AuditEntry): string {
    const role = typeof e.metadata.role === "string" ? e.metadata.role : null;
    if (e.target_email && role) return t("detailRole", { email: e.target_email, role: roles.has(role) ? roles(role) : role });
    if (e.target_email) return e.target_email;
    if (typeof e.metadata.count === "number") return t("detailCount", { count: e.metadata.count });
    return "";
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("auditTitle")}</h1>
        <p className="text-sm text-text-muted">{t("auditNote")}</p>
      </div>
      {entries.length === 0 ? (
        <p className="text-text-muted">{t("auditEmpty")}</p>
      ) : (
        <div className="relative overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["colWhen", "colWho", "colWhat", "colDetail"].map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id} className="border-t border-border">
                  <td className="whitespace-nowrap px-4 py-2">{formatDateTime(e.created_at)} UTC</td>
                  <td className="px-4 py-2">{e.actor_email ?? t("operator")}</td>
                  <td className="px-4 py-2">{actionLabel(e.action)}</td>
                  <td className="px-4 py-2 text-text-muted">{detail(e)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function StaffAuditPage() {
  return (
    <Suspense fallback={<LoadingText ns="staff" k="loading" />}>
      <Activity />
    </Suspense>
  );
}
