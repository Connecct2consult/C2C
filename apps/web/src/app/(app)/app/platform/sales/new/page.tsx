import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { type Staff, staffName } from "@/lib/sales";
import { StaffMfaNotice, requireStaff } from "../../staff";
import { LeadForm } from "../forms";

export async function generateMetadata() {
  return { title: (await getTranslations("sales"))("newLead") };
}

async function NewLead() {
  const me = await requireStaff("platform.sales.read");
  if (!me.platform_permissions.includes("platform.sales.write")) notFound();
  const t = await getTranslations("sales");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">{t("newLead")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const staff = await api<Staff[]>("/v1/platform/sales/staff");
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t("newLead")}</h1>
      <section className="rounded-lg border border-border bg-surface p-6">
        <LeadForm
          leadId={null}
          values={{ owner_id: me.id }}
          staff={staff.map((s) => ({ id: s.id, label: staffName(s) }))}
          submitLabel={t("create")}
        />
      </section>
    </div>
  );
}

export default function NewLeadPage() {
  return (
    <Suspense fallback={<LoadingText ns="sales" k="loading" />}>
      <NewLead />
    </Suspense>
  );
}
