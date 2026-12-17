import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ScrollToHash } from "@/components/scroll-to-hash";
import { api } from "@/lib/api";
import type { ApiSchemas } from "@/lib/types";

type Metric = ApiSchemas["MetricOut"];

/** Metric definitions catalogue (backlog E9-4): what each number means, how it is counted and
 *  where it comes from. The text lives in the API next to the code that counts. Staff and admin
 *  numbers are listed only for C2C staff (the API decides). */
const AREAS = ["company", "reports", "staff", "admin"] as const;

export async function generateMetadata() {
  return { title: (await getTranslations("metrics"))("title") };
}

async function Metrics() {
  const metrics = await api<Metric[]>("/v1/metrics");
  const t = await getTranslations("metrics");
  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="mt-1 max-w-3xl text-sm text-text-muted">{t("intro")}</p>
      </div>
      {AREAS.map((area) => {
        const items = metrics.filter((m) => m.area === area);
        if (items.length === 0) return null;
        return (
          <section key={area} id={area} aria-labelledby={`area-${area}`} className="scroll-mt-20">
            <h2 id={`area-${area}`} className="mb-3 text-lg font-medium">
              {t(`areas.${area}`)}
            </h2>
            <ul className="grid gap-4 lg:grid-cols-2">
              {items.map((m) => (
                <li key={m.id} id={m.id} className="scroll-mt-20 rounded-lg border border-border bg-surface p-5">
                  <h3 className="font-medium">{m.name}</h3>
                  <dl className="mt-2 flex flex-col gap-2 text-sm">
                    <div>
                      <dt className="text-xs font-medium text-text-muted">{t("meaning")}</dt>
                      <dd>{m.meaning}</dd>
                    </div>
                    <div>
                      <dt className="text-xs font-medium text-text-muted">{t("formula")}</dt>
                      <dd>{m.formula}</dd>
                    </div>
                    {m.period ? (
                      <div>
                        <dt className="text-xs font-medium text-text-muted">{t("period")}</dt>
                        <dd>{m.period}</dd>
                      </div>
                    ) : null}
                    <div>
                      <dt className="text-xs font-medium text-text-muted">{t("source")}</dt>
                      <dd className="font-mono text-xs break-words">{m.source}</dd>
                    </div>
                    <div>
                      <dt className="text-xs font-medium text-text-muted">{t("shownOn")}</dt>
                      <dd className="font-mono text-xs break-words">{m.shown_on}</dd>
                    </div>
                  </dl>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      <ScrollToHash />
    </div>
  );
}

export default function MetricsPage() {
  return (
    <Suspense fallback={<LoadingText ns="metrics" k="loading" />}>
      <Metrics />
    </Suspense>
  );
}
