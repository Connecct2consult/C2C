import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDate, formatDateTime } from "@/lib/format";
import type { ApiSchemas } from "@/lib/types";
import { StaffMfaNotice, requireStaff } from "../../staff";

type View = ApiSchemas["SupportView"];
type Props = PageProps<"/app/platform/support/[orgId]">;

const KINDS = ["clients", "projects", "service-requests", "deliverables"] as const;
type Kind = (typeof KINDS)[number];
const COUNT_KEY: Record<Kind, keyof View["counts"]> = {
  clients: "clients",
  projects: "projects",
  "service-requests": "service_requests",
  deliverables: "deliverables",
};

export async function generateMetadata() {
  return { title: (await getTranslations("staffSupport"))("title") };
}

const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

async function ReadOnlyRecords({ params, searchParams }: Props) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await requireStaff("platform.support_access");
  const t = await getTranslations("staffSupport");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const sp = await searchParams;
  const rawKind = Array.isArray(sp.kind) ? sp.kind[0] : sp.kind;
  const kind: Kind = (KINDS as readonly string[]).includes(rawKind ?? "") ? (rawKind as Kind) : "clients";
  const rawQ = Array.isArray(sp.q) ? sp.q[0] : sp.q;
  const q = (rawQ ?? "").trim().slice(0, 100);
  const qs = new URLSearchParams({ kind, limit: "100" });
  if (q) qs.set("q", q);

  let view: View;
  try {
    view = await api<View>(`/v1/platform/support/orgs/${orgId}?${qs}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) {
      return (
        <div className="flex flex-col gap-4">
          <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
          <p role="note" className="text-sm">
            {t("ended")}
          </p>
          <p>
            <Link href="/app/platform/support" className="text-sm text-navy hover:underline">
              ← {t("back")}
            </Link>
          </p>
        </div>
      );
    }
    throw e;
  }
  const b = await getTranslations("business");
  const opt = (field: string, v: string) => (b.has(`options.${field}.${v}`) ? b(`options.${field}.${v}`) : v);
  const date = (d: string | null | undefined) => (d ? formatDate(d) : "—");
  const base = `/app/platform/support/${orgId}`;

  type Row = { id: string; cells: string[] };
  let columns: string[] = [];
  let rows: Row[] = [];
  if (kind === "clients") {
    columns = ["name", "status", "email", "created"];
    rows = view.clients.map((c) => ({ id: c.id, cells: [c.name, opt("status", c.status), c.email ?? "—", date(c.created_at)] }));
  } else if (kind === "projects") {
    columns = ["name", "status", "client", "due"];
    rows = view.projects.map((p) => ({
      id: p.id,
      cells: [p.name, opt("status", p.status), p.client_name ?? "—", date(p.due_date)],
    }));
  } else if (kind === "service-requests") {
    columns = ["title", "status", "priority", "project"];
    rows = view.service_requests.map((r) => ({
      id: r.id,
      cells: [r.title, opt("status", r.status), opt("priority", r.priority), r.project_name ?? "—"],
    }));
  } else {
    columns = ["title", "status", "project", "due"];
    rows = view.deliverables.map((d) => ({
      id: d.id,
      cells: [d.title, opt("status", d.status), d.project_name ?? "—", date(d.due_date)],
    }));
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy break-words">{view.org.org_name}</h1>
        <div role="note" className="mt-3 rounded-lg border border-accent/50 bg-surface p-4 text-sm">
          <p className="break-words">
            {t("banner", {
              who: view.org.granted_by ?? "—",
              date: formatDateTime(view.org.expires_at),
              reason: view.org.reason,
            })}
          </p>
          <p className="mt-1 text-text-muted">{t("bannerNote")}</p>
        </div>
      </div>

      <nav aria-label={t("tabs")}>
        <ul className="flex flex-wrap gap-2">
          {KINDS.map((k) => (
            <li key={k}>
              <Link
                href={`${base}?kind=${k}`}
                aria-current={k === kind ? "page" : undefined}
                className={`inline-flex items-center gap-2 rounded-md border px-3 py-1.5 text-sm ${k === kind ? "border-accent bg-surface font-medium" : "border-border hover:bg-surface-muted"}`}
              >
                {t(`kinds.${k}`)}
                <span className="text-text-muted tabular-nums">{view.counts[COUNT_KEY[k]]}</span>
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      <form key={`${kind}-${q}`} method="get" action={base} role="search" className="flex flex-wrap items-end gap-3">
        <input type="hidden" name="kind" value={kind} />
        <div className="flex min-w-0 flex-1 basis-56 flex-col gap-1">
          <label htmlFor="support-q" className="text-sm font-medium">
            {t("search")}
          </label>
          <input id="support-q" name="q" type="search" defaultValue={q} maxLength={100} className={inputClass} />
        </div>
        <button type="submit" className="rounded-full border border-border-strong bg-surface px-5 py-2 text-sm font-medium text-navy transition-colors hover:bg-surface-muted active:scale-[0.98]">
          {t("apply")}
        </button>
        {q ? (
          <Link href={`${base}?kind=${kind}`} className="py-2 text-sm text-text-muted hover:text-text">
            {t("clear")}
          </Link>
        ) : null}
      </form>

      <p role="status" className="text-sm text-text-muted">
        {t("total", { count: view.total })}
      </p>

      {rows.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-border-strong p-8 text-center text-sm text-text-muted">{t("empty_kind")}</p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t(`kinds.${kind}`)}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {columns.map((c) => (
                  <th key={c} scope="col" className="px-4 py-2 text-start font-medium whitespace-nowrap">
                    {t(`cols.${c}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-border align-top">
                  {r.cells.map((cell, i) =>
                    i === 0 ? (
                      <th key={i} scope="row" className="px-4 py-2 text-start font-medium break-words">
                        {cell}
                      </th>
                    ) : (
                      <td key={i} className="px-4 py-2 break-words">
                        {cell}
                      </td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p>
        <Link href="/app/platform/support" className="text-sm text-text-muted hover:text-text">
          ← {t("back")}
        </Link>
      </p>
    </div>
  );
}

export default function SupportRecordsPage(props: Props) {
  return (
    <Suspense fallback={<LoadingText ns="staffSupport" k="loading" />}>
      <ReadOnlyRecords {...props} />
    </Suspense>
  );
}
