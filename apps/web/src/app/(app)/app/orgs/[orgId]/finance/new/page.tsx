import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { isoDay } from "@/lib/finance";
import { FinanceRecordForm } from "../record-form";
import { financeContext, linkChoices } from "../shared";

type Props = PageProps<"/app/orgs/[orgId]/finance/new">;

export async function generateMetadata() {
  return { title: (await getTranslations("finance"))("newTitle") };
}

async function NewFinanceRecord({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  const { perms, canWrite } = await financeContext(orgId);
  if (!canWrite) notFound();
  const t = await getTranslations("finance");
  const { clients, projects } = await linkChoices(orgId, perms);
  return (
    <div className="flex flex-col gap-6">
      <h1 className="font-display text-3xl text-navy">{t("newTitle")}</h1>
      <section className="rounded-2xl glass-card p-6">
        <FinanceRecordForm
          orgId={orgId}
          recordId={null}
          values={{}}
          clients={clients}
          projects={projects}
          today={isoDay(new Date())}
          submitLabel={t("create")}
        />
      </section>
      <p>
        <Link href={`/app/orgs/${orgId}/finance`} className="text-sm text-text-muted hover:text-text">
          ← {t("back")}
        </Link>
      </p>
    </div>
  );
}

export default function NewFinanceRecordPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="finance" k="loading" />}>
      <NewFinanceRecord params={params} />
    </Suspense>
  );
}
