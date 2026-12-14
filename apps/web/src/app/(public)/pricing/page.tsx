import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { CtaBand, Faq, PageHero } from "@/components/site/blocks";
import { Icon } from "@/components/site/icons";
import { ButtonLink, CheckList, Section, Tag } from "@/components/site/ui";
import { PLANS } from "@/lib/site/config";
import { formatPrice } from "@/lib/site/format";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.pricing");
  return { title: t("metaTitle"), description: t("metaDescription"), alternates: { canonical: "/pricing" } };
}

export default async function PricingPage() {
  const t = await getTranslations("site.pricing");
  const c = await getTranslations("site.common");
  return (
    <>
      <PageHero
        breadcrumb={<Breadcrumbs page="pricing" />} eyebrow={t("eyebrow")} title={t("title")} lead={t("lead")} />

      <Section className="!pt-16">
        <div className="grid gap-5 lg:grid-cols-3 lg:items-stretch">
          {PLANS.map((plan) => {
            const enterprise = plan.monthly === null;
            return (
              <div
                key={plan.key}
                className={`reveal relative flex flex-col rounded-3xl border p-8 sm:p-9 ${
                  plan.featured
                    ? "border-transparent bg-ink text-on-ink shadow-lift lg:-my-4 lg:py-12"
                    : "border-border bg-surface"
                }`}
              >
                <div className="flex items-center justify-between">
                  <h2 className={`text-lg font-medium ${plan.featured ? "text-on-ink" : "text-navy"}`}>{t(`plans.${plan.key}.name`)}</h2>
                  {plan.featured ? (
                    <span className="rounded-full bg-white/10 px-3 py-1 font-mono text-[0.68rem] tracking-wider text-on-ink uppercase">
                      {t("popular")}
                    </span>
                  ) : null}
                </div>
                <p className={`mt-3 min-h-12 text-[0.95rem] leading-relaxed ${plan.featured ? "text-on-ink-muted" : "text-text-muted"}`}>
                  {t(`plans.${plan.key}.tagline`)}
                </p>
                <div className="mt-7 flex items-baseline gap-2">
                  <span className={`font-display text-6xl ${plan.featured ? "text-on-ink" : "text-navy"}`}>
                    {enterprise ? t("custom") : formatPrice(plan.monthly)}
                  </span>
                  {!enterprise ? (
                    <span className={plan.featured ? "text-on-ink-muted" : "text-text-muted"}>{t("perMonth")}</span>
                  ) : null}
                </div>
                <p className={`mt-2 text-sm ${plan.featured ? "text-on-ink-muted" : "text-text-muted"}`}>
                  {enterprise ? t("customNote") : plan.setup ? t("setupFee", { amount: formatPrice(plan.setup) }) : t("noSetup")}
                </p>
                <ButtonLink
                  href={enterprise ? "/contact" : "/register"}
                  variant={plan.featured ? "light" : "secondary"}
                  size="lg"
                  arrow={plan.featured}
                  className="mt-8 w-full"
                >
                  {t(`plans.${plan.key}.cta`)}
                </ButtonLink>
                <div className={`mt-8 border-t pt-7 ${plan.featured ? "border-white/15" : "border-border"}`}>
                  <p className={`eyebrow mb-4 ${plan.featured ? "text-on-ink-muted" : "text-text-muted"}`}>{c("included")}</p>
                  <CheckList items={t.raw(`plans.${plan.key}.features`) as string[]} tone={plan.featured ? "ink" : "default"} />
                </div>
              </div>
            );
          })}
        </div>
        <p className="mt-10 flex items-center justify-center gap-2 text-center text-sm text-text-muted">
          <Tag tone="draft">{c("draft")}</Tag>
          {t("draftNote")}
        </p>
      </Section>

      <Section tone="muted">
        <div className="grid gap-12 lg:grid-cols-2 lg:gap-20">
          <div className="reveal flex flex-col gap-5">
            <p className="eyebrow text-accent">{t("creditsEyebrow")}</p>
            <h2 className="display-md text-navy">{t("creditsTitle")}</h2>
            <p className="text-lg leading-relaxed text-text-muted">{t("creditsBody")}</p>
            <CheckList items={t.raw("creditsPoints") as string[]} className="mt-2" />
          </div>
          <div className="reveal flex flex-col justify-between gap-8 rounded-3xl border border-border bg-bg p-8 sm:p-10">
            <div className="flex flex-col gap-4">
              <span className="inline-grid size-12 place-items-center rounded-2xl bg-accent-soft text-accent">
                <Icon name="briefcase" className="size-6" />
              </span>
              <h2 className="font-display text-3xl text-navy">{t("advisoryTitle")}</h2>
              <p className="leading-relaxed text-text-muted">{t("advisoryBody")}</p>
            </div>
            <ButtonLink href="/book-consultation" arrow className="self-start">
              {t("advisoryCta")}
            </ButtonLink>
          </div>
        </div>
      </Section>

      <Section>
        <Faq title={c("faq")} items={t.raw("faq") as { q: string; a: string }[]} />
      </Section>

      <CtaBand />
    </>
  );
}
