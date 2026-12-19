import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { JsonLd, serviceData } from "@/components/site/json-ld";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { LaunchTracker } from "@/components/site/demos";
import { CtaBand, PageHero, Steps } from "@/components/site/blocks";
import { Icon, type IconName } from "@/components/site/icons";
import { ArrowLink, ButtonLink, Card, CheckList, IconBadge, Section, SectionHeader } from "@/components/site/ui";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.solutions");
  return pageMetadata({ path: "/business-solutions", title: t("metaTitle"), description: t("metaDescription") });
}

const SERVICE_ICONS: Record<string, IconName> = {
  launch: "building", native: "landmark", banking: "card", operations: "workflow", growth: "target", technology: "layers",
};

export default async function BusinessSolutionsPage() {
  const demos = await getTranslations("site.demos");
  const t = await getTranslations("site.solutions");
  const services = t.raw("services") as { key: string; anchor: string; title: string; body: string; items: string[] }[];
  return (
    <>
      <JsonLd data={[serviceData({ name: t("metaTitle"), description: t("metaDescription"), path: "/business-solutions", services: services.flatMap((s) => s.items) })]} />
      <PageHero
        breadcrumb={<Breadcrumbs page="solutions" />}
        eyebrow={t("eyebrow")}
        title={t("title")}
        lead={t("lead")}
        actions={
          <>
            <ButtonLink href="/book-consultation" size="lg" arrow>
              {t("primary")}
            </ButtonLink>
            <ButtonLink href="#services" variant="secondary" size="lg">
              {t("secondary")}
            </ButtonLink>
          </>
        }
        aside={<LaunchTracker t={demos.raw("launch") as never} />}
      />

      <Section id="services">
        <SectionHeader eyebrow={t("servicesEyebrow")} title={t("servicesTitle")} />
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {services.map((s) => (
            <Card key={s.key} interactive className="reveal">
              <IconBadge name={SERVICE_ICONS[s.key] ?? "globe"} />
              <h3 className="mt-6 text-lg font-medium text-navy">{s.title}</h3>
              <p className="mt-2 leading-relaxed text-text-muted">{s.body}</p>
              <CheckList items={s.items} className="mt-6 mb-8" />
              <ArrowLink href={`/pricing#${s.anchor}`} className="mt-auto">
                {t("pricesCta")}
                <span className="sr-only">, {s.title}</span>
              </ArrowLink>
            </Card>
          ))}
        </div>
      </Section>

      <Section tone="muted">
        <SectionHeader eyebrow={t("journeyEyebrow")} title={t("journeyTitle")} />
        <Steps steps={t.raw("journey") as { title: string; body: string }[]} />
        <div className="reveal mt-10 flex gap-5 rounded-2xl border border-border bg-bg p-7">
          <Icon name="scale" className="size-6 text-accent" />
          <div className="flex flex-col gap-2">
            <h3 className="font-medium text-navy">{t("noteTitle")}</h3>
            <p className="max-w-3xl leading-relaxed text-text-muted">{t("noteBody")}</p>
          </div>
        </div>
      </Section>

      <CtaBand />
    </>
  );
}
