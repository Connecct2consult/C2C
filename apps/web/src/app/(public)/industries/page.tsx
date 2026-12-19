import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { IndustryPicker } from "@/components/site/demos";
import { CtaBand, PageHero } from "@/components/site/blocks";
import { Icon, type IconName } from "@/components/site/icons";
import { ArrowLink, ButtonLink, Section } from "@/components/site/ui";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.industries");
  return pageMetadata({ path: "/industries", title: t("metaTitle"), description: t("metaDescription") });
}

const ICONS: Record<string, IconName> = {
  startups: "rocket", sme: "building", services: "briefcase", ecommerce: "store", crossborder: "globe", investors: "coins",
};

export default async function IndustriesPage() {
  const t = await getTranslations("site.industries");
  const demos = await getTranslations("site.demos");
  const shorts = demos.raw("industry.short") as Record<string, string>;
  const industryItems = (t.raw("items") as { key: string; title: string; body: string; needs: string[] }[]).map((it) => ({ ...it, short: shorts[it.key] ?? it.title, icon: ICONS[it.key] ?? "spark" }));
  const items = t.raw("items") as { key: string; title: string; body: string; needs: string[] }[];
  return (
    <>
      <PageHero
        aside={<IndustryPicker t={demos.raw("industry") as never} items={industryItems} />}
        breadcrumb={<Breadcrumbs page="industries" />}
        eyebrow={t("eyebrow")}
        title={t("title")}
        lead={t("lead")}
        actions={
          <>
            <ButtonLink href="/book-consultation" size="lg" arrow>
              {t("primary")}
            </ButtonLink>
            <ButtonLink href="/pricing" variant="secondary" size="lg">
              {t("secondary")}
            </ButtonLink>
          </>
        }
      />
      <Section>
        <ul className="grid gap-5 md:grid-cols-2">
          {items.map((it, i) => (
            <li
              key={it.key}
              id={it.key}
              className="reveal group relative flex scroll-mt-28 flex-col gap-6 overflow-hidden rounded-3xl border border-border bg-surface p-8 transition-colors duration-200 hover:border-border-strong sm:p-10"
            >
              <span aria-hidden className="absolute top-6 right-8 font-display text-7xl text-border transition-colors duration-300 group-hover:text-accent/15">
                {String(i + 1).padStart(2, "0")}
              </span>
              <span className="inline-grid size-12 place-items-center rounded-2xl bg-accent-soft text-accent">
                <Icon name={ICONS[it.key] ?? "building"} className="size-6" />
              </span>
              <div className="flex flex-col gap-3">
                <h2 className="font-display text-[1.9rem] leading-tight text-navy">{it.title}</h2>
                <p className="max-w-md leading-relaxed text-text-muted">{it.body}</p>
              </div>
              <ul className="mt-auto flex flex-wrap gap-2 border-t border-border pt-6">
                {it.needs.map((n) => (
                  <li key={n} className="rounded-full border border-border bg-bg px-3 py-1 text-sm text-text">
                    {n}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
        <div className="reveal mt-12 flex flex-col items-start justify-between gap-6 rounded-3xl border border-dashed border-border-strong p-8 sm:flex-row sm:items-center sm:p-10">
          <div className="flex flex-col gap-2">
            <h2 className="font-display text-2xl text-navy">{t("notListedTitle")}</h2>
            <p className="text-text-muted">{t("notListedBody")}</p>
          </div>
          <ArrowLink href="/contact">{t("notListedCta")}</ArrowLink>
        </div>
      </Section>
      <CtaBand />
    </>
  );
}
