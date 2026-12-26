import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import {
  FINANCE_PAGE_SIZE,
  type FinanceSummary,
  type FinancialRecordPage,
  formatMonth,
  isoDay,
  periodFrom,
} from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { apiOrNotFound, financeContext } from "./shared";

type Props = PageProps<"/app/orgs/[orgId]/finance">;

export async function generateMetadata() {
  return { title: (await getTranslations("finance"))("title") };
}

const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const cell = "px-4 py-2";
const numberCell = `${cell} whitespace-nowrap text-end tabular-nums`;

async function Finance({ params, searchParams }: Props) {
  const { orgId } = await params;
  const { canWrite } = await financeContext(orgId);
  const sp = await searchParams;
  const today = isoDay(new Date());
  const { start, end } = periodFrom(one(sp.start), one(sp.end), today);
  const page = Math.max(1, Math.min(1000, Number.parseInt(one(sp.page) ?? "", 10) || 1));
  const period = `start=${start}&end=${end}`;
  const [summary, records] = await Promise.all([
    apiOrNotFound<FinanceSummary>(`/v1/orgs/${orgId}/finance/summary?${period}`),
    apiOrNotFound<FinancialRecordPage>(
      `/v1/orgs/${orgId}/finance/records?${period}&limit=${FINANCE_PAGE_SIZE}&offset=${(page - 1) * FINANCE_PAGE_SIZE}`,
    ),
  ]);

  const t = await getTranslations("finance");
  const base = `/app/orgs/${orgId}/finance`;
  const pages = Math.min(1000, Math.max(1, Math.ceil(records.total / FINANCE_PAGE_SIZE)));
  if (page > pages) redirect(`${base}?${period}&page=${pages}`);
  const thisYear = `${today.slice(0, 4)}-01-01`;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
        </div>
        {canWrite ? (
          <Link
            href={`${base}/new`}
            className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]"
          >
            {t("add")}
          </Link>
        ) : null}
      </div>

      <form key={period} method="get" className="flex flex-wrap items-end gap-3 rounded-2xl glass-card p-4">
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{t("from")}</span>
          <input type="date" name="start" defaultValue={start} min="2000-01-01" className="rounded-xl border border-border-strong bg-bg px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{t("to")}</span>
          <input type="date" name="end" defaultValue={end} min="2000-01-01" className="rounded-xl border border-border-strong bg-bg px-3 py-2" />
        </label>
        <button type="submit" className="rounded-full border border-navy px-4 py-2 text-sm font-medium text-navy hover:bg-surface-muted">
          {t("show")}
        </button>
        <span className="flex gap-3 text-sm">
          <Link href={`${base}?start=${thisYear}&end=${today}`} className="text-navy hover:underline">
            {t("thisYear")}
          </Link>
          <Link href={base} className="text-navy hover:underline">
            {t("last12")}
          </Link>
        </span>
      </form>

      <section aria-labelledby="finance-totals" className="flex flex-col gap-3">
        <h2 id="finance-totals" className="text-lg font-medium">
          {t("totalsTitle", { start: formatDate(summary.start), end: formatDate(summary.end) })}
        </h2>
        {summary.totals.length === 0 ? (
          <p className="text-sm">{canWrite ? t("emptyWrite") : t("empty")}</p>
        ) : (
          <>
            <p className="text-sm text-text-muted">{t("perCurrency")}</p>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {summary.totals.map((line) => (
                <li key={line.currency} className="rounded-2xl glass-card p-4">
                  <p className="text-sm font-medium text-text-muted">{line.currency}</p>
                  <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                    <dt>{t("income")}</dt>
                    <dd className="text-end tabular-nums">{formatMoney(line.income, line.currency)}</dd>
                    <dt>{t("expenses")}</dt>
                    <dd className="text-end tabular-nums">{formatMoney(line.expense, line.currency)}</dd>
                    <dt className="font-medium">{t("net")}</dt>
                    <dd className={`text-end font-medium tabular-nums ${line.net.startsWith("-") ? "text-danger" : ""}`}>
                      {formatMoney(line.net, line.currency)}
                    </dd>
                  </dl>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      {summary.months.length > 0 ? (
        <section aria-labelledby="finance-months" className="flex flex-col gap-3">
          <h2 id="finance-months" className="text-lg font-medium">
            {t("monthsTitle")}
          </h2>
          <div className="relative overflow-x-auto rounded-2xl glass-card">
            <table className="w-full text-sm">
              <caption className="sr-only">{t("monthsTitle")}</caption>
              <thead className="bg-surface-muted text-text-muted">
                <tr>
                  <th scope="col" className={`${cell} text-start font-medium`}>{t("colMonth")}</th>
                  <th scope="col" className={`${cell} text-start font-medium`}>{t("colCurrency")}</th>
                  <th scope="col" className={`${cell} text-end font-medium`}>{t("income")}</th>
                  <th scope="col" className={`${cell} text-end font-medium`}>{t("expenses")}</th>
                  <th scope="col" className={`${cell} text-end font-medium`}>{t("net")}</th>
                </tr>
              </thead>
              <tbody>
                {summary.months.map((m) => (
                  <tr key={`${m.month}-${m.currency}`} className="border-t border-border">
                    <td className={`${cell} whitespace-nowrap`}>{formatMonth(m.month)}</td>
                    <td className={cell}>{m.currency}</td>
                    <td className={numberCell}>{formatMoney(m.income, m.currency)}</td>
                    <td className={numberCell}>{formatMoney(m.expense, m.currency)}</td>
                    <td className={`${numberCell} ${m.net.startsWith("-") ? "text-danger" : ""}`}>{formatMoney(m.net, m.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {records.total > 0 ? (
        <section aria-labelledby="finance-records" className="flex flex-col gap-3">
          <h2 id="finance-records" className="text-lg font-medium">
            {t("recordsTitle", { count: records.total })}
          </h2>
          <div className="relative overflow-x-auto rounded-2xl glass-card">
            <table className="w-full text-sm">
              <caption className="sr-only">{t("recordsTitle", { count: records.total })}</caption>
              <thead className="bg-surface-muted text-text-muted">
                <tr>
                  <th scope="col" className={`${cell} text-start font-medium`}>{t("fieldDate")}</th>
                  <th scope="col" className={`${cell} text-start font-medium`}>{t("fieldCategory")}</th>
                  <th scope="col" className={`${cell} text-end font-medium`}>{t("fieldAmount")}</th>
                  <th scope="col" className={`${cell} text-start font-medium`}>{t("colFor")}</th>
                </tr>
              </thead>
              <tbody>
                {records.items.map((r) => (
                  <tr key={r.id} className="border-t border-border">
                    <td className={`${cell} whitespace-nowrap`}>{formatDate(r.entry_date)}</td>
                    <td className={cell}>
                      <Link href={`${base}/${r.id}`} className="font-medium break-words text-navy hover:underline">
                        {r.category}
                      </Link>
                      <span className="block text-xs text-text-muted">{t(`kinds.${r.kind}`)}</span>
                    </td>
                    <td className={`${numberCell} ${r.kind === "expense" ? "text-text-muted" : ""}`}>
                      {r.kind === "expense" ? "−" : ""}
                      {formatMoney(r.amount, r.currency)}
                    </td>
                    <td className={`${cell} break-words text-text-muted`}>
                      {[r.client_name, r.project_name].filter(Boolean).join(" · ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {pages > 1 ? (
            <nav className="flex items-center gap-4 text-sm" aria-label={t("pagesLabel")}>
              {page > 1 ? (
                <Link href={`${base}?${period}&page=${page - 1}`} className="text-navy hover:underline">
                  ← {t("previous")}
                </Link>
              ) : null}
              <span className="text-text-muted">{t("pageOf", { page, pages })}</span>
              {page < pages ? (
                <Link href={`${base}?${period}&page=${page + 1}`} className="text-navy hover:underline">
                  {t("next")} →
                </Link>
              ) : null}
            </nav>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

export default function FinancePage(props: Props) {
  return (
    <Suspense fallback={<LoadingText ns="finance" k="loading" />}>
      <Finance {...props} />
    </Suspense>
  );
}
