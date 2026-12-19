import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { JsonLd, faqData, serviceData } from "@/components/site/json-ld";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { ForecastPlayground } from "@/components/site/demos";
import { CtaBand, Faq, PageHero, Steps } from "@/components/site/blocks";
import type { IconName } from "@/components/site/icons";
import { ArrowLink, ButtonLink, Card, CheckList, IconBadge, Section, SectionHeader } from "@/components/site/ui";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.advisory");
  return pageMetadata({ path: "/advisory", title: t("metaTitle"), description: t("metaDescription") });
}

const AREA_ICONS: Record<string, IconName> = { finance: "calculator", cfo: "chart", startup: "rocket", strategy: "compass" };

export default async function AdvisoryPage() {
  const demos = await getTranslations("site.demos");
  const t = await getTranslations("site.advisory");
  const c = await getTranslations("site.common");
  const areas = t.raw("areas") as { key: string; anchor: string; title: string; body: string; items: string[] }[];
  return (
    <>
      <JsonLd data={[serviceData({ name: t("metaTitle"), description: t("metaDescription"), path: "/advisory", services: areas.flatMap((a) => a.items) }), faqData(t.raw("faq") as { q: string; a: string }[])]} />
      <PageHero
        breadcrumb={<Breadcrumbs page="advisory" />}
        eyebrow={t("eyebrow")}
        title={t("title")}
        lead={t("lead")}
        actions={
          <>
            <ButtonLink href="/book-consultation" size="lg" arrow>
              {t("primary")}
            </ButtonLink>
            <ButtonLink href="#process" variant="secondary" size="lg">
              {t("secondary")}
            </ButtonLink>
          </>
        }
        aside={<ForecastPlayground t={{ ...(demos.raw("forecast") as Record<string, string>), example: demos("example") } as never} />}
      />

      <Section>
        <SectionHeader eyebrow={t("areasEyebrow")} title={t("areasTitle")} />
        <div className="grid gap-5 md:grid-cols-2">
          {areas.map((a) => (
            <Card key={a.key} interactive className="reveal">
              <div className="flex items-start gap-5">
                <IconBadge name={AREA_ICONS[a.key] ?? "chart"} />
                <div className="flex flex-col gap-1.5">
                  <h3 className="font-display text-[1.6rem] leading-tight text-navy">{a.title}</h3>
                  <p className="text-text-muted">{a.body}</p>
                </div>
              </div>
              <CheckList items={a.items} className="mt-7 mb-8 sm:grid-cols-2 sm:gap-x-6" />
              <ArrowLink href={`/pricing#${a.anchor}`} className="mt-auto">
                {t("pricesCta")}
                <span className="sr-only">, {a.title}</span>
              </ArrowLink>
            </Card>
          ))}
        </div>
      </Section>

      <Section tone="muted" id="process">
        <SectionHeader eyebrow={t("processEyebrow")} title={t("processTitle")} />
        <Steps steps={t.raw("process") as { title: string; body: string }[]} />
      </Section>

      <Section>
        <div className="reveal grid items-center gap-10 rounded-3xl border border-border bg-surface p-8 sm:p-12 lg:grid-cols-[1.4fr_1fr]">
          <div className="flex flex-col gap-4">
            <p className="eyebrow text-accent">{t("aiEyebrow")}</p>
            <h2 className="display-md text-navy">{t("aiTitle")}</h2>
            <p className="max-w-xl text-lg leading-relaxed text-text-muted">{t("aiBody")}</p>
          </div>
          <div className="flex lg:justify-end">
            <ArrowLink href="/ai">{t("aiCta")}</ArrowLink>
          </div>
        </div>
      </Section>

      <Section tone="muted">
        <Faq title={c("faq")} items={t.raw("faq") as { q: string; a: string }[]} />
      </Section>

      <CtaBand />
    </>
  );
}
