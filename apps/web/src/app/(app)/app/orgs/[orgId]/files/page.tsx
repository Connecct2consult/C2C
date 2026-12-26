import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, apiRead } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { FILES_PAGE_SIZE, type FilePage, type FileSearch, excerpt, formatSize } from "@/lib/files";
import { formatDate } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import type { Me } from "@/lib/types";
import { UploadForm } from "./upload-form";

type Props = PageProps<"/app/orgs/[orgId]/files">;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

export async function generateMetadata() {
  return { title: (await getTranslations("files"))("title") };
}

async function Files({ params, searchParams }: Props) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("knowledge.read")) notFound();

  const sp = await searchParams;
  const q = one(sp.q).trim().slice(0, 100);
  const folder = one(sp.folder).slice(0, 80);
  const ask = one(sp.ask).trim().slice(0, 300);
  const page = Math.max(1, Math.min(1000, Number.parseInt(one(sp.page), 10) || 1));
  const qs = new URLSearchParams({ limit: String(FILES_PAGE_SIZE), offset: String((page - 1) * FILES_PAGE_SIZE) });
  if (q) qs.set("q", q);
  if (folder) qs.set("folder", folder);
  let data: FilePage;
  try {
    data = await apiRead<FilePage>(`/v1/orgs/${orgId}/files?${qs}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }

  // Searching inside files: only files this person may see, checked by the API and the database.
  const found = ask
    ? await apiRead<FileSearch>(`/v1/orgs/${orgId}/knowledge/search?${new URLSearchParams({ q: ask, limit: "8" })}`)
    : null;

  const t = await getTranslations("files");
  const base = `/app/orgs/${orgId}/files`;
  const filtered = Boolean(q || folder);
  const pages = Math.max(1, Math.ceil(data.total / FILES_PAGE_SIZE));
  const pageHref = (n: number) => `${base}?${new URLSearchParams({ ...(q ? { q } : {}), ...(folder ? { folder } : {}), page: String(n) })}`;
  const canManage = perms.has("knowledge.manage");

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>

      {canManage && data.uploads.state === "open" ? (
        <section className="max-w-3xl rounded-2xl glass-card p-6" aria-labelledby="files-add">
          <h2 id="files-add" className="mb-4 text-lg font-medium text-navy">
            {t("addTitle")}
          </h2>
          <UploadForm orgId={orgId} folders={data.folders} maxBytes={data.uploads.max_file_bytes} />
          <p className="mt-4 text-xs text-text-muted">
            {t("space", { used: formatSize(data.uploads.used_bytes), limit: formatSize(data.uploads.limit_bytes) })}
          </p>
        </section>
      ) : null}
      {canManage && data.uploads.state !== "open" ? (
        <p className="max-w-3xl rounded-2xl border border-dashed border-border-strong p-6 text-sm">{t(`closed.${data.uploads.state}`)}</p>
      ) : null}

      {data.total > 0 ? (
        <div className="max-w-3xl">
          <form key={ask} method="get" action={base} role="search" className="flex flex-wrap items-end gap-3">
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <label htmlFor="files-ask-q" className="text-sm font-medium">
                {t("askLabel")}
              </label>
              <input
                id="files-ask-q"
                name="ask"
                type="search"
                defaultValue={ask}
                maxLength={300}
                placeholder={t("askPlaceholder")}
                className={inputClass}
              />
            </div>
            <button
              type="submit"
              className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]"
            >
              {t("askButton")}
            </button>
            {ask ? (
              <Link href={base} className="py-2 text-sm text-text-muted hover:text-text">
                {t("clear")}
              </Link>
            ) : null}
          </form>
          {found ? (
            <div className="mt-4" aria-live="polite">
              {found.items.length === 0 ? (
                <p className="text-sm">{t("askNone")}</p>
              ) : (
                <ol aria-label={t("askResults")} className="flex flex-col gap-3">
                  {found.items.map((h, n) => (
                    <li key={n} className="rounded-2xl glass-card p-4 text-sm">
                      <p className="font-medium">
                        <Link href={`${base}/${h.document_id}`} className="break-words text-navy hover:underline">
                          {h.name}
                        </Link>
                        {h.label ? <span className="font-normal text-text-muted"> · {h.label}</span> : null}
                      </p>
                      <p className="mt-1 break-words text-text-muted">{excerpt(h.content)}</p>
                    </li>
                  ))}
                </ol>
              )}
              {found.pending > 0 ? <p className="mt-2 text-xs text-text-muted">{t("askPending")}</p> : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {data.total > 0 || filtered ? (
        <form key={`${q}-${folder}`} method="get" action={base} role="search" className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="files-q" className="text-sm font-medium">
              {t("search")}
            </label>
            <input id="files-q" name="q" type="search" defaultValue={q} maxLength={100} className={inputClass} />
          </div>
          {data.folders.length > 0 ? (
            <div className="flex flex-col gap-1">
              <label htmlFor="files-folder" className="text-sm font-medium">
                {t("folder")}
              </label>
              <select id="files-folder" name="folder" defaultValue={folder} className={inputClass}>
                <option value="">{t("allFolders")}</option>
                {data.folders.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>
          ) : null}
          <button
            type="submit"
            className="rounded-full border border-border-strong bg-surface px-5 py-2 text-sm font-medium text-navy transition-colors hover:bg-surface-muted active:scale-[0.98]"
          >
            {t("apply")}
          </button>
          {filtered ? (
            <Link href={base} className="py-2 text-sm text-text-muted hover:text-text">
              {t("clear")}
            </Link>
          ) : null}
        </form>
      ) : null}

      {data.items.length === 0 ? (
        <p className="text-sm">{filtered ? t("noMatch") : t("empty")}</p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("title")}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {(["colName", "folder", "colSize", "colAdded", "colDownload"] as const).map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium whitespace-nowrap">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.items.map((f) => (
                <tr key={f.id} className="border-t border-border align-top">
                  <th scope="row" className="min-w-48 px-4 py-2 text-start font-medium">
                    <Link href={`${base}/${f.id}`} className="break-words text-navy hover:underline">
                      {f.name}
                    </Link>
                    <span className="mt-0.5 block text-xs font-normal text-text-muted">
                      {[f.restricted ? t("restricted") : null, f.scan_status === "not_scanned" ? t("notScanned") : null].filter(Boolean).join(" · ")}
                    </span>
                  </th>
                  <td className="px-4 py-2">{f.folder || "–"}</td>
                  <td className="px-4 py-2 whitespace-nowrap tabular-nums">{formatSize(f.size_bytes)}</td>
                  <td className="px-4 py-2 whitespace-nowrap text-text-muted">{formatDate(f.created_at)}</td>
                  <td className="px-4 py-2">
                    <a href={`${base}/${f.id}/download`} className="text-navy hover:underline">
                      {t("download")}
                      <span className="sr-only"> {f.name}</span>
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 ? (
        <nav className="flex items-center gap-4 text-sm" aria-label={t("pages")}>
          {page > 1 ? (
            <Link href={pageHref(page - 1)} className="text-navy hover:underline">
              ← {t("previous")}
            </Link>
          ) : null}
          <span className="text-text-muted">{t("pageOf", { page, pages })}</span>
          {page < pages ? (
            <Link href={pageHref(page + 1)} className="text-navy hover:underline">
              {t("next")} →
            </Link>
          ) : null}
        </nav>
      ) : null}
    </div>
  );
}

export default function FilesPage(props: Props) {
  return (
    <Suspense fallback={<LoadingText ns="files" k="loading" />}>
      <Files {...props} />
    </Suspense>
  );
}
