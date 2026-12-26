import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { isUuid } from "@/lib/business";
import { type FinancialRecord, isoDay } from "@/lib/finance";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { DeleteFinanceRecordForm } from "../delete-form";
import { FinanceRecordForm } from "../record-form";
import { apiOrNotFound, financeContext, linkChoices } from "../shared";

type Props = PageProps<"/app/orgs/[orgId]/finance/[recordId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("finance"))("recordTitle") };
}

async function FinanceRecordDetails({ params }: Pick<Props, "params">) {
  const { orgId, recordId } = await params;
  const { perms, canWrite } = await financeContext(orgId);
  if (!isUuid(recordId)) notFound();
  const record = await apiOrNotFound<FinancialRecord>(`/v1/orgs/${orgId}/finance/records/${recordId}`);
  const t = await getTranslations("finance");
  const none = t("none");
  const rows: [string, string][] = [
    [t("fieldDate"), formatDate(record.entry_date)],
    [t("fieldKind"), t(`kinds.${record.kind}`)],
    [t("fieldCategory"), record.category],
    [t("fieldAmount"), formatMoney(record.amount, record.currency)],
    [t("fieldDescription"), record.description ?? none],
    [t("fieldClient"), record.client_name ?? none],
    [t("fieldProject"), record.project_name ?? none],
  ];
  const links = canWrite ? await linkChoices(orgId, perms) : { clients: [], projects: [] };
  // Keep the current link selectable even when it is not among the choices loaded, so saving never
  // removes it by accident.
  if (record.client_id && !links.clients.some((o) => o.id === record.client_id)) {
    links.clients.unshift({ id: record.client_id, label: record.client_name ?? record.client_id });
  }
  if (record.project_id && !links.projects.some((o) => o.id === record.project_id)) {
    links.projects.unshift({ id: record.project_id, label: record.project_name ?? record.project_id });
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy break-words">
          {t(`kinds.${record.kind}`)}: {record.category}
        </h1>
        <p className="mt-1 text-sm text-text-muted">
          {t("added")}: {formatDateTime(record.created_at)} UTC · {t("changed")}: {formatDateTime(record.updated_at)} UTC
        </p>
      </div>

      <section aria-labelledby="finance-record" className="rounded-2xl glass-card p-6">
        <h2 id="finance-record" className="mb-4 text-lg font-medium">
          {canWrite ? t("editTitle") : t("detailsTitle")}
        </h2>
        {canWrite ? (
          <FinanceRecordForm
            orgId={orgId}
            recordId={record.id}
            values={{
              entry_date: record.entry_date,
              kind: record.kind,
              category: record.category,
              amount: record.amount,
              currency: record.currency,
              description: record.description,
              client_id: record.client_id,
              project_id: record.project_id,
            }}
            clients={links.clients}
            projects={links.projects}
            today={isoDay(new Date())}
            submitLabel={t("save")}
          />
        ) : (
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[12rem_1fr]">
            {rows.map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="font-medium text-text-muted">{label}</dt>
                <dd className="break-words whitespace-pre-line">{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>

      {canWrite ? (
        <section aria-labelledby="finance-delete" className="rounded-lg border border-danger/40 bg-surface p-6">
          <h2 id="finance-delete" className="mb-2 text-lg font-medium text-danger">
            {t("deleteTitle")}
          </h2>
          <DeleteFinanceRecordForm orgId={orgId} recordId={record.id} />
        </section>
      ) : null}

      <p>
        <Link href={`/app/orgs/${orgId}/finance`} className="text-sm text-text-muted hover:text-text">
          ← {t("back")}
        </Link>
      </p>
    </div>
  );
}

export default function FinanceRecordPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="finance" k="loading" />}>
      <FinanceRecordDetails params={params} />
    </Suspense>
  );
}
