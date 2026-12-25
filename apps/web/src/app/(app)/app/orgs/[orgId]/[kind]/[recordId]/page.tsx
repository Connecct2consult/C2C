import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import {
  type AnyRecord,
  fieldValue,
  isKind,
  isUuid,
  kindDef,
  linkName,
  recordTitle,
} from "@/lib/business";
import { formatDate, formatDateTime } from "@/lib/format";
import { DeleteRecordForm } from "../delete-form";
import { RecordForm } from "../record-form";
import { apiOrNotFound, linkOptions, pageContext } from "../shared";

type Props = PageProps<"/app/orgs/[orgId]/[kind]/[recordId]">;

export async function generateMetadata({ params }: Props) {
  const { kind } = await params;
  return {
    title: isKind(kind)
      ? (await getTranslations("business"))(`kinds.${kind}.title`)
      : undefined,
  };
}

async function RecordDetails({ params }: Pick<Props, "params">) {
  const { orgId, kind: rawKind, recordId } = await params;
  const { kind, perms } = await pageContext(orgId, rawKind);
  if (!isUuid(recordId)) notFound();
  const def = kindDef(kind);
  const record = await apiOrNotFound<AnyRecord>(
    `/v1/orgs/${orgId}/${def.api}/${recordId}`,
  );
  const t = await getTranslations("business");
  const canEdit = perms.has("business.write");

  const shown = (name: string): string => {
    const field = def.fields.find((f) => f.name === name);
    if (field?.type === "link") return linkName(record, name) ?? t("ui.none");
    const v = fieldValue(record, name);
    if (!v) return t("ui.none");
    if (field?.type === "select") return t(`options.${name}.${v}`);
    if (field?.type === "date") return formatDate(v);
    return v;
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy break-words">
          {recordTitle(kind, record)}
        </h1>
        <p className="mt-1 text-sm text-text-muted">
          {t("fields.created_at")}: {formatDateTime(record.created_at)} UTC ·{" "}
          {t("fields.updated_at")}: {formatDateTime(record.updated_at)} UTC
          {"completed_at" in record && record.completed_at
            ? ` · ${t("fields.completed_at")}: ${formatDateTime(record.completed_at)} UTC`
            : null}
        </p>
      </div>

      <section
        aria-labelledby="record-main"
        className="rounded-2xl glass-card p-6"
      >
        <h2 id="record-main" className="mb-4 text-lg font-medium">
          {canEdit ? t("ui.editTitle") : t("ui.detailsTitle")}
        </h2>
        {canEdit ? (
          <RecordForm
            orgId={orgId}
            kind={kind}
            recordId={record.id}
            fields={def.fields}
            values={Object.fromEntries(
              def.fields.map((f) => [f.name, fieldValue(record, f.name)]),
            )}
            linkOptions={await linkOptions(orgId, def.fields)}
            submitLabel={t("ui.saveChanges")}
          />
        ) : (
          <>
            <p className="mb-4 text-sm text-text-muted">{t("ui.readOnly")}</p>
            <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[12rem_1fr]">
              {def.fields.map((f) => (
                <div key={f.name} className="contents">
                  <dt className="font-medium text-text-muted">
                    {t(`fields.${f.name}`)}
                  </dt>
                  <dd className="break-words whitespace-pre-line">
                    {shown(f.name)}
                  </dd>
                </div>
              ))}
            </dl>
          </>
        )}
      </section>

      {perms.has("business.delete") ? (
        <section
          aria-labelledby="record-delete"
          className="rounded-lg border border-danger/40 bg-surface p-6"
        >
          <h2
            id="record-delete"
            className="mb-2 text-lg font-medium text-danger"
          >
            {t("ui.deleteTitle")}
          </h2>
          <DeleteRecordForm
            orgId={orgId}
            kind={kind}
            recordId={record.id}
            confirmText={t(`kinds.${kind}.deleteConfirm`)}
          />
        </section>
      ) : null}

      <p>
        <Link
          href={`/app/orgs/${orgId}/${kind}`}
          className="text-sm text-text-muted hover:text-text"
        >
          ← {t("ui.back")}
        </Link>
      </p>
    </div>
  );
}

export default function RecordPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="business.ui" k="loading" />}>
      <RecordDetails params={params} />
    </Suspense>
  );
}
