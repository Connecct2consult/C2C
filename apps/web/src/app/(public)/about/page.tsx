import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { CtaBand, PageHero } from "@/components/site/blocks";
import { Icon } from "@/components/site/icons";
import { ButtonLink, Eyebrow, Section, SectionHeader, Tag } from "@/components/site/ui";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.about");
  return pageMetadata({ path: "/about", title: t("metaTitle"), description: t("metaDescription") });
}

export default async function AboutPage() {
  const t = await getTranslations("site.about");
  const c = await getTranslations("site.common");
  const values = t.raw("values") as { title: string; body: string }[];
  return (
    <>
      <PageHero
        breadcrumb={<Breadcrumbs page="about" />}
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
        <div className="grid gap-14 lg:grid-cols-2 lg:gap-20">
          <div className="reveal flex flex-col gap-5">
            <Eyebrow>{t("missionEyebrow")}</Eyebrow>
            <h2 className="display-md text-navy">{t("missionTitle")}</h2>
            <p className="text-lg leading-relaxed text-text-muted">{t("missionBody")}</p>
          </div>
          <div className="reveal flex flex-col gap-6 rounded-3xl border border-border bg-surface p-8 sm:p-10">
            <h3 className="eyebrow text-text-muted">{t("ingredientsTitle")}</h3>
            <ul className="flex flex-wrap gap-2.5">
              {(t.raw("ingredients") as string[]).map((item) => (
                <li key={item} className="rounded-full border border-border bg-bg px-4 py-2 text-[0.95rem] text-navy">
                  {item}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Section>

      <section className="relative overflow-hidden bg-ink py-24 text-on-ink sm:py-32">
        <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.12] [background-image:radial-gradient(circle_at_1px_1px,white_1px,transparent_0)] [background-size:28px_28px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_70%)]" />
        <div className="relative mx-auto flex max-w-4xl flex-col items-center gap-6 px-5 text-center">
          <p className="eyebrow text-on-ink-muted">{t("visionEyebrow")}</p>
          <p className="reveal display-lg text-on-ink">{t("visionTitle")}</p>
        </div>
      </section>

      <Section>
        <SectionHeader eyebrow={t("valuesEyebrow")} title={t("valuesTitle")} />
        <div className="grid gap-x-10 gap-y-12 sm:grid-cols-2 lg:grid-cols-4">
          {values.map((v, i) => (
            <div key={v.title} className="reveal flex flex-col gap-3 border-t border-border-strong pt-6">
              <span className="font-mono text-xs tracking-widest text-accent">{String(i + 1).padStart(2, "0")}</span>
              <h3 className="text-xl font-medium text-navy">{v.title}</h3>
              <p className="leading-relaxed text-text-muted">{v.body}</p>
            </div>
          ))}
        </div>
      </Section>

      <Section tone="muted">
        <SectionHeader eyebrow={t("teamEyebrow")} title={t("teamTitle")} lead={t("teamBody")} />
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <li key={i} className="reveal flex flex-col gap-5 rounded-2xl border border-dashed border-border-strong bg-bg p-7">
              <span className="inline-grid aspect-[4/3] w-full place-items-center rounded-xl bg-surface-muted text-text-muted">
                <Icon name="users" className="size-8 opacity-60" />
              </span>
              <div className="flex items-center justify-between gap-3">
                <span className="text-sm text-text-muted">{t("teamPlaceholder")}</span>
                <Tag tone="draft">{c("toBeConfirmed")}</Tag>
              </div>
            </li>
          ))}
        </ul>
      </Section>

      <CtaBand />
    </>
  );
}
