import Link from "next/link";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";

/** Every staff page: hide it entirely from non-staff (the API refuses them anyway). */
export async function requireStaff(permission?: string): Promise<Me> {
  const me = await api<Me>("/v1/me");
  if (!me.platform_role) notFound();
  if (permission && !me.platform_permissions.includes(permission)) notFound();
  return me;
}

/** Staff tools need a two-factor session (API answers 403 mfa_required otherwise). */
export async function StaffMfaNotice() {
  const t = await getTranslations("staff");
  return (
    <p role="note" className="rounded-lg border border-accent/50 bg-surface p-4 text-sm">
      {t("mfaNeeded")}{" "}
      <Link href="/app/security" className="text-accent">
        {t("mfaLink")}
      </Link>
    </p>
  );
}

/** Known permission keys have a plain-language label; screens that exist link to them. */
export const STAFF_SCREENS: Record<string, string> = {
  "platform.orgs.read": "/app/platform/orgs",
  "platform.audit.read": "/app/platform/audit",
  "platform.enquiries.read": "/app/platform/enquiries",
  "platform.sales.read": "/app/platform/sales",
  "platform.sales.write": "/app/platform/sales",
  "platform.sales.delete": "/app/platform/sales",
  "platform.support_access": "/app/platform/support",
  "platform.agents.manage": "/app/platform/agents",
  "platform.config.manage": "/app/platform/plans",
  "platform.users.manage": "/app/platform/admin",
};
