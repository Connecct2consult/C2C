import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDateTime } from "@/lib/format";
import type { ApiSchemas } from "@/lib/types";
import { endSupportAccess } from "./actions";
import { OpenSupportForm } from "./open-form";

type Overview = ApiSchemas["SupportOverview"];
type Props = PageProps<"/app/orgs/[orgId]/support">;

export async function generateMetadata() {
  return { title: (await getTranslations("support"))("title") };
}

async function Support({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  let data: Overview;
  try {
    data = await api<Overview>(`/v1/orgs/${orgId}/support`);
  } catch (e) {
    // Not a member (404) or not an owner/admin (403): the page does not exist for them.
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("support");
  const active = data.grants.filter((g) => g.active);
  const past = data.grants.filter((g) => !g.active);
  const kindLabel = (k: string | null | undefined) => (k && t.has(`kinds.${k}`) ? t(`kinds.${k}`) : (k ?? ""));
  const what = (e: Overview["log"][number]) => {
    if (e.action === "support.granted") return t("log.granted", { hours: e.hours ?? 0 });
    if (e.action === "support.ended") return t("log.ended");
    if (e.action === "support.viewed") return t("log.viewed", { kind: kindLabel(e.kind) });
    return e.action;
  };

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>

      <section aria-labelledby="sup-active" className="rounded-lg border border-border bg-surface p-6">
        <h2 id="sup-active" className="mb-3 text-lg font-medium">
          {t("activeTitle")}
        </h2>
        {active.length === 0 ? (
          <p className="text-sm">{t("noneActive")}</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {active.map((g) => (
              <li key={g.id} className="flex flex-wrap items-start justify-between gap-3 rounded-md border border-accent/50 p-4">
                <div className="min-w-0">
                  <p className="font-medium break-words">{g.reason}</p>
                  <p className="text-sm">{t("until", { date: formatDateTime(g.expires_at) })}</p>
                  <p className="text-xs text-text-muted">
                    {t("givenBy", { who: g.created_by_name ?? t("someone"), date: formatDateTime(g.created_at) })}
                  </p>
                </div>
                <form action={endSupportAccess.bind(null, orgId, g.id)}>
                  <button
                    type="submit"
                    className="rounded-md border border-danger px-3 py-1.5 text-sm font-medium text-danger hover:bg-surface-muted"
                  >
                    {t("end")}
                  </button>
                </form>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="sup-open" className="rounded-lg border border-border bg-surface p-6">
        <h2 id="sup-open" className="mb-4 text-lg font-medium">
          {t("openTitle")}
        </h2>
        <OpenSupportForm orgId={orgId} />
      </section>

      <section aria-labelledby="sup-log">
        <h2 id="sup-log" className="text-lg font-medium">
          {t("logTitle")}
        </h2>
        <p className="mb-3 text-sm text-text-muted">{t("logIntro")}</p>
        {data.log.length === 0 ? (
          <p className="text-sm">{t("logEmpty")}</p>
        ) : (
          <div className="relative overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-sm">
              <caption className="sr-only">{t("logTitle")}</caption>
              <thead className="bg-surface-muted text-text-muted">
                <tr>
                  {["colWhen", "colWho", "colWhat"].map((k) => (
                    <th key={k} scope="col" className="px-4 py-2 text-start font-medium">
                      {t(k)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.log.map((e) => (
                  <tr key={e.id} className="border-t border-border">
                    <td className="px-4 py-2 whitespace-nowrap">{formatDateTime(e.created_at)}</td>
                    <td className="px-4 py-2">{e.actor ?? t("someone")}</td>
                    <td className="px-4 py-2">{what(e)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="sup-history">
        <h2 id="sup-history" className="mb-3 text-lg font-medium">
          {t("historyTitle")}
        </h2>
        {past.length === 0 ? (
          <p className="text-sm">{t("historyEmpty")}</p>
        ) : (
          <ul className="flex flex-col divide-y divide-border rounded-lg border border-border bg-surface">
            {past.map((g) => (
              <li key={g.id} className="px-4 py-3 text-sm">
                <p className="break-words">{g.reason}</p>
                <p className="text-xs text-text-muted">
                  {t("givenBy", { who: g.created_by_name ?? t("someone"), date: formatDateTime(g.created_at) })} ·{" "}
                  {g.revoked_at
                    ? t("endedOn", { date: formatDateTime(g.revoked_at), who: g.revoked_by_name ?? t("someone") })
                    : t("expiredOn", { date: formatDateTime(g.expires_at) })}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

export default function SupportPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="support" k="loading" />}>
      <Support params={params} />
    </Suspense>
  );
}
