import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import type { ApiSchemas, Me } from "@/lib/types";

type Results = ApiSchemas["SearchResults"];
type Group = ApiSchemas["Group"];
type Props = PageProps<"/app/search">;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";

/** Search result group key -> list page path segment (also used for the item address). */
const ORG_GROUPS = [
  ["clients", "clients"],
  ["projects", "projects"],
  ["service_requests", "requests"],
  ["deliverables", "deliverables"],
] as const;

export async function generateMetadata() {
  return { title: (await getTranslations("search"))("title") };
}

function Hits({
  title,
  group,
  itemHref,
  moreHref,
  moreText,
  hint,
}: {
  title: string;
  group: Group;
  itemHref: (id: string) => string;
  moreHref: string;
  moreText: string;
  hint: (h: string) => string;
}) {
  if (group.items.length === 0) return null;
  return (
    <div>
      <h3 className="mb-1 text-sm font-medium text-text-muted">{title}</h3>
      <ul className="flex flex-col divide-y divide-border rounded-2xl glass-card">
        {group.items.map((h) => (
          <li key={h.id} className="flex flex-wrap items-baseline justify-between gap-x-4 px-4 py-2 text-sm">
            <Link href={itemHref(h.id)} className="min-w-0 break-words text-navy hover:underline">
              {h.title}
            </Link>
            {h.hint ? <span className="text-xs text-text-muted">{hint(h.hint)}</span> : null}
          </li>
        ))}
      </ul>
      {group.more ? (
        <p className="mt-1 text-sm">
          <Link href={moreHref} className="text-navy hover:underline">
            {moreText} →
          </Link>
        </p>
      ) : null}
    </div>
  );
}

async function SearchResultsView({ q, me }: { q: string; me: Me }) {
  const t = await getTranslations("search");
  const b = await getTranslations("business");
  const sales = await getTranslations("sales");
  if (q.length < 2) return q ? <p className="text-sm">{t("tooShort")}</p> : null;
  const data = await api<Results>(`/v1/search?${new URLSearchParams({ q })}`);
  const status = (s: string) => (b.has(`options.status.${s}`) ? b(`options.status.${s}`) : s);
  const stage = (s: string) => (sales.has(`options.stage.${s}`) ? sales(`options.stage.${s}`) : s);
  const qp = encodeURIComponent(data.q);
  const staff = data.staff;
  const staffHits = staff ? [staff.orgs, staff.leads, staff.enquiries].some((g) => g && g.items.length) : false;

  if (data.orgs.length === 0 && !staffHits) {
    return (
      <>
        <p role="status" className="text-sm">
          {t("none", { q: data.q })}
        </p>
        {me.platform_role && !me.mfa_verified ? <p className="text-sm text-text-muted">{t("staffMfa")}</p> : null}
      </>
    );
  }
  return (
    <div className="flex flex-col gap-8">
      <p role="status" className="text-lg font-medium">
        {t("results", { q: data.q })}
      </p>
      {data.orgs.map((o) => (
        <section key={o.org_id} aria-label={o.org_name} className="flex flex-col gap-4">
          <h2 className="text-base font-semibold">{o.org_name}</h2>
          {ORG_GROUPS.map(([key, path]) => (
            <Hits
              key={key}
              title={t(`groups.${key}`)}
              group={o[key]}
              itemHref={(id) => `/app/orgs/${o.org_id}/${path}/${id}`}
              moreHref={`/app/orgs/${o.org_id}/${path}?q=${qp}`}
              moreText={t("more", { group: t(`groups.${key}`).toLowerCase() })}
              hint={status}
            />
          ))}
        </section>
      ))}
      {staff && staffHits ? (
        <section aria-label={t("staffTitle")} className="flex flex-col gap-4">
          <h2 className="text-base font-semibold">{t("staffTitle")}</h2>
          {staff.orgs ? (
            <Hits
              title={t("groups.orgs")}
              group={staff.orgs}
              itemHref={() => "/app/platform/orgs"}
              moreHref="/app/platform/orgs"
              moreText={t("more", { group: t("groups.orgs").toLowerCase() })}
              hint={(h) => h}
            />
          ) : null}
          {staff.leads ? (
            <Hits
              title={t("groups.leads")}
              group={staff.leads}
              itemHref={(id) => `/app/platform/sales/${id}`}
              moreHref={`/app/platform/sales?q=${qp}`}
              moreText={t("more", { group: t("groups.leads").toLowerCase() })}
              hint={stage}
            />
          ) : null}
          {staff.enquiries ? (
            <Hits
              title={t("groups.enquiries")}
              group={staff.enquiries}
              itemHref={() => "/app/platform/enquiries"}
              moreHref="/app/platform/enquiries"
              moreText={t("more", { group: t("groups.enquiries").toLowerCase() })}
              hint={(h) => h}
            />
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

async function SearchPageBody({ searchParams }: Pick<Props, "searchParams">) {
  const sp = await searchParams;
  const q = one(sp.q).trim().replace(/\s+/g, " ").slice(0, 100);
  const t = await getTranslations("search");
  const me = await api<Me>("/v1/me");
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro", { staff: me.platform_role ? "yes" : "no" })}</p>
      </div>
      <form key={q} method="get" action="/app/search" role="search" className="flex flex-wrap items-start gap-3">
        <div className="flex min-w-0 flex-1 basis-64 flex-col gap-1">
          <label htmlFor="search-q" className="text-sm font-medium">
            {t("label")}
          </label>
          <input
            id="search-q"
            name="q"
            type="search"
            defaultValue={q}
            minLength={2}
            maxLength={100}
            aria-describedby="search-hint"
            className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
          />
          <span id="search-hint" className="text-xs text-text-muted">
            {t("hint")}
          </span>
        </div>
        <button
          type="submit"
          className="mt-6 rounded-full border border-border-strong bg-surface px-5 py-2 text-sm font-medium text-navy transition-colors hover:bg-surface-muted active:scale-[0.98]"
        >
          {t("submit")}
        </button>
      </form>
      <Suspense key={q} fallback={<LoadingText ns="search" k="loading" />}>
        <SearchResultsView q={q} me={me} />
      </Suspense>
    </div>
  );
}

export default function SearchPage({ searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="search" k="loading" />}>
      <SearchPageBody searchParams={searchParams} />
    </Suspense>
  );
}
