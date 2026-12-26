import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { type CompanyFileDetail, formatSize } from "@/lib/files";
import { formatDateTime } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import type { Me } from "@/lib/types";
import { ChangeFileForm, DeleteFileForm, VersionForm } from "./manage-forms";

type Props = PageProps<"/app/orgs/[orgId]/files/[fileId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("files"))("detailTitle") };
}

async function FileDetails({ params }: Pick<Props, "params">) {
  const { orgId, fileId } = await params;
  if (!isUuid(orgId) || !isUuid(fileId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  let file: CompanyFileDetail;
  try {
    file = await api<CompanyFileDetail>(`/v1/orgs/${orgId}/files/${fileId}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("files");
  const base = `/app/orgs/${orgId}/files`;
  const facts: [string, string][] = [
    [t("folder"), file.folder || "–"],
    [t("colSize"), formatSize(file.size_bytes)],
    [t("colAdded"), formatDateTime(file.created_at)],
    [t("addedBy"), file.added_by ?? "–"],
    [t("version"), String(file.version)],
    [t("whoSees"), file.restricted ? t("restricted") : t("everyone")],
    [t("virusCheck"), file.scan_status === "clean" ? t("scanned") : t("notScanned")],
  ];

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h1 className="min-w-0 font-display text-3xl break-words text-navy">{file.name}</h1>
        <a
          href={`${base}/${file.id}/download`}
          className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]"
        >
          {t("download")}
        </a>
      </div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {facts.map(([label, value]) => (
          <div key={label} className="min-w-0 rounded-lg border border-border bg-surface p-3">
            <dt className="text-xs text-text-muted">{label}</dt>
            <dd className="mt-1 text-sm font-medium break-words">{value}</dd>
          </div>
        ))}
      </dl>

      <section aria-labelledby="file-text">
        <h2 id="file-text" className="text-lg font-medium text-navy">
          {t("textTitle")}
        </h2>
        <p className="mt-1 mb-3 text-sm text-text-muted">{t(`text.${file.text_status}`)}</p>
        {file.parts.length > 0 ? (
          <div className="max-h-96 overflow-auto rounded-2xl glass-card p-4 text-sm" tabIndex={0} role="group" aria-labelledby="file-text">
            {file.parts.map((p, n) => (
              <div key={n} className="mb-3">
                {p.label && p.label !== file.parts[n - 1]?.label ? <h3 className="mb-1 text-xs font-medium text-text-muted">{p.label}</h3> : null}
                <p className="break-words whitespace-pre-line">{p.content}</p>
              </div>
            ))}
          </div>
        ) : null}
        {file.more_text ? <p className="mt-2 text-xs text-text-muted">{t("moreText")}</p> : null}
        {file.text_cut ? <p className="mt-2 text-xs text-text-muted">{t("textCut")}</p> : null}
      </section>

      {file.versions.length > 1 ? (
        <section aria-labelledby="file-versions">
          <h2 id="file-versions" className="text-lg font-medium text-navy">
            {t("versionsTitle")}
          </h2>
          <p className="mt-1 mb-3 text-sm text-text-muted">{t("versionsHint")}</p>
          <ul className="flex flex-col gap-1 text-sm">
            {file.versions.map((v) => (
              <li key={v.version} className="break-words">
                {t("versionLine", {
                  version: v.version,
                  date: formatDateTime(v.created_at),
                  who: v.added_by ?? "–",
                  size: formatSize(v.size_bytes),
                })}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {perms.has("knowledge.manage") ? (
        <>
          <section className="rounded-2xl glass-card p-6" aria-labelledby="file-version">
            <h2 id="file-version" className="mb-4 text-lg font-medium text-navy">
              {t("versionTitle")}
            </h2>
            <VersionForm orgId={orgId} fileId={file.id} name={file.name} maxBytes={file.max_file_bytes} />
          </section>
          <section className="rounded-2xl glass-card p-6" aria-labelledby="file-change">
            <h2 id="file-change" className="mb-4 text-lg font-medium text-navy">
              {t("changeTitle")}
            </h2>
            <ChangeFileForm orgId={orgId} fileId={file.id} folder={file.folder} restricted={file.restricted} />
          </section>
          <section className="rounded-2xl border border-danger/40 p-6" aria-labelledby="file-delete">
            <h2 id="file-delete" className="mb-2 text-lg font-medium">
              {t("deleteTitle")}
            </h2>
            <DeleteFileForm orgId={orgId} fileId={file.id} />
          </section>
        </>
      ) : null}
      <Link href={base} className="text-sm text-navy hover:underline">
        ← {t("back")}
      </Link>
    </div>
  );
}

export default function FilePageRoute({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="files" k="loading" />}>
      <FileDetails params={params} />
    </Suspense>
  );
}
