import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDate, formatMoney, formatNumber } from "@/lib/format";
import {
  FOLLOW_UPS,
  type LeadPage,
  type PipelineSummary,
  SALES_PAGE_SIZE,
  SOURCES,
  STAGES,
  type Staff,
  followUpState,
  leadListQuery,
  staffName,
} from "@/lib/sales";
import { StaffMfaNotice, requireStaff } from "../staff";

type Props = PageProps<"/app/platform/sales">;

export async function generateMetadata() {
  return { title: (await getTranslations("sales"))("title") };
}

const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

async function Pipeline({ searchParams }: Pick<Props, "searchParams">) {
  const me = await requireStaff("platform.sales.read");
  const t = await getTranslations("sales");
  const app = await getTranslations("app");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const sp = await searchParams;
  const qs = leadListQuery(sp);
  const [page, summary, staff] = await Promise.all([
    api<LeadPage>(`/v1/platform/sales/leads?${qs}`),
    api<PipelineSummary>("/v1/platform/sales/summary"),
    api<Staff[]>("/v1/platform/sales/staff"),
  ]);
  const canWrite = me.platform_permissions.includes("platform.sales.write");
  const base = "/app/platform/sales";
  const filtered = [...qs.keys()].some((k) => k !== "limit" && k !== "offset");
  const current = Math.floor(Number(qs.get("offset") ?? 0) / SALES_PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(page.total / SALES_PAGE_SIZE));
  const href = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(qs);
    next.delete("limit");
    next.delete("offset");
    for (const [k, v] of Object.entries(changes)) {
      if (v === null) next.delete(k);
      else next.set(k, v);
    }
    const s = next.toString();
    return s ? `${base}?${s}` : base;
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
          <Link href="/app/metrics#sales.by_stage" className="mt-1 inline-block text-sm text-navy hover:underline">
            {app("howCalculated")} →
          </Link>
        </div>
        {canWrite ? (
          <Link href={`${base}/new`} className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]">
            {t("newLead")}
          </Link>
        ) : null}
      </div>

      <nav aria-label={t("byStage")}>
        <ul className="grid grid-cols-3 gap-2 sm:grid-cols-6">
          {STAGES.map((s) => {
            const active = qs.get("stage") === s;
            return (
              <li key={s}>
                <Link
                  href={href({ stage: active ? null : s, page: null })}
                  aria-current={active ? "true" : undefined}
                  className={`flex flex-col rounded-lg border px-3 py-2 text-sm ${active ? "border-accent bg-surface" : "border-border bg-surface hover:bg-surface-muted"}`}
                >
                  <span className="text-text-muted">{t(`options.stage.${s}`)}</span>
                  <span className="text-xl font-semibold tabular-nums">{formatNumber(summary.by_stage[s] ?? 0)}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <form
        key={qs.toString()}
        method="get"
        action={base}
        role="search"
        aria-label={t("filters")}
        className="flex flex-wrap items-end gap-3"
      >
        <div className="flex min-w-0 flex-1 basis-56 flex-col gap-1">
          <label htmlFor="q" className="text-sm font-medium">
            {t("search")}
          </label>
          <input
            id="q"
            name="q"
            type="search"
            defaultValue={qs.get("q") ?? ""}
            placeholder={t("searchPlaceholder")}
            maxLength={100}
            className={inputClass}
          />
        </div>
        {(
          [
            ["stage", STAGES, "options.stage"],
            ["source", SOURCES, "options.source"],
            ["follow_up", FOLLOW_UPS, "options.follow_up"],
          ] as const
        ).map(([name, options, prefix]) => (
          <div key={name} className="flex flex-col gap-1">
            <label htmlFor={`filter-${name}`} className="text-sm font-medium">
              {name === "follow_up" ? t("fields.next_follow_up") : t(`fields.${name}`)}
            </label>
            <select id={`filter-${name}`} name={name} defaultValue={qs.get(name) ?? ""} className={inputClass}>
              <option value="">{t("all")}</option>
              {options.map((o) => (
                <option key={o} value={o}>
                  {t(`${prefix}.${o}`)}
                </option>
              ))}
            </select>
          </div>
        ))}
        <div className="flex flex-col gap-1">
          <label htmlFor="filter-owner" className="text-sm font-medium">
            {t("fields.owner_id")}
          </label>
          <select id="filter-owner" name="owner_id" defaultValue={qs.get("owner_id") ?? ""} className={`${inputClass} max-w-52`}>
            <option value="">{t("anyone")}</option>
            {staff.map((s) => (
              <option key={s.id} value={s.id}>
                {staffName(s)}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-3">
          <button type="submit" className="rounded-full border border-border-strong bg-surface px-5 py-2 text-sm font-medium text-navy transition-colors hover:bg-surface-muted active:scale-[0.98]">
            {t("apply")}
          </button>
          {filtered ? (
            <Link href={base} className="text-sm text-text-muted hover:text-text">
              {t("clear")}
            </Link>
          ) : null}
        </div>
      </form>

      <p className="text-sm text-text-muted" role="status">
        {t("results", { count: page.total })}
      </p>

      {page.items.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-border-strong p-8 text-center text-sm text-text-muted">
          {filtered ? t("noMatch") : t("empty")}
        </p>
      ) : (
        <div className="relative overflow-x-auto rounded-2xl glass-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("table")}</caption>
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["colLead", "colStage", "colValue", "colOwner", "colFollowUp", "colSource"].map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium whitespace-nowrap">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {page.items.map((l) => {
                const due = followUpState(l.stage === "won" || l.stage === "lost" ? null : l.next_follow_up, summary.today);
                return (
                  <tr key={l.id} className="border-t border-border align-top">
                    <th scope="row" className="px-4 py-2 text-start font-medium">
                      <Link href={`${base}/${l.id}`} className="text-navy hover:underline">
                        {l.name}
                      </Link>
                      {l.company ? <div className="text-xs font-normal text-text-muted">{l.company}</div> : null}
                    </th>
                    <td className="px-4 py-2 whitespace-nowrap">{t(`options.stage.${l.stage}`)}</td>
                    <td className="px-4 py-2 whitespace-nowrap tabular-nums">
                      {l.estimated_value && l.currency ? formatMoney(l.estimated_value, l.currency) : t("none")}
                    </td>
                    <td className="px-4 py-2 whitespace-nowrap">{l.owner_name ?? t("unassigned")}</td>
                    <td className={`px-4 py-2 whitespace-nowrap ${due === "overdue" ? "font-medium text-danger" : ""}`}>
                      {l.next_follow_up ? formatDate(l.next_follow_up) : t("none")}
                      {due === "overdue" ? <span className="block text-xs">{t("overdue")}</span> : null}
                    </td>
                    <td className="px-4 py-2 whitespace-nowrap">{t(`options.source.${l.source}`)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 ? (
        <nav aria-label={t("pageOf", { page: current, pages })} className="flex items-center gap-4 text-sm">
          {current > 1 ? (
            <Link href={href({ page: current - 1 > 1 ? String(current - 1) : null })} className="hover:underline">
              {t("previous")}
            </Link>
          ) : null}
          <span className="text-text-muted">{t("pageOf", { page: current, pages })}</span>
          {current < pages ? (
            <Link href={href({ page: String(current + 1) })} className="hover:underline">
              {t("next")}
            </Link>
          ) : null}
        </nav>
      ) : null}
    </div>
  );
}

export default function SalesPipelinePage({ searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="sales" k="loading" />}>
      <Pipeline searchParams={searchParams} />
    </Suspense>
  );
}
