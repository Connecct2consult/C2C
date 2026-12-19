import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import {
  type AnyRecord,
  PAGE_SIZE,
  type RecordPage,
  fieldValue,
  isKind,
  kindDef,
  linkName,
  listQuery,
  recordTitle,
} from "@/lib/business";
import { formatDate } from "@/lib/format";
import { apiOrNotFound, linkOptions, pageContext } from "./shared";

type Props = PageProps<"/app/orgs/[orgId]/[kind]">;

export async function generateMetadata({ params }: Props) {
  const { kind } = await params;
  return { title: isKind(kind) ? (await getTranslations("business"))(`kinds.${kind}.title`) : undefined };
}

const selectClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

async function RecordList({ params, searchParams }: Pick<Props, "params" | "searchParams">) {
  const { orgId, kind: rawKind } = await params;
  const { kind, perms } = await pageContext(orgId, rawKind);
  const sp = await searchParams;
  const def = kindDef(kind);
  const qs = listQuery(kind, sp);
  const page = await apiOrNotFound<RecordPage>(`/v1/orgs/${orgId}/${def.api}?${qs}`);
  const links = def.linkFilter ? await linkOptions(orgId, def.fields) : {};
  const t = await getTranslations("business");

  const base = `/app/orgs/${orgId}/${kind}`;
  const current = Math.floor(Number(qs.get("offset") ?? 0) / PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(page.total / PAGE_SIZE));
  const pageHref = (n: number) => {
    const next = new URLSearchParams(qs);
    next.delete("limit");
    next.delete("offset");
    if (n > 1) next.set("page", String(n));
    const s = next.toString();
    return s ? `${base}?${s}` : base;
  };
  const filtered = [...qs.keys()].some((k) => k !== "limit" && k !== "offset");

  const cell = (r: AnyRecord, col: string) => {
    const field = def.fields.find((f) => f.name === col);
    if (field?.type === "link") return linkName(r, col) ?? t("ui.none");
    const v = fieldValue(r, col);
    if (!v) return t("ui.none");
    if (field?.type === "select") return t(`options.${col}.${v}`);
    if (field?.type === "date") return formatDate(v);
    return v;
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-navy">{t(`kinds.${kind}.title`)}</h1>
          <p className="mt-1 text-sm text-text-muted">{t(`kinds.${kind}.intro`)}</p>
        </div>
        {perms.has("business.write") ? (
          <Link
            href={`${base}/new`}
            className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]"
          >
            {t(`kinds.${kind}.new`)}
          </Link>
        ) : null}
      </div>

      {/* Keyed by the query so "Clear" and new searches reset what the boxes show. */}
      <form key={qs.toString()} method="get" action={base} role="search" aria-label={t("ui.filters")} className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-0 flex-1 basis-56 flex-col gap-1">
          <label htmlFor="q" className="text-sm font-medium">
            {t("ui.search")}
          </label>
          <input
            id="q"
            name="q"
            type="search"
            defaultValue={qs.get("q") ?? ""}
            placeholder={t("ui.searchPlaceholder")}
            maxLength={100}
            className={selectClass}
          />
        </div>
        {def.filters.map((name) => (
          <div key={name} className="flex flex-col gap-1">
            <label htmlFor={`filter-${name}`} className="text-sm font-medium">
              {t(`fields.${name}`)}
            </label>
            <select id={`filter-${name}`} name={name} defaultValue={qs.get(name) ?? ""} className={selectClass}>
              <option value="">{t("ui.all")}</option>
              {def.fields
                .find((f) => f.name === name)
                ?.options?.map((o) => (
                  <option key={o} value={o}>
                    {t(`options.${name}.${o}`)}
                  </option>
                ))}
            </select>
          </div>
        ))}
        {def.linkFilter ? (
          <div className="flex flex-col gap-1">
            <label htmlFor="filter-link" className="text-sm font-medium">
              {t(`fields.${def.linkFilter.name}`)}
            </label>
            <select
              id="filter-link"
              name={def.linkFilter.name}
              defaultValue={qs.get(def.linkFilter.name) ?? ""}
              className={`${selectClass} max-w-52`}
            >
              <option value="">{t("ui.all")}</option>
              {(links[def.linkFilter.name] ?? []).map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        <div className="flex items-center gap-3">
          <button type="submit" className="rounded-full border border-border-strong bg-surface px-5 py-2 text-sm font-medium text-navy transition-colors hover:bg-surface-muted active:scale-[0.98]">
            {t("ui.apply")}
          </button>
          {filtered ? (
            <Link href={base} className="text-sm text-text-muted hover:text-text">
              {t("ui.clear")}
            </Link>
          ) : null}
        </div>
      </form>

      <p className="text-sm text-text-muted" role="status">
        {t("ui.results", { count: page.total })}
      </p>

      {page.items.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-border-strong p-8 text-center text-sm text-text-muted">
          {filtered ? t("ui.results", { count: 0 }) : t(`kinds.${kind}.empty`)}
        </p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("ui.table", { kind: t(`kinds.${kind}.title`) })}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                <th scope="col" className="px-4 py-2 text-start font-medium">
                  {t(`fields.${def.titleField}`)}
                </th>
                {def.columns.map((col) => (
                  <th key={col} scope="col" className="px-4 py-2 text-start font-medium whitespace-nowrap">
                    {t(`fields.${col}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {page.items.map((r) => (
                <tr key={r.id} className="border-t border-border">
                  <th scope="row" className="px-4 py-2 text-start font-medium">
                    <Link href={`${base}/${r.id}`} className="text-navy hover:underline">
                      {recordTitle(kind, r)}
                    </Link>
                  </th>
                  {def.columns.map((col) => (
                    <td key={col} className="px-4 py-2 whitespace-nowrap">
                      {cell(r, col)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 ? (
        <nav aria-label={t("ui.pageOf", { page: current, pages })} className="flex items-center gap-4 text-sm">
          {current > 1 ? (
            <Link href={pageHref(current - 1)} className="hover:underline">
              {t("ui.previous")}
            </Link>
          ) : null}
          <span className="text-text-muted">{t("ui.pageOf", { page: current, pages })}</span>
          {current < pages ? (
            <Link href={pageHref(current + 1)} className="hover:underline">
              {t("ui.next")}
            </Link>
          ) : null}
        </nav>
      ) : null}
    </div>
  );
}

export default function RecordListPage({ params, searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="business.ui" k="loading" />}>
      <RecordList params={params} searchParams={searchParams} />
    </Suspense>
  );
}
